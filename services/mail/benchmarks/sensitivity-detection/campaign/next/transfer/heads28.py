"""Train lightweight multi-label heads over frozen vectors. No words, ids or flags as features."""

import json
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from features28 import proposals
from intake import require

MODES = ("token", "gru", "sentence", "phrase", "value")
TOKEN = ("token", "gru")


class Head(nn.Module):
    def __init__(self, width, classes, mode):
        super().__init__()
        require(mode in MODES and classes and len(classes) == len(set(classes)), "head")
        self.classes = tuple(classes)
        self.mode = mode
        self.width = width
        self.norm = nn.LayerNorm(width, elementwise_affine=False)
        self.drop = nn.Dropout(0.15)
        if mode == "gru":
            self.seq = nn.GRU(width, 48, bidirectional=True, batch_first=True)
            self.out = nn.Linear(96, len(classes) * 3)
        elif mode == "token":
            self.out = nn.Linear(width, len(classes) * 3)
        elif mode == "sentence":
            self.out = nn.Linear(width, len(classes))
        else:
            self.project = nn.Sequential(nn.Linear(width, 64), nn.GELU())
            self.out = nn.Sequential(
                nn.Linear(193, 64),
                nn.GELU(),
                nn.Dropout(0.1),
                nn.Linear(64, len(classes)),
            )

    def forward(self, x, ranges):
        z = self.drop(self.norm(x))
        if self.mode in TOKEN:
            if self.mode == "gru":
                z = self.seq(z)[0]
            return self.out(z).reshape(len(z), len(self.classes), 3)
        if self.mode != "sentence":
            z = self.project(z)
        start, end = torch.as_tensor(ranges, dtype=torch.long).T
        width = (end - start).float().unsqueeze(1)
        prefix = F.pad(z.cumsum(0), (0, 0, 1, 0))
        mean = (prefix[end] - prefix[start]) / width
        if self.mode == "sentence":
            return self.out(mean)
        return self.out(
            torch.cat([z[start], z[end - 1], mean, torch.log(width)], dim=1)
        )

    def save(self, path, metadata):
        arrays = {k: v.detach().numpy() for k, v in self.state_dict().items()}
        spec = {"width": self.width, "classes": self.classes, "mode": self.mode}
        with Path(path).open("xb") as f:
            np.savez(
                f,
                config=json.dumps({"spec": spec, "metadata": metadata}, sort_keys=True),
                **arrays,
            )

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as data:
            cfg = json.loads(data["config"].item())
            obj = cls(**cfg["spec"])
            obj.load_state_dict(
                {k: torch.from_numpy(data[k]) for k in data.files if k != "config"}
            )
        return obj.eval(), cfg["metadata"]


def token_targets(q, classes):
    y = np.zeros((len(q.bounds), len(classes), 3), dtype=np.float32)
    mask = np.ones_like(y)
    for a, b in q.review:
        i, j = q.target(a, b)
        mask[i:j] = 0
    for a, b, k in q.gold:
        i, j = q.target(a, b)
        c = classes.index(k)
        y[i:j, c, 0] = 1
        # A partial edge cannot supervise a precise boundary.
        if q.bounds[i][0] == a:
            y[i, c, 1] = 1
        else:
            mask[i, c, 1] = 0
        if q.bounds[j - 1][1] == b:
            y[j - 1, c, 2] = 1
        else:
            mask[j - 1, c, 2] = 0
    return y, np.maximum(y, mask)


def span_targets(q, classes, ranges):
    truth = set(q.gold)
    y = np.zeros((len(ranges), len(classes)), dtype=np.float32)
    mask = np.ones_like(y)
    for n, bounds in enumerate(ranges):
        a, b = q.offsets(*bounds)
        if any(a < r and b > l for l, r in q.review):
            mask[n] = 0
        for c, k in enumerate(classes):
            y[n, c] = int((a, b, k) in truth)
    return y, np.maximum(mask, y)


def sample(q, mode, rng, hard):
    base = set(proposals(q, mode))
    pos = set()
    for a, b, _ in q.gold:
        target = q.target(a, b)
        if q.offsets(*target) == (a, b) and (mode != "sentence" or target in base):
            pos.add(target)
    neg = base - pos
    # Neighbour boundaries and public examples come exclusively from train.
    difficult = set()
    if hard and mode != "sentence":
        for i, j in pos:
            for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if 0 <= a < b <= len(q.bounds):
                    difficult.add((a, b))
        difficult.update(q.target(a, b) for a, b in q.public)
        difficult -= pos
    easy = sorted(neg - difficult)
    take = min(len(easy), max(0, 64 - len(difficult)))
    chosen = rng.choice(len(easy), size=take, replace=False)
    return sorted(pos | difficult | {easy[i] for i in chosen})


