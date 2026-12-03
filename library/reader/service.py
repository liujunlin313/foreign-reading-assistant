
"""Book lookup and on-demand acquisition shared by CLI and HTTP."""
from dataclasses import asdict
from itertools import islice
import re

from . import db
from .matching import normalize
from reader_lexicon.titles import TitleQuery


def install(conn, source, book):
    # Serialize acquisition of this book across CLI and HTTP processes.
    conn.execute("SELECT pg_advisory_lock(889622, %s)", (book.id,))
    try:
        existing = db.get_book(conn, book.id)
        if existing:
            return {"status": "local", "book": existing}
        original, checksum = source.original(book, db.RAW)
        db.import_book(conn, book, original, checksum)
        return {"status": "downloaded", "book": db.get_book(conn, book.id)}
    finally:
        conn.execute("SELECT pg_advisory_unlock(889622, %s)", (book.id,))


def get_by_id(conn, source, book_id):
    existing = db.get_book(conn, book_id)
    if existing:
        return {"status": "local", "book": existing}
    book = next(source.catalog(book_id=book_id, language=""), None)
    if book is None:
        return {"status": "not_found", "id": book_id}
    return install(conn, source, book)


def match_rank(book, query):
    return TitleQuery(query).rank(book.title, " ".join(book.authors))


def discover(source, query, language="", limit=6):
    term = query.strip()
    if not 1 <= len(term) <= 200 or not 1 <= limit <= 20 or not re.fullmatch(r"(?:[a-z]{2,3})?", language):
        raise ValueError("Invalid discovery query")
    lookup = {"book_id": positive_id(term)} if term.isascii() and term.isdecimal() else {"query": term}
    records = source.catalog(**lookup, language=language)
    return {"items": [{"id": book.id, "kind": "book", "title": book.title, "authors": book.authors,
                       "language": book.language, "url": book.source_url, "source_name": "Project Gutenberg"}
                      for book in islice(records, limit)]}


def find_book(conn, source, query):
    query = query.strip()
    if not query or len(query) > 200:
        raise ValueError("Query must contain 1–200 characters")
    if query.isascii() and query.isdecimal():
        return get_by_id(conn, source, positive_id(query))
    key = normalize(query)
    if not key:
        raise ValueError("Enter a book title, author, or Gutenberg ID")
    local = db.find_local(conn, query)
    if local:
        best_local = [public_local(row) for row in local if row["rank"] == local[0]["rank"]]
        if local[0]["rank"] <= 1 and len(best_local) == 1:
            return {"status": "local", "book": best_local[0]}
        return {"status": "local_candidates", "candidates": [public_local(row) for row in local]}

    candidates = {}
    for book in source.catalog(query=query, pages=8, language=""):
        rank = match_rank(book, key)
        if rank is not None:
            match = (rank, -book.downloads, book.id, book)
            previous = candidates.get(book.id)
            if previous is None or match[:3] < previous[:3]:
                candidates[book.id] = match
    ranked = sorted(candidates.values(), key=lambda match: match[:3])
    if not ranked:
        return {"status": "not_found", "query": query}
    rank, _, _, book = ranked[0]
    tied = [row for row in ranked if row[0] == rank]
    if rank >= 2 or len(tied) > 1:
        return {"status": "candidates", "candidates": [asdict(row[-1]) for row in ranked[:12]]}
    return install(conn, source, book)


def public_local(row):
    return {key: value for key, value in row.items() if key != "rank"}


def positive_id(value):
    try:
        number = int(value)
    except ValueError as error:
        raise ValueError("Book ID must be a positive integer") from error
    if not 1 <= number <= 2147483647:
        raise ValueError("Book ID out of range")
    return number


def pagination(section, offset, limit):
    if not 0 <= section <= 2147483647 or not 0 <= offset <= 2147483647 or not 1 <= limit <= 200:
        raise ValueError("Section and offset must be nonnegative and limit must be 1–200")
