"""Move public reading data between Docker installs; runs with standard Python 3.11+."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".reader-local"
FILES = ("reader.dump", "source-files.zip", "public.jsonl")


def compose(*args, stdin=None, stdout=None, capture=False):
    command = ["docker", "compose"]
    for env in ("db.env", "app.env", "network.env"):
        command.extend(["--env-file", str(STATE / env)])
    command.extend(["-f", str(ROOT / "compose.yaml")])
    if (STATE / "avatars.env").is_file():
        command.extend(["--env-file", str(STATE / "avatars.env"), "-f", str(ROOT / "deploy/avatars.yaml")])
    command.extend(args)
    return subprocess.run(command, cwd=ROOT, stdin=stdin, stdout=subprocess.PIPE if capture else stdout, check=True).stdout


def checked_file(path, expected):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == expected


def public_catalog(action, path):
    remote = "/tmp/catalog-" + uuid.uuid4().hex + ".jsonl"
    try:
        if action == "import":
            compose("cp", str(path), "web:" + remote)
        compose("exec", "-T", "web", "python", "-m", "scripts.public_catalog", action, remote)
        if action == "export":
            compose("cp", "web:" + remote, str(path))
    finally:
        compose("exec", "-T", "web", "python", "-c",
                "import pathlib,sys; pathlib.Path(sys.argv[1]).unlink(missing_ok=True)", remote)


def export_data(destination):
    if destination.exists():
        raise ValueError("Choose a new backup directory.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        staging = Path(work) / "package"
        staging.mkdir()
        with (staging / FILES[0]).open("wb") as stream:
            compose("exec","-T","db","pg_dump","-U","reader","-d","reader","-Fc","--exclude-table=reader_import_receipts",stdout=stream)
        with (staging / FILES[1]).open("wb") as stream:
            compose("exec","-T","library","python","/opt/reader/deploy/volume_files.py","pack",stdout=stream)
        public_catalog("export", staging / FILES[2])
        checks = {}
        for name in FILES:
            with (staging / name).open("rb") as stream:
                checks[name] = hashlib.file_digest(stream,"sha256").hexdigest()
        (staging / "manifest.json").write_text(json.dumps({"format":1,"sha256":checks},indent=2),encoding="utf-8")
        os.rename(staging,destination)
    print("Public library backup:",destination)


def export_private(destination):
    # Keep accounts and credentials out of every shared corpus export.
    if destination.exists():
        raise ValueError("Choose a new private backup filename.")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        tmp = Path(work) / "private.sqlite"
        with tmp.open("wb") as stream:
            compose("exec","-T","web","python","/opt/reader/deploy/volume_files.py","private",stdout=stream)
        os.rename(tmp,destination)
    print("Private account backup (contains password hashes):",destination)


def restore_data(source):
    dump, originals, catalog = [source / name for name in FILES]
    manifest = source / "manifest.json"
    legacy = source / "measurements.json"
    if manifest.exists():
        details = json.loads(manifest.read_text(encoding="utf-8"))
        if details.get("format") != 1 or set(details["sha256"]) != set(FILES):
            raise ValueError("Unknown or incomplete backup manifest.")
        for name in FILES:
            if not checked_file(source / name, details["sha256"][name]):
                raise ValueError("Checksum mismatch: " + name)
    elif legacy.exists():
        details = json.loads(legacy.read_text(encoding="utf-8-sig"))
        if dump.stat().st_size != details["dump_bytes"] or originals.stat().st_size != details["zip_bytes"]:
            raise ValueError("Incomplete legacy library backup.")
    else:
        raise ValueError("Expected a verified backup directory or a legacy reader export.")
    with dump.open("rb") as stream:
        signature = hashlib.file_digest(stream, "sha256").hexdigest()
    psql = ["exec", "-T", "db", "psql", "-X", "-v", "ON_ERROR_STOP=1", "-U", "reader", "-d", "reader"]
    compose(*psql, "-c", "CREATE TABLE IF NOT EXISTS reader_import_receipts (digest text PRIMARY KEY)")
    seen = compose(*psql, "-Atc", f"SELECT count(*) FROM reader_import_receipts WHERE digest='{signature}'", capture=True)
    if seen.strip() != b"1":
        if compose(*psql, "-Atc", "SELECT count(*) FROM books", capture=True).strip() != b"0":
            raise ValueError("The destination library already has books. Restore to a fresh Compose project.")
        with originals.open("rb") as stream:
            compose("exec", "-T", "library", "python", "/opt/reader/deploy/volume_files.py", "unpack", stdin=stream)
        # Validate extraction first. A failed pg_restore must never send partial SQL to psql.
        with tempfile.TemporaryFile() as sql, dump.open("rb") as stream:
            sql.write(b"LOCK TABLE books IN ACCESS EXCLUSIVE MODE;\n")
            sql.write(b"DO $$ BEGIN IF EXISTS(SELECT FROM books) THEN RAISE EXCEPTION 'Library is no longer empty'; END IF; END $$;\n")
            sql.flush()
            compose("exec","-T","db","pg_restore","--data-only","--disable-triggers","--no-owner",
                    "--no-privileges","--file=-",stdin=stream,stdout=sql)
            sql.write(f"\nINSERT INTO public.reader_import_receipts VALUES ('{signature}');\n".encode())
            sql.flush()
            sql.seek(0)
            compose(*psql, "--quiet", "--single-transaction", "-f", "-", stdin=sql, stdout=subprocess.DEVNULL)
    compose("exec", "-T", "library", "python", "-m", "reader", "init")
    if catalog.exists():
        public_catalog("import",catalog)
    compose("exec","-T","library","python","-m","reader","stats")


def restore_private(path):
    with path.open("rb") as stream:
        compose("run","--rm","--no-deps","-T","web","python","/opt/reader/deploy/volume_files.py","restore-private",stdin=stream)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["export","restore","private-backup","private-restore"])
    parser.add_argument("path",type=Path)
    args = parser.parse_args()
    {"export":export_data, "restore":restore_data, "private-backup":export_private, "private-restore":restore_private}[args.action](args.path.resolve())
