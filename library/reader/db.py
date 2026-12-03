
"""PostgreSQL persistence for book metadata, versions and pageable text."""
from functools import lru_cache
from contextlib import closing
from reader_lexicon.analysis import occurrences
from reader_lexicon.titles import TitleQuery
from reading_terms import profile
import hashlib
from heapq import nsmallest
import os
import re
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from reading_metrics import ENGLISH_METHOD, reading_difficulty

from .gutenberg import SourceError
from .matching import normalize
from .text import PARSER_VERSION, sections


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
SEED = DATA / "seed.jsonl"
CATALOG = DATA / "gutenbergr.csv"
LICENSE = "Project Gutenberg: catalog marks this edition public domain in the United States."


def connect():
    url = os.environ.get("READER_DATABASE_URL")
    if not url and (ROOT / ".env").exists():
        with (ROOT / ".env").open(encoding="utf-8-sig") as stream:
            for line in stream:
                key, sep, value = line.partition("=")
                if sep and key.strip() == "READER_DATABASE_URL":
                    url = value.strip().strip('"').strip("'")
                    break
    if not url and os.environ.get("PGHOST"):
        url = ""  # Let libpq read PGHOST, PGUSER, PGPASSWORD and PGDATABASE.
    if url is None:
        raise ValueError("Set READER_DATABASE_URL or configure libpq with PGHOST")
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=5, autocommit=True)


def rate_book(conn, book_id, version, language="en"):
    # Sample within three chapters spread across the book, including single-chapter works.
    sections = conn.execute("""SELECT section_no, block_count FROM sections WHERE book_id=%s AND version_id=%s
                               ORDER BY section_no""", (book_id, version)).fetchall()
    if not sections:
        return
    samples = {}
    for fraction in (0.2, 0.5, 0.8):
        section = sections[int((len(sections) - 1) * fraction)]
        start = max(0, int(section["block_count"] * fraction) - 3)
        rows = conn.execute("""SELECT block_no, body FROM blocks WHERE book_id=%s AND version_id=%s
                               AND section_no=%s AND block_no >= %s ORDER BY block_no LIMIT 7""",
                            (book_id, version, section["section_no"], start)).fetchall()
        for row in rows:
            samples[(section["section_no"], row["block_no"])] = row["body"]
    level, detail = reading_difficulty("\n".join(samples.values()), language)
    detail["sample_blocks"] = len(samples)
    conn.execute("""INSERT INTO book_difficulty VALUES (%s,%s,%s,%s)
                    ON CONFLICT (book_id,version_id) DO UPDATE SET
                      difficulty_level=excluded.difficulty_level, difficulty_detail=excluded.difficulty_detail""",
                 (book_id, version, level, Jsonb(detail)))


def initialize(conn):
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(889621, 0)")
        conn.execute((ROOT / "database" / "schema.sql").read_text(encoding="utf-8"))
        missing = conn.execute("""SELECT b.id, b.current_version, b.language FROM books b LEFT JOIN book_difficulty d
                                  ON d.book_id=b.id AND d.version_id=b.current_version
                                  WHERE d.difficulty_detail->>'method' IS DISTINCT FROM
                                  CASE WHEN b.language='en' THEN %s ELSE 'script_length_v1' END""",
                               (ENGLISH_METHOD,)).fetchall()
        for row in missing:
            rate_book(conn, row["id"], row["current_version"], row["language"])


def import_book(conn, book, original, checksum):
    version_id = hashlib.sha256(f"{PARSER_VERSION}:{checksum}".encode()).hexdigest()
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(889621, %s)", (book.id,))
        existing = conn.execute(
            "SELECT 1 FROM book_versions WHERE book_id=%s AND version_id=%s", (book.id, version_id)
        ).fetchone()
        conn.execute("""
            INSERT INTO books (id, title, normalized_title, authors, normalized_authors,
                downloads, source_url, download_url, license_note, raw_path, current_version, language)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (id) DO UPDATE SET title=excluded.title, normalized_title=excluded.normalized_title,
                authors=excluded.authors, normalized_authors=excluded.normalized_authors,
                downloads=excluded.downloads, current_version=excluded.current_version,
                raw_path=excluded.raw_path, language=excluded.language,
                imported_at=CASE WHEN books.current_version<>excluded.current_version
                    THEN now() ELSE books.imported_at END
            """, (book.id, book.title, normalize(book.title), list(book.authors),
                  normalize(" ".join(book.authors)), book.downloads, book.source_url, book.download_url,
                  LICENSE, original.absolute().relative_to(ROOT).as_posix(), version_id, book.language))
        if existing:
            return False
        conn.execute("INSERT INTO book_versions (book_id, version_id, raw_sha256) VALUES (%s,%s,%s)",
                     (book.id, version_id, checksum))
        section_count = 0
        for section_no, (title, bodies) in enumerate(sections(original)):
            # The section row is invisible until its count and the entire version commit.
            conn.execute("INSERT INTO sections VALUES (%s,%s,%s,%s,1)",
                         (book.id, version_id, section_no, title))
            count = 0
            with conn.cursor().copy("COPY blocks (book_id,version_id,section_no,block_no,body) FROM STDIN") as copy:
                for block_no, body in enumerate(bodies):
                    copy.write_row((book.id, version_id, section_no, block_no, body))
                    count += 1
            conn.execute("UPDATE sections SET block_count=%s WHERE book_id=%s AND version_id=%s AND section_no=%s",
                         (count, book.id, version_id, section_no))
            section_count += 1
        if not section_count:
            raise SourceError(f"Book {book.id} has no readable body")
        rate_book(conn, book.id, version_id, book.language)
    return True


