from fastapi.testclient import TestClient

from app.main import create_app


def make_client(db):
    return TestClient(create_app())


def test_get_settings_returns_defaults(db):
    client = make_client(db)
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert body["llama_swap_base_url"] == "http://localhost:8080"
    assert body["default_vision_model"] == ""
    assert body["max_pending_per_group"] == "20"


def test_update_settings(db):
    client = make_client(db)
    resp = client.put(
        "/api/settings",
        json={
            "llama_swap_base_url": "http://localhost:9090",
            "default_vision_model": "qwen2-vl-7b",
            "max_pending_per_group": "10",
        },
    )
    assert resp.status_code == 200
    resp = client.get("/api/settings")
    assert resp.json()["default_vision_model"] == "qwen2-vl-7b"


def test_update_settings_rejects_invalid_max_pending(db):
    client = make_client(db)
    resp = client.put(
        "/api/settings",
        json={
            "llama_swap_base_url": "http://localhost:8080",
            "default_vision_model": "",
            "max_pending_per_group": "banana",
        },
    )
    assert resp.status_code == 422


def test_get_settings_includes_assistant_model_default(db):
    client = make_client(db)
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    assert resp.json()["assistant_model"] == ""


def test_update_settings_sets_assistant_model(db):
    client = make_client(db)
    resp = client.put(
        "/api/settings",
        json={
            "llama_swap_base_url": "http://localhost:8080",
            "default_vision_model": "",
            "max_pending_per_group": "20",
            "assistant_model": "mistral-small",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["assistant_model"] == "mistral-small"


def test_get_and_update_embedding_settings(db):
    client = make_client(db)
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert body["embedding_base_url"] == "http://localhost:8080"
    assert body["embedding_model"] == ""

    resp = client.put(
        "/api/settings",
        json={
            "llama_swap_base_url": "http://localhost:8080",
            "default_vision_model": "",
            "max_pending_per_group": "20",
            "embedding_base_url": "http://localhost:11434",
            "embedding_model": "nomic-embed-text",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["embedding_base_url"] == "http://localhost:11434"
    assert data["embedding_model"] == "nomic-embed-text"
