"""Factorised span detection. Predict shared edges and typed support independently."""

import os
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from expand29 import augment, datasets
from features28 import CLAIMS, Frozen, annotated
from heads28 import Head, token_targets
from intake import digest, put, require
from screen28 import GRID, choose, results


def shape(q):
    out = []
    for i, (a, b) in enumerate(q.bounds):
        s = q.text[a:b]
        out.append(
            [
                s.islower(),
                s.isupper(),
                s.istitle(),
                s.isdigit(),
                any(x.isdigit() for x in s),
                s.isalpha(),
                s in ".?!",
                s in ",;:",
                s in "-_/.",
                s in "'\"“”‘’",
                i == 0,
                i + 1 == len(q.bounds),
                a == 0 or q.text[a - 1].isspace(),
                b == len(q.text) or q.text[b].isspace(),
                a == 0 or q.text[a - 1] == "\n",
                b == len(q.text) or q.text[b] == "\n",
                min(len(s), 20) / 10,
                q.kind == "subject",
            ]
        )
    return torch.tensor(out, dtype=torch.float32)


class Edges(Head):
    def __init__(self, width, classes, mode):
        nn.Module.__init__(self)
        self.classes = tuple(classes)
        self.mode = mode
        self.width = width
        self.project = nn.Sequential(
            nn.LayerNorm(width, elementwise_affine=False),
            nn.Dropout(0.2),
            nn.Linear(width, 128),
            nn.GELU(),
        )
        self.seq = nn.GRU(
            128 + (18 if mode == "shape" else 0),
            80,
            batch_first=True,
            bidirectional=True,
        )
        self.out = nn.Linear(160, len(classes) + 3)

    def forward(self, x, s, length):
        z = self.project(x)
        if self.mode == "shape":
            z = torch.cat((z, s), dim=-1)
        seq = nn.utils.rnn.pack_padded_sequence(
            z, length, batch_first=True, enforce_sorted=False
        )
        seq = self.seq(seq)[0]
        z = nn.utils.rnn.pad_packed_sequence(seq, batch_first=True)[0]
        return self.out(z)


def fit(batch, classes, mode, seed=3021, epochs=9):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    h = Edges(batch[0].vectors.shape[1], classes, mode)
    opt = torch.optim.AdamW(h.parameters(), lr=0.002, weight_decay=0.03)
    seq = []
    for q in batch:
        y, m = token_targets(q, classes)
        target = np.concatenate((y.max(1), y[:, :, 0]), 1)
        mask = np.concatenate((m.min(1), m[:, :, 0]), 1)
        seq.append(
            (
                torch.from_numpy(q.vectors),
                shape(q),
                torch.from_numpy(target),
                torch.from_numpy(np.maximum(target, mask)),
            )
        )
    pos = sum(t[2].sum(0) for t in seq)
    n = sum(t[3].sum(0) for t in seq)
    weight = ((n - pos) / pos.clamp_min(1)).clamp(1, 256).sqrt()
    for epoch in range(epochs):
        order = rng.permutation(len(seq))
        for i in range(0, len(seq), 32):
            sample = [seq[j] for j in order[i : i + 32]]
            sizes = [len(v[0]) for v in sample]
            x, s, y, m = [
                nn.utils.rnn.pad_sequence(z, batch_first=True)
                for z in zip(*sample, strict=True)
            ]
            opt.zero_grad()
            z = h(x, s, sizes)
            loss = F.binary_cross_entropy_with_logits(
                z, y, reduction="none", pos_weight=weight
            )
            ((loss * m).sum() / m.sum().clamp_min(1)).backward()
            nn.utils.clip_grad_norm_(h.parameters(), 1, error_if_nonfinite=True)
            opt.step()
        if epoch + 1 in (4, epochs):
            yield h.eval(), pos.tolist(), epoch + 1
            h.train()


@torch.inference_mode()
def signals(h, q):
    p = (
        h(torch.from_numpy(q.vectors)[None], shape(q)[None], [len(q.bounds)])[0]
        .sigmoid()
        .numpy()
    )
    require(
        p.shape == (len(q.bounds), len(h.classes) + 3) and np.isfinite(p).all(),
        "invalid signals",
    )
    return p


