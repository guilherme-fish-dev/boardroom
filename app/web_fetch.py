from __future__ import annotations

from html.parser import HTMLParser
import re

import httpx

MAX_RESPONSE_SIZE = 5 * 1024 * 1024  # 5MB
DEFAULT_MAX_CHARS = 15000
DEFAULT_TIMEOUT = 15.0

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/markdown;q=1.0, text/x-markdown;q=0.9, text/plain;q=0.8, "
        "text/html;q=0.7, */*;q=0.1"
    ),
    "Accept-Language": "en-US,en;q=0.9,pt-BR;q=0.8,pt;q=0.7",
}


class _HTMLToMarkdownParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.output: list[str] = []
        self.skip_tags = {
            "script",
            "style",
            "noscript",
            "iframe",
            "svg",
            "object",
            "embed",
            "head",
        }
        self.skip_depth = 0
        self.current_link: str | None = None
        self.link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower in self.skip_tags:
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return

        attr_dict = {k.lower(): v for k, v in attrs if v is not None}

        if tag_lower in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = int(tag_lower[1])
            self.output.append(f"\n\n{'#' * level} ")
        elif tag_lower in ("p", "div", "section", "article", "header", "footer", "main"):
            self.output.append("\n\n")
        elif tag_lower == "br":
            self.output.append("\n")
        elif tag_lower == "li":
            self.output.append("\n- ")
        elif tag_lower == "a" and "href" in attr_dict:
            href = attr_dict["href"]
            if href.startswith("http://") or href.startswith("https://") or href.startswith("/"):
                self.current_link = href
                self.link_text = []

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in self.skip_tags:
            if self.skip_depth > 0:
                self.skip_depth -= 1
            return
        if self.skip_depth > 0:
            return

        if tag_lower == "a" and self.current_link:
            text = "".join(self.link_text).strip()
            if text:
                self.output.append(f"[{text}]({self.current_link})")
            elif self.current_link:
                self.output.append(self.current_link)
            self.current_link = None
            self.link_text = []
        elif tag_lower in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "section", "article"):
            self.output.append("\n")

    def handle_data(self, data: str) -> None:
        if self.skip_depth > 0:
            return
        if self.current_link is not None:
            self.link_text.append(data)
        else:
            self.output.append(data)


def html_to_markdown(html_content: str) -> str:
    """Converte conteúdo HTML em texto Markdown limpo e legível."""
    parser = _HTMLToMarkdownParser()
    parser.feed(html_content)
    raw_text = "".join(parser.output)

    # Normalização de quebras de linha e espaçamentos repetidos
    lines = [line.strip() for line in raw_text.splitlines()]
    cleaned_lines: list[str] = []
    blank_count = 0

    for line in lines:
        if not line:
            blank_count += 1
            if blank_count <= 1:
                cleaned_lines.append("")
        else:
            blank_count = 0
            cleaned_lines.append(line)

    return "\n".join(cleaned_lines).strip()


def web_fetch(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    http_client: httpx.Client | None = None,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """Busca o conteúdo de uma página web diretamente via HTTP, sem chaves de API.

    Inspirado na tool webfetch do OpenCode:
    - Validação de protocolo (http:// ou https://)
    - Headers de navegador moderno com fallback automático para User-Agent 'opencode'
      em caso de bloqueio por desafio Cloudflare (403 + cf-mitigated: challenge)
    - Limite de resposta para evitar estouro de memória
    - Conversão automática de HTML para Markdown legível
    - Truncamento gracioso se o conteúdo for excessivamente longo
    """
    if not (url.startswith("http://") or url.startswith("https://")):
        raise ValueError("A URL deve começar com http:// ou https://")

    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=timeout, follow_redirects=True)

    try:
        response = client.get(url, headers=DEFAULT_HEADERS, timeout=timeout)

        # Retry com User-Agent alternativo se bloqueado por desafio Cloudflare (idêntico ao OpenCode)
        if (
            response.status_code == 403
            and response.headers.get("cf-mitigated") == "challenge"
        ):
            fallback_headers = {**DEFAULT_HEADERS, "User-Agent": "opencode"}
            response = client.get(url, headers=fallback_headers, timeout=timeout)

        response.raise_for_status()

        content_length = response.headers.get("content-length")
        if content_length and int(content_length) > MAX_RESPONSE_SIZE:
            raise ValueError(f"Limite de tamanho excedido ({content_length} bytes > 5MB)")

        body_bytes = response.content
        if len(body_bytes) > MAX_RESPONSE_SIZE:
            raise ValueError(f"Limite de tamanho excedido ({len(body_bytes)} bytes > 5MB)")

        content_type = response.headers.get("content-type", "").lower()
        encoding = response.encoding or "utf-8"
        raw_text = body_bytes.decode(encoding, errors="replace")

        if "text/html" in content_type:
            content = html_to_markdown(raw_text)
        else:
            content = raw_text.strip()

        if len(content) > max_chars:
            content = content[:max_chars].rstrip() + f"\n\n[Conteúdo truncado após {max_chars} caracteres]"

        return content

    finally:
        if owns_client:
            client.close()
