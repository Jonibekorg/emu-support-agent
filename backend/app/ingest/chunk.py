"""Splits a long text into small overlapping chunks for search."""

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

# Where we prefer to cut, best first: paragraph, line, sentence, word.
BREAKS = ("\n\n", "\n", ". ", "! ", "? ", " ")


def split_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Every chunk is an exact piece of the text, so a citation can show the real passage."""
    if not 0 <= overlap < size // 2:
        raise ValueError("overlap must be at least 0 and less than half of size")

    text = text.strip()
    chunks = []
    start = 0
    while start < len(text):
        end = _find_end(text, start, size)
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        start = _next_start(text, end, overlap)
    return chunks


def _find_end(text: str, start: int, size: int) -> int:
    """The best place to cut in the second half of the chunk."""
    limit = start + size
    if limit >= len(text):
        return len(text)
    for mark in BREAKS:
        position = text.rfind(mark, start + size // 2, limit)
        if position != -1:
            return position + len(mark)
    return limit  # One very long word: cut it.


def _next_start(text: str, end: int, overlap: int) -> int:
    """Step back so neighbours share some text, but do not start in the middle of a word."""
    start = end - overlap
    for position in range(start, end):
        if text[position].isspace():
            return position + 1
    return start
