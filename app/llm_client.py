from __future__ import annotations

import httpx


def _raise_for_status_with_detail(response: httpx.Response) -> None:
    if response.is_success:
        return
    err_detail = ""
    try:
        data = response.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and "message" in err:
                err_detail = str(err["message"])
            elif isinstance(err, str):
                err_detail = err
            elif "message" in data:
                err_detail = str(data["message"])
            elif "detail" in data:
                err_detail = str(data["detail"])
    except Exception:
        pass

    if not err_detail:
        err_detail = response.text.strip()[:300] or response.reason_phrase or "Erro desconhecido"

    message = f"llama-swap ({response.status_code}): {err_detail}"
    raise httpx.HTTPStatusError(message, request=response.request, response=response)


def chat_completion(
    *,
    base_url: str,
    model: str,
    messages: list[dict],
    http_client: httpx.Client | None = None,
    image_base64: str | None = None,
    # Reasoning models can legitimately think for several minutes; 1800s is a safety net
    # against a truly hung connection (not real "thinking" time), not a normal ceiling —
    # without it, a dead connection would wedge this job in 'processing' forever and block
    # every other job behind it in the single-worker queue until the server is restarted.
    timeout: float | None = 1800.0,
) -> str:
    """Call the llama-swap OpenAI-compatible /v1/chat/completions endpoint.

    If image_base64 is given, it is attached to the last message as a
    multimodal `image_url` content part alongside its existing text.

    Raises:
        httpx.ConnectError: llama-swap is unreachable.
        httpx.TimeoutException: the request timed out.
        httpx.HTTPStatusError: llama-swap responded with an HTTP error status.
        ValueError: llama-swap responded with a 2xx status but an unexpected
            or malformed JSON body (e.g. missing/empty `choices`).
    """
    payload_messages = [dict(m) for m in messages]

    if image_base64 is not None and payload_messages:
        last = payload_messages[-1]
        text = last["content"]
        payload_messages[-1] = {
            "role": last["role"],
            "content": [
                {"type": "text", "text": text},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{image_base64}"},
                },
            ],
        }

    payload = {"model": model, "messages": payload_messages}

    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=timeout)
    try:
        response = client.post(f"{base_url}/v1/chat/completions", json=payload, timeout=timeout)
        _raise_for_status_with_detail(response)
        data = response.json()
        try:
            choice = data["choices"][0]["message"]
            content = choice.get("content")
            if (content is None or not str(content).strip()) and choice.get("reasoning_content"):
                content = choice["reasoning_content"]
            if content is None:
                raise KeyError("content")
            return content
        except (KeyError, IndexError) as exc:
            raise ValueError(f"resposta inesperada do llama-swap: {data}") from exc
    finally:
        if owns_client:
            client.close()


def list_models(
    *,
    base_url: str,
    http_client: httpx.Client | None = None,
    timeout: float = 10.0,
) -> list[str]:
    """Call the llama-swap OpenAI-compatible /v1/models endpoint and return model ids.

    Raises:
        httpx.ConnectError: if the server is unreachable.
        httpx.TimeoutException: if the request times out.
        httpx.HTTPStatusError: if the server responds with an error status.
        ValueError: if the response body doesn't have the expected shape.
    """
    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=timeout)
    try:
        response = client.get(f"{base_url}/v1/models", timeout=timeout)
        _raise_for_status_with_detail(response)
        data = response.json()
        try:
            return [item["id"] for item in data["data"]]
        except (KeyError, TypeError) as exc:
            raise ValueError(f"resposta inesperada do llama-swap: {data}") from exc
    finally:
        if owns_client:
            client.close()
