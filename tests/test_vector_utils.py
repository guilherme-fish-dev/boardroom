import pytest

from app.vector_utils import pack_vector, unpack_vector, cosine_similarity, rank_chunks


def test_pack_unpack_vector():
    vec = [0.1, 0.25, -0.5, 0.99]
    blob = pack_vector(vec)
    assert isinstance(blob, bytes)
    unpacked = unpack_vector(blob)
    assert len(unpacked) == len(vec)
    for orig, unp in zip(vec, unpacked):
        assert pytest.approx(orig, rel=1e-4, abs=1e-5) == unp


def test_unpack_empty():
    assert unpack_vector(b"") == []
    assert pack_vector([]) == b""


def test_cosine_similarity_identical():
    v1 = [1.0, 2.0, 3.0]
    assert pytest.approx(cosine_similarity(v1, v1), 1e-4) == 1.0


def test_cosine_similarity_orthogonal():
    v1 = [1.0, 0.0]
    v2 = [0.0, 1.0]
    assert pytest.approx(cosine_similarity(v1, v2), 1e-4) == 0.0


def test_cosine_similarity_opposite():
    v1 = [1.0, 0.0]
    v2 = [-1.0, 0.0]
    assert pytest.approx(cosine_similarity(v1, v2), 1e-4) == -1.0


def test_cosine_similarity_zero_vector():
    v1 = [0.0, 0.0]
    v2 = [1.0, 1.0]
    assert cosine_similarity(v1, v2) == 0.0
    assert cosine_similarity(v1, v1) == 0.0


def test_rank_chunks():
    query_vec = [1.0, 0.0]
    chunks = [
        {"id": 1, "content": "Chunk 1", "embedding": pack_vector([1.0, 0.0])},
        {"id": 2, "content": "Chunk 2", "embedding": pack_vector([0.0, 1.0])},
        {"id": 3, "content": "Chunk 3", "embedding": pack_vector([0.8, 0.6])},
        {"id": 4, "content": "Chunk 4", "embedding": pack_vector([0.5, 0.5])},
    ]

    # Rank with top_k=2, threshold=0.5
    # Similarities: Chunk 1 = 1.0, Chunk 3 = 0.8, Chunk 4 = ~0.707, Chunk 2 = 0.0 (< 0.5)
    ranked = rank_chunks(query_vec, chunks, threshold=0.5, top_k=2)
    assert len(ranked) == 2
    assert ranked[0]["id"] == 1
    assert ranked[0]["similarity"] == pytest.approx(1.0, 1e-4)
    assert ranked[1]["id"] == 3
    assert ranked[1]["similarity"] == pytest.approx(0.8, 1e-4)


def test_rank_chunks_threshold_filters_all():
    query_vec = [1.0, 0.0]
    chunks = [
        {"id": 2, "content": "Chunk 2", "embedding": pack_vector([0.0, 1.0])},
    ]
    ranked = rank_chunks(query_vec, chunks, threshold=0.5, top_k=5)
    assert ranked == []
