import httpx
import pytest

from app.embedding_client import get_embeddings


def test_get_embeddings_empty_list():
    assert get_embeddings([], base_url="http://localhost:8080", model="test-embed") == []


def test_get_embeddings_success():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "http://localhost:8080/v1/embeddings"
        payload = request.read().decode("utf-8")
        assert "text-embed" in payload
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.3, 0.4]},
                    {"index": 0, "embedding": [0.1, 0.2]},
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)

    result = get_embeddings(
        ["hello", "world"],
        base_url="http://localhost:8080",
        model="text-embed",
        http_client=client,
    )
    # Check that it ordered by index
    assert result == [[0.1, 0.2], [0.3, 0.4]]


def test_get_embeddings_error_status():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "Model not loaded"}})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)

    with pytest.raises(httpx.HTTPStatusError) as exc_info:
        get_embeddings(["test"], base_url="http://localhost:8080", model="text-embed", http_client=client)
    assert "Model not loaded" in str(exc_info.value)


def test_get_embeddings_invalid_response():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"invalid": "payload"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)

    with pytest.raises(ValueError):
        get_embeddings(["test"], base_url="http://localhost:8080", model="text-embed", http_client=client)
