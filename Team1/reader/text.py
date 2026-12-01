
"""Normalize public-domain Gutenberg TXT files and retain ordered paragraph boundaries."""
from itertools import groupby
import re

from vendor.searchkit_parsers import split_block

from .gutenberg import END, START, SourceError


PARSER_VERSION = "gutenberg-txt-v1"
HEADING = re.compile(r"^(?:chapter|book|part|volume)\s+(?:[0-9]+|[ivxlcdm]+|one|two|three|four|five|six|seven|eight|nine|ten)(?:[\s.:—-].*|$)", re.I)


def text_blocks(path):
    """Yield (section title, body) with bounded blocks, dropping wrapper metadata."""
    active = False
    ended = False
    title = None
    paragraph = ""
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not active:
                active = bool(START.match(line))
                continue
            if END.match(line):
                ended = True
                break
            line = line.strip()
            if not line:
                if paragraph:
                    yield title, paragraph
                    paragraph = ""
                continue
            if len(line) <= 100 and HEADING.fullmatch(line):
                if paragraph:
                    yield title, paragraph
                    paragraph = ""
                title = line
                continue
            joined = f"{paragraph} {line}" if paragraph else line
            if len(joined) <= 1600:
                paragraph = joined
            else:
                for piece in split_block(joined, 1600):
                    yield title, piece
                paragraph = ""
    if not ended:
        raise SourceError("Original lacks a complete Gutenberg body")
    if paragraph:
        yield title, paragraph


def sections(path):
    for title, blocks in groupby(text_blocks(path), key=lambda row: row[0]):
        yield title, (body for _, body in blocks)
