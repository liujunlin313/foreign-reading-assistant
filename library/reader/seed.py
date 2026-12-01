
"""Build a reproducible seed list and download its original files."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import json
from pathlib import Path
import sys

from .gutenberg import Book, Gutenberg, SourceError


def download_seed(source: Gutenberg, raw: Path, manifest: Path, limit: int, on_book=None):
    existing = {}
    if manifest.exists():
        with manifest.open("rb+") as stream:
            while True:
                start = stream.tell()
                line = stream.readline()
                if not line:
                    break
                if not line.endswith(b"\n"):
                    stream.truncate(start)
                    break
                record = json.loads(line)
                existing[record["id"]] = Book(**record)
    selected = []
    audited = set()
    failures = []

    def candidates():
        yield from existing.values()
        yield from source.catalog(pages=max(20, (limit + 31) // 32 + 12))

    def fetch(book):
        try:
            original, checksum = source.original(book, raw)
            return book, original, checksum, None
        except SourceError as error:
            return book, None, None, str(error)

    with ThreadPoolExecutor(max_workers=4) as workers:
        books = iter(candidates())
        pending = deque()
        try:
            while len(selected) < limit:
                remaining = limit - len(selected)
                while len(pending) < min(4, remaining):
                    book = next(books, None)
                    if book is None:
                        break
                    if book.id in audited:
                        continue
                    audited.add(book.id)
                    pending.append(workers.submit(fetch, book))
                if not pending:
                    break
                book, original, checksum, error = pending.popleft().result()
                if error:
                    failures.append({"id": book.id, "error": error})
                    print(f"Skipped {book.id}: {error}", file=sys.stderr, flush=True)
                    continue
                if on_book is not None:
                    try:
                        on_book(book, original, checksum)
                    except SourceError as error:
                        failures.append({"id": book.id, "error": str(error)})
                        print(f"Skipped {book.id}: {error}", file=sys.stderr, flush=True)
                        continue
                if book.id not in existing:
                    with manifest.open("a", encoding="utf-8") as stream:
                        stream.write(json.dumps(asdict(book), ensure_ascii=False) + "\n")
                    existing[book.id] = book
                selected.append((book, original, checksum))
                if len(selected) % 25 == 0:
                    print(f"Prepared {len(selected)}/{limit} originals", file=sys.stderr, flush=True)
        finally:
            books.close()
    return selected, failures
