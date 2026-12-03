
"""Command-line entry point for the foreign reading backend."""
from contextlib import closing
import argparse
import json
import sys

import psycopg

from . import db, service
from .gutenberg import Gutenberg, SourceError
from .seed import download_seed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "stats", "shell"):
        commands.add_parser(name)
    seed = commands.add_parser("seed", help="download and import the initial public collection")
    seed.add_argument("--limit", type=int, default=500)
    commands.add_parser("find", help="lookup by title or ID and acquire a close match").add_argument("query")
    commands.add_parser("local", help="lookup in PostgreSQL").add_argument("query")
    discovery = commands.add_parser("discover", help="find external editions without downloading")
    discovery.add_argument("query")
    discovery.add_argument("--language", default="")
    commands.add_parser("get", help="acquire a book by Gutenberg ID").add_argument("id", type=service.positive_id)
    for name in ("contents", "read"):
        entry = commands.add_parser(name)
        entry.add_argument("id", type=service.positive_id)
        entry.add_argument("--version")
        if name == "read":
            entry.add_argument("--section", type=int, default=0)
            entry.add_argument("--offset", type=int, default=0)
            entry.add_argument("--limit", type=int, default=30)
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    try:
        source = Gutenberg(db.CATALOG)
        if args.command == "discover":
            show(service.discover(source, args.query, args.language))
            return 0
        with closing(db.connect()) as conn:
            if args.command in {"init", "seed", "serve"}:
                db.initialize(conn)
            match args.command:
                case "init":
                    show({"status": "ready"})
                case "stats":
                    show(db.stats(conn))
                case "seed":
                    return seed_books(conn, source, args.limit)
                case "find":
                    return display(service.find_book(conn, source, args.query))
                case "local":
                    show([service.public_local(row) for row in db.find_local(conn, args.query)])
                case "get":
                    return display(service.get_by_id(conn, source, args.id))
                case "contents":
                    return display(db.contents(conn, args.id, args.version))
                case "read":
                    service.pagination(args.section, args.offset, args.limit)
                    return display(db.read_page(conn, args.id, args.section, args.offset, args.limit, args.version))
                case "shell":
                    interactive(conn, source)
                case "serve":
                    from .http_api import serve
                    conn.close()
                    serve(args.port, args.host)
    except (ValueError, SourceError, OSError, psycopg.Error) as error:
        print(f"Reader: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def display(value):
    show(value if value is not None else {"status": "not_found"})
    return 0 if value and value.get("status") != "not_found" else 2


def seed_books(conn, source, limit):
    if not 1 <= limit <= 5000:
        raise ValueError("Seed limit must be 1–5000")
    # Only one process owns the seed manifest at a time.
    if not conn.execute("SELECT pg_try_advisory_lock(889621, -1) AS acquired").fetchone()["acquired"]:
        raise ValueError("Another seed command is already running")
    try:
        new = 0

        def publish(book, original, checksum):
            nonlocal new
            new += db.import_book(conn, book, original, checksum)

        selected, failed = download_seed(source, db.RAW, db.SEED, limit, on_book=publish)
        show({"seed_books": len(selected), "new_versions": new,
              "skipped_downloads": len(failed), "library": db.stats(conn)})
        return 0 if len(selected) == limit else 2
    finally:
        conn.execute("SELECT pg_advisory_unlock(889621, -1)")


def interactive(conn, source):
    print("Enter a title, author or Gutenberg ID. Type :quit to exit.")
    while True:
        try:
            query = input("book> ").strip()
            if query == ":quit":
                return
            if query:
                display(service.find_book(conn, source, query))
        except EOFError:
            return
        except (SourceError, ValueError) as error:
            print(error, file=sys.stderr)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
