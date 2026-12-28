"""Frozen wordpiece backends with a common original-character interface."""

import itertools
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from intake import LEVELS, require

CLAIMS = (
    "health",
    "finance",
    "legal",
    "disciplinary",
    "application_status",
    "private_meeting",
)


@dataclass
class Sequence:
    id: str
    index: int
    kind: str
    text: str
    bounds: list
    vectors: np.ndarray
    gold: tuple = ()
    review: tuple = ()
    public: tuple = ()

    def offsets(self, i, j):
        return self.bounds[i][0], self.bounds[j - 1][1]

    def target(self, a, b):
        # Half-open atom range touching the literal. Never snap the gold itself.
        i = next((i for i, (_, end) in enumerate(self.bounds) if end > a), None)
        j = next(
            (j for j, (start, _) in enumerate(self.bounds) if start >= b),
            len(self.bounds),
        )
        require(i is not None and i < j, "empty atom target")
        return i, j


def chunks(n, limit=254, stride=160):
    require(0 < stride <= limit and n > 0, "invalid window geometry")
    for i in range(0, n, stride):
        yield i, min(n, i + limit)
        if i + limit >= n:
            break


def atoms(text):
    return [m.span() for m in re.finditer(r"\w+|[^\w\s]", text)]


class Frozen:
    def __init__(self, model_dir, backend="mini", mini=None):
        from tokenizers import Tokenizer

        self.backend = backend
        if backend == "mini":
            from mail.embedding import MiniLM

            model = mini or MiniLM(Path(model_dir))
            self.tok = Tokenizer.from_str(model.tokenizer.to_str())
            self.model = model.model
        elif backend in ("xsmall", "middle"):
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            folder = Path(model_dir) / "xsmall"
            classifier = AutoModelForSequenceClassification.from_pretrained(
                folder, local_files_only=True, use_safetensors=True
            )
            self.model = classifier.base_model.eval()
            self.tok = AutoTokenizer.from_pretrained(
                folder, local_files_only=True, use_fast=True
            ).backend_tokenizer
        else:
            raise ValueError(backend)
        self.tok.no_truncation()
        self.tok.no_padding()
        self.calls = 0

    def hidden(self, ids):
        self.calls += 1
        if self.backend == "mini":
            return self.model.run(
                None,
                {
                    "input_ids": ids,
                    "attention_mask": np.ones_like(ids),
                    "token_type_ids": np.zeros_like(ids),
                },
            )[0][0]
        import torch

        with torch.inference_mode():
            out = self.model(
                input_ids=torch.from_numpy(ids),
                attention_mask=torch.ones_like(torch.from_numpy(ids)),
                output_hidden_states=self.backend == "middle",
            )
            if self.backend == "middle":
                return (
                    torch.cat(
                        [
                            torch.nn.functional.layer_norm(
                                out.hidden_states[k][0], (384,)
                            )
                            for k in (5, 8, 11)
                        ],
                        dim=1,
                    )
                    .cpu()
                    .numpy()
                )
            return out.last_hidden_state[0].cpu().numpy()

    def pieces(self, text):
        e = self.tok.encode(text, add_special_tokens=True)
        require(
            not e.overflowing
            and e.special_tokens_mask == [1] + [0] * (len(e.ids) - 2) + [1],
            "unexpected tokenizer layout",
        )
        n = len(e.ids) - 2
        acc = None
        weights = np.zeros(n, dtype=np.float32)
        for a, b in chunks(n):
            ids = np.asarray(
                [[e.ids[0], *e.ids[a + 1 : b + 1], e.ids[-1]]], dtype=np.int64
            )
            x = self.hidden(ids)
            require(
                x.ndim == 2 and len(x) == b - a + 2 and np.isfinite(x).all(),
                "invalid encoder output",
            )
            if acc is None:
                acc = np.zeros((n, x.shape[1]), dtype=np.float32)
            # Edge taper prevents an arbitrary window edge from dominating.
            w = np.minimum(
                np.minimum(np.arange(1, b - a + 1), np.arange(b - a, 0, -1)), 32
            )
            weights[a:b] += w
            acc[a:b] += x[1:-1] * w[:, None]
        require((weights > 0).all(), "missing pieces")
        return e.offsets[1:-1], acc / weights[:, None]

    def encode(self, text):
        offsets, v = self.pieces(text)
        bounds = atoms(text)
        require(bool(bounds), "empty source")
        x = np.zeros((len(bounds), v.shape[1]), dtype=np.float32)
        j = 0
        for i, (a, b) in enumerate(bounds):
            while j < len(offsets) and offsets[j][1] <= a:
                j += 1
            k = j
            hits = []
            while k < len(offsets) and offsets[k][0] < b:
                if offsets[k][1] > a:
                    hits.append(k)
                k += 1
            require(bool(hits), "encoder omitted a non-space atom")
            x[i] = v[hits].mean(axis=0)
        return bounds, x

    def sources(self, sources, uid="", context=False):
        parts = []
        for i, s in enumerate(sources):
            if s["kind"] not in (
                "subject",
                "body_excerpt",
                "summary_statement",
                "attachment_excerpt",
            ):
                continue
            bounds, x = self.encode(s["text"])
            parts.append(Sequence(uid, i, s["kind"], s["text"], bounds, x))
        if context:
            other = {q.index: q.vectors.mean(axis=0) for q in parts}
            for q in parts:
                rest = [x for i, x in other.items() if i != q.index]
                m = np.mean(rest, axis=0) if rest else np.zeros_like(other[q.index])
                q.vectors = np.concatenate(
                    [q.vectors, np.broadcast_to(m, q.vectors.shape)], axis=1
                )
        return parts


