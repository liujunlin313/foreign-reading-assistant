"""Text block splitter migrated from the universal search suite batch parser."""
from collections.abc import Iterable


def split_block(text: str, limit: int) -> Iterable[str]:
    start = 0
    while len(text) - start > limit:
        end = text.rfind(" ", start + limit // 2, start + limit + 1)
        if end < 0:
            end = start + limit
        piece = text[start:end].strip()
        if piece:
            yield piece
        start = end
    if remaining := text[start:].strip():
        yield remaining
