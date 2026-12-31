"""Local dense embeddings via Ollama (nomic-embed-text) with deterministic NumPy fallback."""

from __future__ import annotations

import hashlib
import re

import httpx
import numpy as np

from settings import get_settings

_TOKEN_RE = re.compile(r"[a-z0-9_]+")
FALLBACK_DIM = 256


def hash_embedding(text: str, dim: int = FALLBACK_DIM) -> list[float]:
    """Compute a deterministic L2-normalized n-gram hash vector when Ollama is offline."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return vec.tolist()

    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                tri = tok[i : i + 3].encode("utf-8")
                tdig = hashlib.blake2b(tri, digest_size=4).digest()
                tidx = int.from_bytes(tdig, "little") % dim
                vec[tidx] += 0.35

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec.round(6).tolist()


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed chunks with Ollama nomic-embed-text, falling back cleanly to local hash vectors."""
    if not texts:
        return []

    settings = get_settings()
    host = settings.ollama_host.rstrip("/")
    model = settings.ollama_embed_model
    vectors: list[list[float]] = []

    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            for text in texts:
                resp = await client.post(
                    f"{host}/api/embeddings",
                    json={"model": model, "prompt": text},
                )
                resp.raise_for_status()
                emb = resp.json().get("embedding")
                if not emb:
                    raise ValueError("Empty embedding returned by Ollama")
                arr = np.asarray(emb, dtype=np.float32)
                norm = float(np.linalg.norm(arr))
                if norm > 0:
                    arr /= norm
                vectors.append(arr.round(6).tolist())
        return vectors
    except Exception:
        return [hash_embedding(t) for t in texts]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity safely even if embedding dimensions differ."""
    if not a or not b or len(a) != len(b):
        return 0.0
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    return float(np.dot(va, vb) / denom) if denom > 0 else 0.0
