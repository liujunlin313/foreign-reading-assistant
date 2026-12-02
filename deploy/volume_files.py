"""Stream the public originals ZIP or produce a consistent, separate account snapshot."""
import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import sys
import tempfile
import zipfile

LIBRARY = Path("/opt/reader/library/data")
LEARNING = Path("/opt/reader/backend/data/linguaflow.db")


def originals():
    with zipfile.ZipFile(sys.stdout.buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in [LIBRARY / "gutenbergr.csv", LIBRARY / "seed.jsonl", *sorted((LIBRARY / "raw").rglob("*"))]:
            if path.is_file() and not path.is_symlink():
                archive.write(path, "data/" + path.relative_to(LIBRARY).as_posix())


def unpack():
    with tempfile.TemporaryFile() as incoming:
        shutil.copyfileobj(sys.stdin.buffer, incoming)
        with zipfile.ZipFile(incoming) as archive:
            for member in archive.infolist():
                path = PurePosixPath(member.filename.replace(chr(92), "/"))
                if member.is_dir():
                    continue
                if (len(path.parts) < 2 or path.parts[0] != "data" or ".." in path.parts or
                    not (path.parts[1] == "raw" or path.as_posix() in ("data/seed.jsonl", "data/gutenbergr.csv"))):
                    raise ValueError(f"Unexpected member: {path}")
                dst = LIBRARY.joinpath(*path.parts[1:])
                dst.resolve().relative_to(LIBRARY.resolve())
                dst.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as src, tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as tmp:
                    temporary = Path(tmp.name)
                    try:
                        shutil.copyfileobj(src, tmp)
                        tmp.close()
                        if dst.exists():
                            with dst.open("rb") as old, temporary.open("rb") as new:
                                if hashlib.file_digest(old,"sha256").digest() != hashlib.file_digest(new,"sha256").digest():
                                    raise ValueError(f"Different file already exists: {path}")
                        else:
                            os.replace(temporary, dst)
                    finally:
                        tmp.close()
                        temporary.unlink(missing_ok=True)


def private_snapshot():
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "accounts.sqlite"
        with sqlite3.connect(LEARNING.as_uri() + "?mode=ro", uri=True) as src, sqlite3.connect(path) as dst:
            src.backup(dst)
            for table in ("login_sessions", "account_challenges", "account_request_budgets"):
                if dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    dst.execute(f"DELETE FROM {table}")
            dst.commit()
            dst.execute("VACUUM")
        with path.open("rb") as stream:
            shutil.copyfileobj(stream, sys.stdout.buffer)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["pack","unpack","private"])
    action = parser.parse_args().action
    {"pack": originals, "unpack": unpack, "private": private_snapshot}[action]()