def annotated(model, r, classes, context):
    require(set(classes) <= set(LEVELS), "invalid label")
    sources = r["sources"]
    if r.get("omit_training_subject"):
        require(r["split"] == "train", "cannot exclude dev subject")
        sources = [
            {**s, "kind": "excluded"} if s["kind"] == "subject" else s for s in sources
        ]
    parts = model.sources(sources, r["id"], context)
    for q in parts:
        q.gold = tuple(
            (v["start"], v["end"], v["category"])
            for v in r["annotations"]
            if v["source"] == q.index and v["category"] in classes
        )
        q.review = tuple(
            (v["start"], v["end"])
            for v in r["annotations"]
            if v["source"] == q.index and v["category"] == "uncertain"
        )
        q.public = tuple(
            (v["start"], v["end"]) for v in r["public"] if v["source"] == q.index
        )
    return parts


def proposals(q, mode):
    """Lexical boundaries are structural. No pronoun, topic, sender or gold features."""
    n = len(q.bounds)
    cuts = {0, n}
    sub = {0, n}
    for i, (a, b) in enumerate(q.bounds):
        tok = q.text[a:b]
        if tok in (".", "!", "?") or (
            i + 1 < n and "\n" in q.text[b : q.bounds[i + 1][0]]
        ):
            cuts.add(i + 1)
        if tok in (
            ",",
            ";",
            ":",
            "—",
            "–",
            "-",
            "/",
            "(",
            ")",
            "[",
            "]",
            '"',
            "'",
            "=",
            "<",
            ">",
            "“",
            "”",
        ) or tok.casefold() in (
            "and",
            "but",
            "while",
            "so",
            "although",
            "because",
            "unless",
            "if",
            "then",
        ):
            sub.update((i, i + 1))
    edges = sorted(cuts)
    spans = {(i, j) for i, j in itertools.pairwise(edges)}
    if mode == "sentence":
        return sorted(spans)
    require(mode in ("phrase", "value"), "proposal mode")
    # Include cross-sentence qualifications without making every possible long pair.
    edges = sorted(cuts | sub)
    for k, i in enumerate(edges):
        for j in edges[k + 1 : k + 8]:
            if j - i <= 128:
                spans.add((i, j))
                a, b = q.bounds[j - 1]
                if j > i + 1 and not q.text[a:b].isalnum():
                    spans.add((i, j - 1))
    for i in range(n):
        for j in range(i + 1, min(n, i + (16 if mode == "value" else 8)) + 1):
            spans.add((i, j))
    if mode == "value":
        # Exact non-space runs, including punctuation-rich synthetic values.
        for match in re.finditer(r"\S+", q.text):
            spans.add(q.target(*match.span()))
    return sorted(spans)
