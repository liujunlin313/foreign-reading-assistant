"""Last contact from a reader page, shared with the local Docker supervisor."""
import sys
import time
from pathlib import Path
from tempfile import gettempdir


MARKER = Path(gettempdir()) / "lingua-reader-page.presence"


def touch():
    MARKER.touch()


def idle_seconds():
    try:
        last_seen = MARKER.stat().st_mtime
    except FileNotFoundError:
        touch()
        return 0
    return max(0, int(time.time() - last_seen))


if __name__ == "__main__":
    if sys.argv[1:] == ["--reset"]:
        touch()
    else:
        print(idle_seconds())
