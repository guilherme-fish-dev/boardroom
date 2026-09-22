import math
import struct
from typing import Any


def pack_vector(vec: list[float]) -> bytes:
    """Serializes a list of floats into a binary blob using standard 32-bit floats."""
    if not vec:
        return b""
    return struct.pack(f"<{len(vec)}f", *vec)


def unpack_vector(blob: bytes) -> list[float]:
    """Deserializes a binary blob back into a list of floats."""
    if not blob:
        return []
    count = len(blob) // 4
    return list(struct.unpack(f"<{count}f", blob))


def cosine_similarity(v1: list[float], v2: list[float]) -> float:
    """Calculates cosine similarity between two vectors.
    Returns 0.0 if vectors have different lengths or either vector has zero magnitude.
    """
    if len(v1) != len(v2) or not v1:
        return 0.0

    dot = 0.0
    norm1 = 0.0
    norm2 = 0.0
    for a, b in zip(v1, v2):
        dot += a * b
        norm1 += a * a
        norm2 += b * b

    if norm1 <= 0.0 or norm2 <= 0.0:
        return 0.0

    return dot / (math.sqrt(norm1) * math.sqrt(norm2))


def rank_chunks(
    query_vec: list[float],
    chunks: list[dict[str, Any]],
    threshold: float = 0.4,
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """Ranks chunks by cosine similarity to query_vec.
    Filters out chunks with similarity < threshold and returns up to top_k chunks.
    Each returned chunk dictionary includes a 'similarity' float field.
    """
    scored = []
    for chunk in chunks:
        emb = chunk.get("embedding")
        if isinstance(emb, bytes):
            emb_vec = unpack_vector(emb)
        elif isinstance(emb, list):
            emb_vec = emb
        else:
            continue

        sim = cosine_similarity(query_vec, emb_vec)
        if sim >= threshold:
            scored.append((sim, chunk))

    scored.sort(key=lambda x: x[0], reverse=True)

    results = []
    for sim, chunk in scored[:top_k]:
        item = dict(chunk)
        item["similarity"] = sim
        results.append(item)

    return results
