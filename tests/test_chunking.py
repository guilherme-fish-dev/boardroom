import pytest

from app.chunking import chunk_text


def test_chunk_text_empty():
    assert chunk_text("") == []
    assert chunk_text("   \n\t  ") == []


def test_chunk_text_short():
    text = "Este é um texto curto sobre engenharia de prompt."
    chunks = chunk_text(text, chunk_size=200, overlap=30)
    assert len(chunks) == 1
    assert chunks[0] == text


def test_chunk_text_paragraphs_split():
    p1 = "Parágrafo 1 com explicações sobre o papel do agente de prompts. Detalha como formatar mensagens."
    p2 = "Parágrafo 2 com exemplos práticos de zero-shot, few-shot e chain-of-thought para modelos locais."
    p3 = "Parágrafo 3 com instruções de restrição de persona e formatação de saídas em JSON puro."
    full_text = f"{p1}\n\n{p2}\n\n{p3}"

    chunks = chunk_text(full_text, chunk_size=120, overlap=20)
    assert len(chunks) >= 3
    # Check that each paragraph's core content appears in at least one chunk
    combined = " ".join(chunks)
    assert "Parágrafo 1" in combined
    assert "Parágrafo 2" in combined
    assert "Parágrafo 3" in combined


def test_chunk_text_long_without_newlines():
    # A single very long sentence
    text = "palavra " * 300  # 2400 chars
    chunks = chunk_text(text, chunk_size=500, overlap=50)
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk) <= 600  # reasonably bounded
