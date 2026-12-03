
"""Local JSON API that calls the same reading service as the CLI."""
from contextlib import closing
from itertools import islice
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
from urllib.parse import parse_qs, urlsplit

import psycopg

from . import db, service
from .gutenberg import Gutenberg, SourceError


def serve(port, host="127.0.0.1"):
    source = Gutenberg(db.CATALOG)

    class Handler(BaseHTTPRequestHandler):
        timeout = 15
        def reply(self, code, value):
            body = json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                url = urlsplit(self.path)
                query = parse_qs(url.query, max_num_fields=8)

                def value(name, default=None):
                    return query.get(name, [default])[0]

                if url.path == "/books/discover":
                    term = value("q", "").strip()
                    language = value("language", "")
                    limit = int(value("limit", 6))
                    if not 1 <= len(term) <= 200 or not 1 <= limit <= 20 or not re.fullmatch(r"(?:[a-z]{2,3})?", language):
                        raise ValueError("Invalid discovery query")
                    records = source.catalog(query=term, language=language)
                    items = [{"id": book.id, "kind": "book", "title": book.title, "authors": book.authors,
                              "language": book.language, "url": book.source_url, "source_name": "Project Gutenberg"}
                             for book in islice(records, limit)]
                    self.reply(200, {"items": items})
                    return
                with closing(db.connect()) as conn:
                    if url.path == "/health":
                        self.reply(200, {"status": "ok", **db.stats(conn)})
                        return
                    if url.path == "/books":
                        term = value("q", "")
                        offset, limit = int(value("offset", 0)), int(value("limit", 30))
                        service.pagination(0, offset, limit)
                        if len(term) > 200:
                            raise ValueError("Query too long")
                        minimum, maximum = int(value("difficulty_min", 0)), int(value("difficulty_max", 5))
                        if not 0 <= minimum <= maximum <= 5:
                            raise ValueError("Invalid difficulty range")
                        self.reply(200, db.bookshelf(conn, term.strip(), offset, limit, minimum, maximum, value("language", "")))
                        return
                    match = re.fullmatch(r"/books/([0-9]+)/(contents|read|contexts|keywords)", url.path)
                    if match:
                        book = service.positive_id(match[1])
                        if match[2] == "contents":
                            result = db.contents(conn, book, value("version"))
                        elif match[2] == "keywords":
                            info = db.get_book(conn, book)
                            version = value("version") or (info and info["current_version"])
                            level = conn.execute("""SELECT difficulty_level FROM book_difficulty WHERE book_id=%s
                                                    AND version_id=%s""", (book, version)).fetchone()
                            exists = info and conn.execute("SELECT 1 FROM book_versions WHERE book_id=%s AND version_id=%s",
                                                           (book, version)).fetchone()
                            result = ({"version_id":version, "difficulty_level":level and level["difficulty_level"],
                                       "language":info["language"], "keywords":db.book_keywords(book, version)} if exists else None)
                        elif match[2] == "contexts":
                            term = value("term", "").strip()
                            offset, limit = int(value("offset", 0)), int(value("limit", 20))
                            if not term or len(term) > 100 or offset < 0 or not 1 <= limit <= 100:
                                raise ValueError("Invalid term or result window")
                            mode = value("match","literal")
                            if mode not in ("literal","lemma"):
                                raise ValueError("Unknown match mode")
                            result = db.word_contexts(conn, book, value("version"), term, offset, limit, mode)
                        else:
                            section, offset, limit = int(value("section", 0)), int(value("offset", 0)), int(value("limit", 30))
                            service.pagination(section, offset, limit)
                            result = db.read_page(conn, book, section, offset, limit, value("version"))
                        self.reply(200 if result else 404, result or {"error": "Book, version or section not found"})
                        return
                self.reply(404, {"error": "Not found"})
            except ValueError as error:
                self.reply(400, {"error": str(error)})
            except SourceError as error:
                self.reply(502, {"error": str(error)})
            except psycopg.Error:
                self.reply(503, {"error": "Database unavailable"})

        def do_POST(self):
            if urlsplit(self.path).path != "/books/acquire":
                self.reply(404, {"error": "Not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 1 <= length <= 4096:
                    raise ValueError("JSON request must be 1–4096 bytes")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict) or not isinstance(data.get("query"), str):
                    raise ValueError("Provide a string query")
                with closing(db.connect()) as conn:
                    result = service.find_book(conn, source, data["query"])
                self.reply(404 if result["status"] == "not_found" else 200, result)
            except ValueError as error:
                self.reply(400, {"error": str(error)})
            except SourceError as error:
                self.reply(502, {"error": str(error)})
            except OSError:
                self.reply(503, {"error": "Local file access failed"})
            except psycopg.Error:
                self.reply(503, {"error": "Database unavailable"})

    with ThreadingHTTPServer((host, port), Handler) as server:
        print(f"Reader API listening on http://{host}:{port}", flush=True)
        server.serve_forever()
