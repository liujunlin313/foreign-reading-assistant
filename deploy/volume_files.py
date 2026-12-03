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
            # The archive streams a single file. Fold snapshot edits into it even when the source uses WAL.
            dst.execute("PRAGMA journal_mode=DELETE")
            if dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='account_avatars'").fetchone():
                # Embed private thumbnails in this snapshot for restoration on a different host.
                sys.path.insert(0, str(LEARNING.parent.parent))
                from app.services.avatars import get_thumbnail
                for owner, choice in dst.execute(
                        "SELECT user_id, choice FROM account_avatars WHERE length(choice)=64 AND thumbnail IS NULL"
                ).fetchall():
                    dst.execute("UPDATE account_avatars SET thumbnail=? WHERE user_id=?",
                                (get_thumbnail(owner, choice, None), owner))
            for table in ("login_sessions", "account_challenges", "account_request_budgets"):
                if dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    dst.execute(f"DELETE FROM {table}")
            dst.commit()
            dst.execute("VACUUM")
        with path.open("rb") as stream:
            shutil.copyfileobj(stream, sys.stdout.buffer)


def restore_private():
    if LEARNING.exists():
        raise ValueError("Private recovery requires a fresh learning volume with no SQLite file.")
    with tempfile.TemporaryDirectory(dir=LEARNING.parent) as work:
        staged = Path(work) / "recovery.sqlite"
        with staged.open("wb") as out:
            shutil.copyfileobj(sys.stdin.buffer,out)
        with sqlite3.connect(staged) as conn:
            if conn.execute("PRAGMA quick_check").fetchone() != ("ok",) or conn.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Private snapshot failed integrity checks.")
            if not conn.execute("SELECT version_num FROM alembic_version").fetchone():
                raise ValueError("Expected a migrated learning database.")
            conn.execute("PRAGMA journal_mode=DELETE")
            for table in ("login_sessions", "account_challenges", "account_request_budgets"):
                if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    conn.execute(f"DELETE FROM {table}")
        os.link(staged, LEARNING)  # Fails atomically if another process initialized the volume.


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["pack","unpack","private","restore-private"])
    action = parser.parse_args().action
    {"pack": originals, "unpack": unpack, "private": private_snapshot, "restore-private":restore_private}[action]()
