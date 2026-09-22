from unittest.mock import patch

from fastapi.testclient import TestClient

from app.db import get_connection
from app.main import create_app


def make_client(db):
    return TestClient(create_app())


def _create_agent(client) -> int:
    resp = client.post(
        "/api/agents",
        json={
            "name": "prompt_engineer",
            "persona_prompt": "Expert prompt engineer",
            "model_name": "qwen2.5-7b",
        },
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_list_documents_agent_not_found(db):
    client = make_client(db)
    resp = client.get("/api/agents/9999/documents")
    assert resp.status_code == 404


def test_upload_txt_document(db):
    client = make_client(db)
    agent_id = _create_agent(client)

    content = b"Regra 1: Seja direto.\n\nRegra 2: Use poucos exemplos.\n\nRegra 3: Formate em JSON."
    files = {"file": ("guia_prompts.txt", content, "text/plain")}

    with patch("app.routers.agent_documents.get_embeddings") as mock_emb:
        # Mock embeddings to return 2D vector for each chunk
        mock_emb.side_effect = lambda texts, **kwargs: [[0.1, 0.2] for _ in texts]
        resp = client.post(f"/api/agents/{agent_id}/documents", files=files)

    assert resp.status_code == 201
    data = resp.json()
    assert data["filename"] == "guia_prompts.txt"
    assert data["file_type"] == "txt"
    assert data["file_size"] == len(content)
    assert data["chunk_count"] >= 1

    # Verify listing
    resp_list = client.get(f"/api/agents/{agent_id}/documents")
    assert resp_list.status_code == 200
    docs = resp_list.json()
    assert len(docs) == 1
    assert docs[0]["id"] == data["id"]
    assert docs[0]["chunk_count"] == data["chunk_count"]

    # Verify chunks in database
    conn = get_connection()
    try:
        chunks = conn.execute(
            "SELECT * FROM agent_document_chunks WHERE document_id = ?", (data["id"],)
        ).fetchall()
        assert len(chunks) == data["chunk_count"]
        assert len(chunks[0]["embedding"]) > 0
    finally:
        conn.close()


def test_upload_unsupported_file_type(db):
    client = make_client(db)
    agent_id = _create_agent(client)

    files = {"file": ("script.exe", b"binarycontent", "application/octet-stream")}
    resp = client.post(f"/api/agents/{agent_id}/documents", files=files)
    assert resp.status_code == 400
    assert "Formato de arquivo não suportado" in resp.json()["detail"]


def test_delete_document(db):
    client = make_client(db)
    agent_id = _create_agent(client)

    files = {"file": ("manual.md", b"# Manual de Prompts\nDetalhes aqui.", "text/markdown")}
    with patch("app.routers.agent_documents.get_embeddings") as mock_emb:
        mock_emb.return_value = [[0.1, 0.2]]
        created = client.post(f"/api/agents/{agent_id}/documents", files=files).json()

    doc_id = created["id"]
    del_resp = client.delete(f"/api/agents/{agent_id}/documents/{doc_id}")
    assert del_resp.status_code == 204

    # Verify deleted from list
    list_resp = client.get(f"/api/agents/{agent_id}/documents")
    assert list_resp.json() == []

    # Verify chunks removed
    conn = get_connection()
    try:
        chunks = conn.execute(
            "SELECT * FROM agent_document_chunks WHERE document_id = ?", (doc_id,)
        ).fetchall()
        assert chunks == []
    finally:
        conn.close()


def test_delete_document_not_found(db):
    client = make_client(db)
    agent_id = _create_agent(client)
    resp = client.delete(f"/api/agents/{agent_id}/documents/9999")
    assert resp.status_code == 404
