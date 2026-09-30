from __future__ import annotations

import httpx

from app.llm_client import _raise_for_status_with_detail


def get_embeddings(
    texts: list[str] | str,
    *,
    base_url: str,
    model: str,
    http_client: httpx.Client | None = None,
    timeout: float = 60.0,
    batch_size: int = 32,
) -> list[list[float]]:
    """Calls an OpenAI-compatible /v1/embeddings endpoint.

    Args:
        texts: A single text string or list of text strings.
        base_url: Base URL of the API server (e.g. http://localhost:8080).
        model: Name of the embedding model.
        http_client: Optional existing httpx.Client instance.
        timeout: Request timeout in seconds.
        batch_size: Maximum number of texts to embed in a single HTTP request.

    Returns:
        A list of float lists representing the embeddings corresponding to each input text.
    """
    if isinstance(texts, str):
        input_list = [texts]
    else:
        input_list = list(texts)

    if not input_list:
        return []

    url = f"{base_url.rstrip('/')}/v1/embeddings"
    client = http_client or httpx.Client(timeout=timeout)
    all_embeddings: list[list[float]] = []

    try:
        for i in range(0, len(input_list), batch_size):
            batch = input_list[i : i + batch_size]
            payload = {
                "model": model,
                "input": batch,
            }
            response = client.post(url, json=payload)
            _raise_for_status_with_detail(response)
            data = response.json()

            if not isinstance(data, dict) or "data" not in data or not isinstance(data["data"], list):
                raise ValueError(f"Unexpected response format from embeddings endpoint: {data}")

            # Sort data by index if index is present, to guarantee input ordering within batch
            items = data["data"]
            try:
                sorted_items = sorted(items, key=lambda x: x.get("index", 0))
            except Exception:
                sorted_items = items

            for item in sorted_items:
                if not isinstance(item, dict) or "embedding" not in item:
                    raise ValueError(f"Missing 'embedding' in embedding response item: {item}")
                all_embeddings.append(item["embedding"])
    finally:
        if http_client is None:
            client.close()

    return all_embeddings
