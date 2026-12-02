"""Manage the public reading collection from the backend working directory."""
import argparse
import json
import time
from pathlib import Path

from app.core.database import init_db, SessionLocal
from app.services import catalog_jobs
from app.services.catalog_archive import export_file, load_file

SEED = Path(__file__).resolve().parents[1] / "app" / "data" / "catalog-seed.jsonl"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed", help="Load the bundled news editions offline")
    for name in ("import", "export"):
        commands.add_parser(name).add_argument("file", type=Path)
    for name in ("worker", "run-once", "retry", "status"):
        command = commands.add_parser(name)
        if name in {"worker", "run-once", "retry"}:
            command.add_argument("--provider", required=name == "retry")
            command.add_argument("--language", required=name == "retry")
        if name in {"worker", "run-once"}:
            command.add_argument("--interval-hours", type=int, default=24)
            command.add_argument("--limit", type=int, default=3)
        if name == "worker":
            command.add_argument("--poll-seconds", type=int, default=60)
    args = parser.parse_args()
    init_db()
    if args.command in {"worker", "run-once", "retry", "status"}:
        with SessionLocal.begin() as db:
            catalog_jobs.initialize(db)
            if args.command == "status":
                print(json.dumps(catalog_jobs.status(db), ensure_ascii=False, indent=2))
                return
            if args.command == "retry":
                catalog_jobs.retry(db, args.provider, args.language)
                return
        if args.interval_hours < 1 or not 1 <= args.limit <= 12 or getattr(args, "poll_seconds", 60) < 1:
            parser.error("间隔必须为正数，每个任务每次发现 1–12 篇")
        feeds = [(p, l) for p, l in catalog_jobs.FEEDS if (not args.provider or args.provider == p)
                 and (not args.language or args.language == l)]
        if not feeds:
            parser.error("没有匹配的刊源和语种")
        while True:
            failed = False
            for provider, language in feeds:
                outcome = catalog_jobs.process(provider, language, args.limit, args.interval_hours * 3600)
                if outcome != "scheduled":
                    print(provider, language, outcome, flush=True)
                failed |= outcome == "retry"
            if args.command == "run-once":
                if failed:
                    raise SystemExit(1)
                return
            time.sleep(args.poll_seconds)
    with SessionLocal.begin() as db:
        if args.command == "export":
            result = {"exported_versions": export_file(db, args.file)}
        else:
            result = load_file(db, SEED if args.command == "seed" else args.file, seed=args.command == "seed")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