def fit(parts, classes, mode, epochs=5, seed=2801, balance=True, hard=True, decay=0.01):
    require(parts and epochs > 0, "empty fit")
    torch.manual_seed(seed)
    torch.set_num_threads(2)
    rng = np.random.default_rng(seed)
    model = Head(parts[0].vectors.shape[1], classes, mode)
    data = []
    for q in parts:
        ranges = None if mode in TOKEN else sample(q, mode, rng, hard)
        y, m = (
            token_targets(q, classes)
            if mode in TOKEN
            else span_targets(q, classes, ranges)
        )
        data.append(
            (
                torch.from_numpy(q.vectors),
                ranges,
                torch.from_numpy(y),
                torch.from_numpy(m),
            )
        )
    positive = sum(z[2].sum(0) for z in data)
    denom = sum(z[3].sum(0) for z in data)
    weight = (
        ((denom - positive) / positive.clamp_min(1)).clamp(1, 400).sqrt()
        if balance
        else torch.ones_like(positive)
    )
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=decay)
    for _ in range(epochs):
        order = rng.permutation(len(data))
        for ix in range(0, len(data), 12):
            optimizer.zero_grad()
            batch = order[ix : ix + 12]
            for idx in batch:
                x, ranges, y, m = data[idx]
                logits = model(x, ranges)
                loss = F.binary_cross_entropy_with_logits(
                    logits, y, reduction="none", pos_weight=weight
                )
                ((loss * m).sum() / m.sum().clamp_min(1) / len(batch)).backward()
            torch.nn.utils.clip_grad_norm_(
                model.parameters(), 1, error_if_nonfinite=True
            )
            optimizer.step()
    return model.eval(), positive.tolist()


@torch.inference_mode()
def predict(model, q, *, oracle=False):
    require(not model.training, "training mode")
    ranges = None
    if model.mode not in TOKEN:
        ranges = proposals(q, model.mode)
        if oracle:
            # Diagnostic only, never passed to publication or threshold selection.
            ranges = sorted(
                {
                    q.target(a, b)
                    for a, b in [*q.public, *[v[:2] for v in q.gold]]
                    if q.offsets(*q.target(a, b)) == (a, b)
                }
            )
            if not ranges:
                return ranges, np.empty((0, len(model.classes)))
    else:
        require(not oracle, "token oracle is undefined")
    x = torch.from_numpy(q.vectors)
    if ranges is None:
        prob = model(x, None).sigmoid().numpy()
    else:
        prob = np.concatenate(
            [
                model(x, ranges[k : k + 1024]).sigmoid().numpy()
                for k in range(0, len(ranges), 1024)
            ]
        )
    require(
        np.isfinite(prob).all()
        and len(prob) == (len(x) if ranges is None else len(ranges)),
        "incomplete logits",
    )
    return ranges, prob


def decode(q, classes, output, cuts):
    ranges, p = output
    threshold = np.asarray(cuts)
    require(
        threshold.shape == (len(classes),) and np.isfinite(threshold).all(),
        "invalid thresholds",
    )
    if ranges is None:
        require(p.shape == (len(q.bounds), len(classes), 3), "token shape")
        for c, k in enumerate(classes):
            inside = p[:, c, 0] >= cuts[c]
            start = None
            for j, on in enumerate(inside):
                if start is not None and (
                    not on or (p[j, c, 1] >= 0.5 and p[j - 1, c, 2] >= 0.5)
                ):
                    yield (*q.offsets(start, j), k)
                    start = None
                if on and start is None:
                    start = j
            if start is not None:
                yield (*q.offsets(start, len(inside)), k)
        return
    require(p.shape == (len(ranges), len(classes)), "span shape")
    for c, k in enumerate(classes):
        # Suppress intersecting *alternatives* within one category only.
        used = set()
        indices = np.flatnonzero(p[:, c] >= threshold[c])
        for t in sorted(indices, key=lambda t: (-p[t, c], ranges[t])):
            a, b = ranges[t]
            if used.isdisjoint(range(a, b)):
                used.update(range(a, b))
                yield (*q.offsets(a, b), k)
