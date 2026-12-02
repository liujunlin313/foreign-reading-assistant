"""Manage the public reading collection from the backend working directory."""
import argparse
import json
from pathlib import Path

from app.core.database import init_db, SessionLocal
from app.services.catalog_archive import export_file, load_file

SEED = Path(__file__).resolve().parents[1] / "app" / "data" / "catalog-seed.jsonl"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed", help="Load the bundled news editions offline")
    for name in ("import", "export"):
        commands.add_parser(name).add_argument("file", type=Path)
    args = parser.parse_args()
    init_db()
    with SessionLocal.begin() as db:
        if args.command == "export":
            result = {"exported_versions": export_file(db, args.file)}
        else:
            result = load_file(db, SEED if args.command == "seed" else args.file, seed=args.command == "seed")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