BOOK_FIELDS = "id,title,authors,language,source_url,download_url,license_note,current_version"


def get_book(conn, book_id):
    return conn.execute(f"SELECT {BOOK_FIELDS} FROM books WHERE id=%s", (book_id,)).fetchone()


def find_local(conn, query, limit=12):
    return ranked_books(conn, query, limit)


def ranked_books(conn, query, limit, minimum=0, maximum=5, language=""):
    matcher = TitleQuery(query)
    numeric_id = int(query) if query.isascii() and query.isdecimal() and len(query) <= 10 else None
    metadata = conn.execute(f"""
        SELECT {BOOK_FIELDS}, d.difficulty_level, d.difficulty_detail, downloads
        FROM books LEFT JOIN book_difficulty d ON d.book_id=books.id AND d.version_id=books.current_version
        WHERE (%s = '' OR language = %s) AND coalesce(d.difficulty_level,0) BETWEEN %s AND %s
        """, (language, language, minimum, maximum))
    def matches():
        for row in metadata:
            rank = 0 if numeric_id == row["id"] else matcher.rank(row["title"], " ".join(row["authors"]))
            if rank is not None:
                yield dict(row, rank=rank)
    return nsmallest(limit, matches(), key=lambda r: (r["rank"], -r["downloads"], r["id"]))


def bookshelf(conn, query, offset, limit, minimum=0, maximum=5, language=""):
    if query:
        rows = ranked_books(conn, query, offset+limit+1, minimum, maximum, language)[offset:]
    else:
        rows = conn.execute(f"""
        SELECT {BOOK_FIELDS}, d.difficulty_level, d.difficulty_detail FROM books
        LEFT JOIN book_difficulty d ON d.book_id=books.id AND d.version_id=books.current_version
        WHERE (%s = '' OR books.language = %s) AND coalesce(d.difficulty_level,0) BETWEEN %s AND %s
        ORDER BY downloads DESC, id
        LIMIT %s OFFSET %s
        """, (language, language, minimum, maximum, limit + 1, offset)).fetchall()
    return {"books": rows[:limit], "next_offset": offset + limit if len(rows) > limit else None}


def contents(conn, book_id, version=None):
    book = get_book(conn, book_id)
    if not book:
        return None
    version = version or book["current_version"]
    if not conn.execute("SELECT 1 FROM book_versions WHERE book_id=%s AND version_id=%s",
                        (book_id, version)).fetchone():
        return None
    rows = conn.execute("""
        SELECT section_no,title,block_count FROM sections WHERE book_id=%s AND version_id=%s ORDER BY section_no
        """, (book_id, version)).fetchall()
    return {"book": book, "version_id": version, "sections": rows}


def read_page(conn, book_id, section, offset, limit, version=None):
    book = get_book(conn, book_id)
    if not book:
        return None
    version = version or book["current_version"]
    info = conn.execute("""
        SELECT block_count FROM sections WHERE book_id=%s AND version_id=%s AND section_no=%s
        """, (book_id, version, section)).fetchone()
    if not info:
        return None
    rows = conn.execute("""
        SELECT block_no,body FROM blocks WHERE book_id=%s AND version_id=%s AND section_no=%s
        AND block_no >= %s ORDER BY block_no LIMIT %s
        """, (book_id, version, section, offset, limit)).fetchall()
    end = offset + len(rows)
    return {"book_id": book_id, "version_id": version, "section_no": section, "blocks": rows,
            "next_offset": end if end < info["block_count"] else None}


@lru_cache(maxsize=64)
def book_keywords(book_id, version):
    with closing(connect()) as conn, conn.transaction(), conn.cursor(name="keyword_blocks") as cur:
        cur.execute("""SELECT section_no,block_no,body FROM blocks WHERE book_id=%s AND version_id=%s
                       ORDER BY section_no,block_no""", (book_id, version))
        return profile((r["section_no"],r["block_no"],None,r["body"]) for r in cur)


def word_contexts(conn, book_id, version, term, offset, limit, match="literal"):
    book = get_book(conn, book_id)
    if not book:
        return None
    version = version or book["current_version"]
    if not conn.execute("SELECT 1 FROM book_versions WHERE book_id=%s AND version_id=%s",
                        (book_id, version)).fetchone():
        return None
    matches, total = [], 0
    # A named cursor bounds memory even for the most frequent word in a long book.
    with conn.transaction(), conn.cursor(name="concordance_blocks") as cursor:
        cursor.execute("""SELECT section_no, block_no, body FROM blocks
                          WHERE book_id=%s AND version_id=%s
                          ORDER BY section_no, block_no""", (book_id, version))
        for row in cursor:
            for start,end in occurrences(row["body"],term,book.get("language") or "en",match):
                if offset <= total < offset + limit:
                    matches.append({"section": row["section_no"], "block_no": row["block_no"],
                                    "start": start, "end": end, "surface":row["body"][start:end], "text": row["body"]})
                total += 1
    return {"book_id": book_id, "version_id": version, "frequency": total, "matches": matches,
            "next_offset": offset + limit if offset + limit < total else None}


def stats(conn):
    query = """SELECT (SELECT count(*) FROM books) AS books,
                      (SELECT count(*) FROM book_versions) AS versions,
                      (SELECT count(*) FROM sections) AS sections,
                      (SELECT count(*) FROM blocks) AS blocks"""
    return conn.execute(query).fetchone()
