
"""Book lookup and on-demand acquisition shared by CLI and HTTP."""
from dataclasses import asdict

from . import db
from .matching import normalize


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
    book = next(source.catalog(book_id=book_id), None)
    if book is None:
        return {"status": "not_found", "id": book_id}
    return install(conn, source, book)


def match_rank(book, query):
    title = normalize(book.title)
    authors = normalize(" ".join(book.authors))
    if query == title:
        return 0
    if title.startswith(query + " "):
        return 1
    if f" {query} " in f" {title} ":
        return 2
    words = set(query.split())
    if words.issubset(set(f"{title} {authors}".split())):
        return 3
    return None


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
    if local and local[0]["rank"] <= 1:
        best_local = [public_local(row) for row in local if row["rank"] == local[0]["rank"]]
        if len(best_local) == 1:
            return {"status": "local", "book": best_local[0]}
        if local[0]["rank"] == 0:
            return {"status": "local_candidates", "candidates": best_local}

    candidates = {}
    for book in source.catalog(query=query, pages=8):
        rank = match_rank(book, key)
        if rank is not None:
            match = (rank, -book.downloads, book.id, book)
            previous = candidates.get(book.id)
            if previous is None or match[:3] < previous[:3]:
                candidates[book.id] = match
    ranked = sorted(candidates.values(), key=lambda match: match[:3])
    if not ranked:
        return {"status": "local_candidates", "candidates": [public_local(row) for row in local]} if local else {
            "status": "not_found", "query": query,
        }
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
