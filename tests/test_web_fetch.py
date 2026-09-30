from __future__ import annotations

import httpx
import pytest

from app.web_fetch import html_to_markdown, web_fetch


def test_web_fetch_rejects_invalid_url():
    with pytest.raises(ValueError, match="http:// ou https://"):
        web_fetch("ftp://example.com/file")

    with pytest.raises(ValueError, match="http:// ou https://"):
        web_fetch("nota-url")


def test_html_to_markdown_basic_tags():
    html = """
    <!DOCTYPE html>
    <html>
      <head>
        <title>Ignorado no body</title>
        <style>body { background: #fff; }</style>
        <script>console.log("secret");</script>
      </head>
      <body>
        <h1>Título Principal</h1>
        <p>Este é um <strong>parágrafo</strong> de teste com <a href="https://example.com">link exemplo</a>.</p>
        <h2>Subtítulo</h2>
        <ul>
          <li>Primeiro item</li>
          <li>Segundo item</li>
        </ul>
        <noscript>Sem JS</noscript>
      </body>
    </html>
    """
    md = html_to_markdown(html)
    assert "# Título Principal" in md
    assert "## Subtítulo" in md
    assert "[link exemplo](https://example.com)" in md
    assert "- Primeiro item" in md
    assert "- Segundo item" in md
    assert "console.log" not in md
    assert "background: #fff" not in md
    assert "Sem JS" not in md


def test_web_fetch_html_conversion():
    html_content = (
        "<html><body><h1>Documentação</h1><p>Conteúdo da página.</p></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://example.com/docs"
        assert "Mozilla" in request.headers["user-agent"]
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text=html_content,
        )

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    result = web_fetch("https://example.com/docs", http_client=client)

    assert "# Documentação" in result
    assert "Conteúdo da página." in result


def test_web_fetch_text_direct():
    text_content = "# Markdown direto\nLinha 1\nLinha 2"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/markdown; charset=utf-8"},
            text=text_content,
        )

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    result = web_fetch("https://example.com/readme.md", http_client=client)

    assert result == text_content


def test_web_fetch_cloudflare_challenge_retry():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.headers.get("user-agent", ""))
        if len(calls) == 1:
            return httpx.Response(
                403,
                headers={"cf-mitigated": "challenge", "content-type": "text/html"},
                text="<html>Blocked by CF</html>",
            )
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<html><body><h1>Sucesso no retry</h1></body></html>",
        )

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    result = web_fetch("https://protected.example.com", http_client=client)

    assert len(calls) == 2
    assert "Mozilla" in calls[0]
    assert calls[1] == "opencode"
    assert "# Sucesso no retry" in result


def test_web_fetch_http_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="Not Found")

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    with pytest.raises(httpx.HTTPStatusError):
        web_fetch("https://example.com/not-found", http_client=client)


def test_web_fetch_content_length_limit():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-length": str(10 * 1024 * 1024)},
            text="muito grande",
        )

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    with pytest.raises(ValueError, match="Limite de tamanho"):
        web_fetch("https://example.com/big-file", http_client=client)


def test_web_fetch_truncation():
    giant_html = "<html><body><p>" + ("Palavra " * 3000) + "</p></body></html>"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text=giant_html,
        )

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    result = web_fetch("https://example.com/giant", http_client=client, max_chars=1000)

    assert len(result) < 1500
    assert "[Conteúdo truncado" in result
