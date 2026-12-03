"""Build an English reference vocabulary from the local public Gutenberg collection."""
import argparse
from collections import Counter
import gzip
from pathlib import Path
import re


def build(raw, output):
    documents = Counter()
    for path in sorted(raw.glob("*.txt")):
        text = path.read_text(encoding="utf-8-sig")
        body = re.split(r"^\*\*\* START OF .*?\*\*\*[^\n]*", text, maxsplit=1, flags=re.M | re.I)
        if len(body) < 2:
            continue
        body = re.split(r"^\*\*\* END OF ", body[1], maxsplit=1, flags=re.M | re.I)[0]
        # Equal book weight. Only count a word once per document.
        documents.update(set(re.findall(r"[a-z]+", body.lower())))
    if len(documents) < 10000:
        raise ValueError("Reference collection too small")
    ranked = sorted(documents, key=lambda word: (-documents[word], word))[:10000]
    output.write_bytes(gzip.compress(("\n".join(ranked) + "\n").encode("ascii"), mtime=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.raw, args.output)
