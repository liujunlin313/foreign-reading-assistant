
"""Gutendex book discovery and bounded downloads from Gutenberg's official mirror."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from heapq import nsmallest
import csv
import hashlib
import http.client
import json
from pathlib import Path
import re
import tempfile
from threading import Lock
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from reader_lexicon.titles import TitleQuery, variants


CATALOG = "https://gutendex.com/books/"
MIRROR = "https://gutenberg.pglaf.org"
CATALOG_SNAPSHOT = "https://ropensci.r-universe.dev/gutenbergr/data/gutenberg_metadata/csv"
MAX_BOOK_BYTES = 32 * 1024 * 1024


@dataclass(frozen=True)
class Book:
    id: int
    title: str
    authors: tuple[str, ...]
    downloads: int = 0
    language: str = "en"

    @property
    def source_url(self):
        return f"https://www.gutenberg.org/ebooks/{self.id}"

    @property
    def download_url(self):
        return f"{MIRROR}/cache/epub/{self.id}/pg{self.id}.txt"


class SourceError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Gutenberg:
    def __init__(self, snapshot: Path | None = None):
        self.opener = build_opener(NoRedirect())
        self.lock = Lock()
        self.next_request = 0.0
        self.snapshot = snapshot

    def request(self, url):
        parsed = urlsplit(url)
        if parsed.netloc not in {"gutendex.com", "www.gutenberg.org", "gutenberg.pglaf.org", "ropensci.r-universe.dev"} or parsed.scheme != "https":
            raise SourceError("Unexpected host in catalog or download link")
        with self.lock:
            time.sleep(max(0.0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + 0.5
        # The public catalog accepts curl's client profile on the current network.
        headers = {"User-Agent": "curl/8.10.1"} if parsed.netloc == "gutendex.com" else {
            "User-Agent": "ForeignReader/1.0", "Accept": "text/plain",
        }
        return self.opener.open(Request(url, headers=headers), timeout=40)

    def retry(self, operation):
        for attempt in range(3):
            try:
                return operation()
            except HTTPError as error:
                status = error.code
                retry_after = error.headers.get("Retry-After", "")
                error.close()
                if status == 429:
                    delay = min(int(retry_after), 120) if retry_after.isascii() and retry_after.isdecimal() else 5
                    with self.lock:
                        self.next_request = max(self.next_request, time.monotonic() + delay)
                if status != 429 and not 500 <= status <= 599 or attempt == 2:
                    raise SourceError(f"Source returned HTTP {status}") from error
            except (OSError, http.client.HTTPException) as error:
                if attempt == 2:
                    raise SourceError(f"Source connection failed: {error}") from error
            time.sleep(2 ** attempt)

    def catalog(self, *, query: str | None = None, book_id: int | None = None, pages=1, language="en"):
        if self.snapshot is not None:
            records = self.snapshot_catalog(query, book_id, pages, language)
            try:
                first = next(records, None)
            except SourceError:
                if query is None and book_id is None:
                    raise
                first = None
            if first is not None:
                yield first
                yield from records
                return
            if query is None and book_id is None:
                return
        params = {"copyright": "false"}
        if language:
            params["languages"] = language
        if query is not None:
            names = variants(query)
            params["search"] = next((n for n in names if " " in n and n.isascii()), query)
        if book_id is not None:
            params["ids"] = str(book_id)
        next_page = CATALOG + "?" + urlencode(params)
        seen = set()
        for _ in range(pages):
            if not next_page or next_page in seen:
                return
            seen.add(next_page)

            def get_page():
                with self.request(next_page) as response:
                    payload = response.read(2_000_001)
                    if len(payload) > 2_000_000:
                        raise SourceError("Catalog response is too large")
                    try:
                        return json.loads(payload)
                    except ValueError as error:
                        raise SourceError("Catalog returned invalid JSON") from error

            result = self.retry(get_page)
            if not isinstance(result, dict) or not isinstance(result.get("results"), list):
                raise SourceError("Unexpected catalog response")
            for row in result["results"]:
                book = parse_book(row, language)
                if book is not None:
                    yield book
            next_link = result.get("next")
            if next_link is not None and not isinstance(next_link, str):
                raise SourceError("Unexpected next-page link")
            next_page = urljoin(next_page, next_link) if next_link else None

    def snapshot_catalog(self, query, book_id, pages, language="en"):
        if not self.snapshot.exists():
            self.fetch_snapshot()
        remaining = pages * 32
        mtime = self.snapshot.stat().st_mtime_ns
        if query and book_id is None:
            yield from _snapshot_matches(self.snapshot, mtime, query, language, remaining)
            return
        books = _snapshot_books(self.snapshot, mtime)
        candidates = (b for b in books if (not language or b.language == language)
                      and (book_id is None or b.id == book_id))
        from itertools import islice
        yield from islice(candidates, remaining)

    def fetch_snapshot(self):
        self.snapshot.parent.mkdir(parents=True, exist_ok=True)

        def fetch():
            with self.request(CATALOG_SNAPSHOT) as response:
                with tempfile.NamedTemporaryFile(dir=self.snapshot.parent, suffix=".part", delete=False) as output:
                    partial = Path(output.name)
                    try:
                        total = 0
                        while chunk := response.read(65_536):
                            total += len(chunk)
                            if total > 32 * 1024 * 1024:
                                raise SourceError("Catalog snapshot is too large")
                            output.write(chunk)
                        output.close()
                        with partial.open(encoding="utf-8-sig") as stream:
                            if not stream.readline().startswith("gutenberg_id,title,author,"):
                                raise SourceError("Unexpected catalog snapshot format")
                        length = response.headers.get("Content-Length")
                        if length and total != int(length):
                            raise http.client.IncompleteRead(b"", int(length) - total)
                        partial.replace(self.snapshot)
                    finally:
                        output.close()
                        partial.unlink(missing_ok=True)

        self.retry(fetch)

    def original(self, book: Book, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        original = folder / f"{book.id}.txt"
        if original.is_file() and original.stat().st_size <= MAX_BOOK_BYTES and has_body_markers(original):
            with original.open("rb") as stream:
                return original, hashlib.file_digest(stream, "sha256").hexdigest()

        def fetch(url):
            with self.request(url) as response:
                if response.headers.get_content_type() != "text/plain":
                    raise SourceError("Mirror did not return plain text")
                with tempfile.NamedTemporaryFile(dir=folder, prefix=f"{book.id}-", suffix=".part", delete=False) as output:
                    partial = Path(output.name)
                    try:
                        digest = hashlib.sha256()
                        total = 0
                        while chunk := response.read(65_536):
                            total += len(chunk)
                            if total > MAX_BOOK_BYTES:
                                raise SourceError("Book exceeds the size limit")
                            output.write(chunk)
                            digest.update(chunk)
                        length = response.headers.get("Content-Length")
                        if not total or (length and total != int(length)):
                            raise http.client.IncompleteRead(b"", int(length or 1) - total)
                        output.close()
                        if not has_body_markers(partial):
                            raise SourceError("Missing Gutenberg start/end markers")
                        partial.replace(original)
                        return original, digest.hexdigest()
                    finally:
                        output.close()
                        partial.unlink(missing_ok=True)

        try:
            return self.retry(lambda: fetch(book.download_url))
        except SourceError:
            return self.retry(lambda: fetch(f"https://www.gutenberg.org/cache/epub/{book.id}/pg{book.id}.txt"))


START = re.compile(r"^\s*\*{3}\s*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK\b", re.I)
END = re.compile(r"^\s*\*{3}\s*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK\b", re.I)


def has_body_markers(path):
    started = False
    try:
        with path.open(encoding="utf-8-sig") as stream:
            for line in stream:
                if not started and START.match(line):
                    started = True
                elif started and END.match(line):
                    return True
    except UnicodeDecodeError:
        return False
    return False


@lru_cache(maxsize=2)
def _snapshot_books(path, mtime):
    books = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["has_text"] != "TRUE" or row["rights"] != "Public domain in the USA.":
                continue
            number = int(row["gutenberg_id"])
            title = " ".join(row["title"].split())
            if title and number not in books:
                author = row["author"].strip()
                books[number] = Book(number, title, (author,) if author else (),
                                     language=row["language"].split("/")[0])
    return tuple(books.values())


def parse_book(row, language="en"):
    if (row.get("copyright") is not False or row.get("media_type") != "Text"
            or not row.get("languages") or (language and language not in row["languages"])):
        return None
    book_id = row.get("id")
    title = row.get("title")
    if type(book_id) is not int or not 1 <= book_id <= 2147483647 or not isinstance(title, str) or not title.strip():
        return None
    authors = tuple(author["name"] for author in row.get("authors", ()) if author.get("name"))
    return Book(book_id, title.strip(), authors, row.get("download_count", 0), row["languages"][0])


@lru_cache(maxsize=128)
def _snapshot_matches(path, mtime, query, language, limit):
    matcher = TitleQuery(query)
    ranked = ((rank, book.id, book) for book in _snapshot_books(path, mtime)
              if (not language or language == book.language)
              and (rank := matcher.rank(book.title, " ".join(book.authors))) is not None)
    return tuple(b for _, _, b in nsmallest(limit, ranked))
