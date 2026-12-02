"""Refresh the redistributable offline collection from the publisher's translation archives."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from time import sleep, time

from app.services import debian_news, editions
from app.services.article_import import clean_text


def snapshot(paper, provider, id, cache_file):
    paper = dict(paper)
    paper["published_at"] = paper["published_at"].isoformat()
    paper.update(provider=provider, external_id=id, retrieved_at=datetime.now(timezone.utc).isoformat())
    paper["content"] = clean_text(paper["content"])
    paper["sha256"] = hashlib.sha256(paper["content"].encode()).hexdigest()
    cache_file.write_text(json.dumps(paper, ensure_ascii=False), encoding="utf-8")
    return paper


def science(cache):
    for provider, id in (("plos-biology", "PMC13719045"), ("plos-climate", "PMC11457170")):
        path = cache / (id + ".json")
        if path.exists():
            yield json.loads(path.read_text(encoding="utf-8"))
        else:
            yield snapshot(editions.download(provider, "en", id), provider, id, path)


def collect(language, cache, count):
    ids = debian_news._ids(language, int(time() // 900), count * 4)
    found = []
    for id in ids:
        saved = cache / f"{language}-{id}.json"
        if saved.exists():
            paper = json.loads(saved.read_text(encoding="utf-8"))
        else:
            try:
                paper = debian_news.download(language, id)
            except ValueError as exc:
                print(f"{language}/{id}: {exc}", flush=True)
                continue
            paper = snapshot(paper, debian_news.SOURCE, id, saved)
            sleep(0.3)
        found.append(paper)
        if len(found) == count:
            break
    if len(found) < count:
        raise ValueError(f"{language}: only {len(found)}/{count} official editions")
    print(f"{language}: collected {len(found)}", flush=True)
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(collect, lang, args.cache, 5) for lang in debian_news.LANGUAGES]
        groups = []
        errors = []
        for future in futures:
            try:
                groups.append(future.result())
            except Exception as exc:
                errors.append(str(exc))
        if errors:
            raise SystemExit("; ".join(errors))
    groups.append(list(science(args.cache)))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    staged = args.output.with_suffix(".tmp")
    with staged.open("w", encoding="utf-8", newline="\n") as fp:
        for group in groups:
            for item in group:
                fp.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
    staged.replace(args.output)


if __name__ == "__main__":
    main()
