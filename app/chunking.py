import re


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 150) -> list[str]:
    """Splits a document text into smaller chunks with overlap.
    Prefers splitting at natural boundaries (paragraphs, lines, sentence endings, spaces).
    """
    clean_text = text.strip()
    if not clean_text:
        return []

    if len(clean_text) <= chunk_size:
        return [clean_text]

    chunks: list[str] = []
    start = 0
    total_len = len(clean_text)

    while start < total_len:
        end = start + chunk_size

        if end >= total_len:
            chunk = clean_text[start:].strip()
            if chunk:
                chunks.append(chunk)
            break

        # Look for a natural break point in the search window near the end
        search_window = clean_text[start:end]
        lookback_limit = max(0, int(len(search_window) * 0.75))

        split_point = -1
        for delim in ["\n\n", "\r\n\r\n", "\n", ". ", "! ", "? ", "; ", " "]:
            idx = search_window.rfind(delim, lookback_limit)
            if idx != -1:
                split_point = idx + len(delim)
                break

        if split_point == -1 or split_point == 0:
            split_point = len(search_window)

        actual_end = start + split_point
        chunk = clean_text[start:actual_end].strip()
        if chunk:
            chunks.append(chunk)

        # Move forward, stepping back by overlap from actual_end
        next_start = max(start + 1, actual_end - overlap)
        if next_start <= start:
            next_start = start + chunk_size
        start = next_start

    return chunks
