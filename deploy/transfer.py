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
    command.extend(["-f", str(ROOT / "compose.yaml"), *args])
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
            compose("exec","-T","db","pg_dump","-U","reader","-d","reader","-Fc",stdout=stream)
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["export","private-backup"])
    parser.add_argument("path",type=Path)
    args = parser.parse_args()
    {"export":export_data, "private-backup":export_private}[args.action](args.path.resolve())