def lattice(q, p, kind="edge"):
    # All spans up to 96 atoms. Keep only a sparse list of non-conflicting alternatives.
    n = len(p)
    high = min(96, n)
    i = np.repeat(np.arange(n), high)
    j = i + np.tile(np.arange(1, high + 1), n)
    valid = j <= n
    i, j = i[valid], j[valid]
    prefix = np.pad(p.astype(float).cumsum(0), ((1, 0), (0, 0)))
    pool = (prefix[j] - prefix[i]) / (j - i)[:, None]
    edges = np.sqrt(p[i, 1] * p[j - 1, 2])
    covered = pool[:, 0]
    if kind == "transition":
        left = np.r_[0.0, p[:, 0]][i]
        right = np.r_[p[:, 0], 0.0][j - 1 + 1]
        jump = np.sqrt((1 - left) * (1 - right) * p[i, 0] * p[j - 1, 0])
        edges = np.sqrt(edges * jump)
    score = (pool[:, 3:] ** 2 * covered[:, None] * edges[:, None] ** 2) ** 0.2
    picked = {}
    for col in range(score.shape[1]):
        used = set()
        for t in np.argsort(-score[:, col], kind="stable"):
            if score[t, col] < 0.01:
                break
            a, b = int(i[t]), int(j[t])
            if used.isdisjoint(range(a, b)):
                used.update(range(a, b))
                picked.setdefault((a, b), np.zeros(score.shape[1]))[col] = score[t, col]
    return list(picked), np.asarray(list(picked.values())).reshape(-1, score.shape[1])


def run(root, dest, backend):
    dest.mkdir()
    files, rows = datasets(root)
    frozen = Frozen(os.environ["MAIL_MODELS_DIR"], backend)
    tasks = CLAIMS + ("never",)

    def enc(batch):
        return [q for r in batch for q in annotated(frozen, r, tasks, False)]

    train = rows["natural", "train"] + rows["secret", "train"]
    base = enc(train)
    dev = {k: enc(rows[k, "dev"]) for k in ("secret", "natural")}
    extra = enc(augment(train))
    print("encoded", len(base), len(extra), flush=True)
    for task, classes in [("secret", ("never",)), ("natural", CLAIMS)]:

        def project(batch, cls=classes):
            return [
                replace(q, gold=tuple(x for x in q.gold if x[2] in cls)) for q in batch
            ]

        for mode, aug in [
            ("shape", task == "secret"),
            ("bare", False),
            ("shape", False),
        ]:
            if (
                mode == "shape"
                and not aug
                and task == "natural"
                and (dest / "natural-shape-4-edge").exists()
            ):
                continue
            batch = project(base + (extra if aug else []))
            for h, support, epoch in fit(batch, classes, mode):
                predictions = {
                    k: [(q, signals(h, q)) for q in project(v)] for k, v in dev.items()
                }
                for kind in ("edge", "transition"):
                    name = f"{task}-{mode}{'aug' if aug else ''}-{epoch}-{kind}"
                    out = dest / name
                    out.mkdir()
                    samples = {
                        k: [(q, lattice(q, p, kind)) for q, p in v]
                        for k, v in predictions.items()
                    }
                    curves = []
                    for cut in GRID:
                        curves.extend(
                            dict(cut=cut, **r)
                            for r in results(
                                samples[task], classes, [cut] * len(classes)
                            )
                        )
                    put(out / "curves.jsonl", curves)
                    cuts = choose(curves, classes, [v > 0 for v in support[3:]])
                    recipe = {
                        "mode": mode,
                        "backend": backend,
                        "context": False,
                        "epochs": epoch,
                        "hashes": files,
                        "augmented": aug,
                        "lattice": kind,
                        "seed": 3021,
                    }
                    meta = {"recipe": recipe, "support": support, "cuts": cuts}
                    h.save(out / "weights.npz", meta)
                    put(
                        out / "run.jsonl",
                        [
                            dict(
                                **meta,
                                classes=classes,
                                sha256=digest(out / "weights.npz"),
                            )
                        ],
                    )
                    for deck, s in samples.items():
                        put(
                            out
                            / ("selected.jsonl" if deck == task else "transfer.jsonl"),
                            (
                                dict(deck=deck, policy=k, **r)
                                for k, v in cuts.items()
                                for r in results(s, classes, v)
                            ),
                        )
                    print(name, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
