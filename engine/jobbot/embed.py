"""Local hashed embeddings. No model download and no network."""

from __future__ import annotations

import hashlib
import math
import re

DIMS = 256
TOKEN = re.compile(r"[a-z0-9]+(?:[+#]+)?")
STOP = frozenset(
    """
    a an the and or of to for in on with at from by as is are was were be been being
    this that those these you your our we they their it its if then than into over
    under about per not no do does did can may will just more most other such using
    use used within without role job year years
    """.split()
)


def tokens(text: str) -> list[str]:
    return TOKEN.findall((text or "").lower())


def content_tokens(text: str) -> list[str]:
    return [tok for tok in tokens(text) if tok not in STOP and len(tok) > 2]


def embed(text: str) -> list[float]:
    vector = [0.0] * DIMS
    for tok in content_tokens(text):
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:4], "big") % DIMS
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[bucket] += sign
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right))


def overlap(job_text: str, profile_text: str) -> tuple[float, float]:
    """Return (lexical hit rate, cosine)."""
    job_tokens = content_tokens(job_text)
    profile_set = set(content_tokens(profile_text))
    if not job_tokens:
        return 0.0, 0.0
    hits = sum(1 for tok in job_tokens if tok in profile_set)
    rate = hits / len(job_tokens)
    return rate, cosine(embed(job_text), embed(profile_text))
