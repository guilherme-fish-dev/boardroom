from fastapi.testclient import TestClient

from app.main import create_app


def make_client(db):
    return TestClient(create_app())


def test_get_models_returns_list(db, monkeypatch):
    monkeypatch.setattr(
        "app.routers.models.list_models",
        lambda **kwargs: ["qwen2.5-7b", "llava-7b"],
    )
    client = make_client(db)

    resp = client.get("/api/models")

    assert resp.status_code == 200
    assert resp.json() == {"models": ["qwen2.5-7b", "llava-7b"]}


def test_get_models_returns_502_on_failure(db, monkeypatch):
    def _raise(**kwargs):
        raise RuntimeError("connection refused")

    monkeypatch.setattr("app.routers.models.list_models", _raise)
    client = make_client(db)

    resp = client.get("/api/models")

    assert resp.status_code == 502
    assert "connection refused" in resp.json()["detail"]


def test_get_models_embedding_source_uses_embedding_base_url(db, monkeypatch):
    from app.db import get_connection

    conn = get_connection()
    try:
        conn.execute(
            "UPDATE settings SET value = ? WHERE key = 'embedding_base_url'",
            ("http://localhost:11434",),
        )
        conn.commit()
    finally:
        conn.close()

    calls = []

    def _fake(**kwargs):
        calls.append(kwargs["base_url"])
        return ["nomic-embed-text"]

    monkeypatch.setattr("app.routers.models.list_models", _fake)
    client = make_client(db)

    resp = client.get("/api/models", params={"source": "embedding"})

    assert resp.status_code == 200
    assert resp.json() == {"models": ["nomic-embed-text"]}
    assert calls == ["http://localhost:11434"]
