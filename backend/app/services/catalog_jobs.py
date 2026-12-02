"""Persist collection schedules, retry windows and renewable leases in the shared SQLite database."""
from datetime import datetime, timezone
import time
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from app.core.database import SessionLocal
from app.models.catalog import CatalogJob, PublicArticle
from app.services import debian_news, editions, plos
from app.services.publication import publish

FEEDS = [(debian_news.SOURCE, lang) for lang in debian_news.LANGUAGES] + [(p, "en") for p in editions.JOURNALS]
LEASE_SECONDS = 300


def initialize(db):
    db.execute(insert(CatalogJob).values([{"provider": p, "language": lang} for p, lang in FEEDS])
               .on_conflict_do_nothing(index_elements=["provider", "language"]))


def status(db):
    def timestamp(value):
        return datetime.fromtimestamp(value, timezone.utc).isoformat() if value else None
    rows = db.scalars(select(CatalogJob).order_by(CatalogJob.provider, CatalogJob.language))
    return [{"provider": row.provider, "language": row.language, "status": row.status,
             "attempts": row.attempts, "next_run": timestamp(row.next_run), "last_success": timestamp(row.last_success),
             "error": row.error, "result": row.result} for row in rows]


def retry(db, provider, language):
    if (provider, language) not in FEEDS:
        raise ValueError("未配置此刊源与语种")
    row = db.execute(update(CatalogJob).where(CatalogJob.provider == provider, CatalogJob.language == language,
                     (CatalogJob.lease_token.is_(None)) | (CatalogJob.next_run <= int(time.time())))
                     .values(status="pending", next_run=0, lease_token=None))
    if row.rowcount != 1:
        raise ValueError("采集任务仍在执行")


def process(provider, language, limit, interval, *, session_factory=SessionLocal):
    key = (CatalogJob.provider == provider, CatalogJob.language == language)
    token = str(uuid4())
    now = int(time.time())
    with session_factory.begin() as db:
        taken = db.execute(update(CatalogJob).where(*key, CatalogJob.next_run <= now)
                           .values(status="running", next_run=now + LEASE_SECONDS, lease_token=token,
                                   attempts=CatalogJob.attempts + 1))
        if not taken.rowcount:
            return "scheduled"
        job = db.get(CatalogJob, (provider, language))
        attempts = job.attempts
        cursor = (job.result or {}).get("refresh_cursor") or ""
        prior = select(PublicArticle.external_id).where(PublicArticle.provider == provider, PublicArticle.language == language)
        refresh = db.scalar(prior.where(PublicArticle.external_id > cursor).order_by(PublicArticle.external_id).limit(1))
        if not refresh:
            refresh = db.scalar(prior.order_by(PublicArticle.external_id).limit(1))

    owned = update(CatalogJob).where(*key, CatalogJob.lease_token == token)
    counts = {"created": 0, "updated": 0, "duplicate": 0}
    skipped = {}
    try:
        results = editions.search(provider, language, "", limit)
        ids = list(dict.fromkeys(([refresh] if refresh else []) + [item["id"] for item in results]))
        for id in ids:
            # Discovery already fetched the Debian page; explicitly re-check one existing item per run.
            try:
                paper = editions.download(provider, language, id, refresh=(id == refresh))
            except plos.IneligibleArticle as exc:
                skipped[id] = str(exc)
                continue
            with session_factory.begin() as db:
                lease = db.execute(owned.values(next_run=int(time.time()) + LEASE_SECONDS))
                if not lease.rowcount:
                    return "superseded"
                _, action = publish(db, provider, id, paper)
                counts[action] += 1
    except Exception as exc:
        # Preserve committed editions and the prior refresh cursor. The next attempt deduplicates them.
        delay = min(21600, 60 * (2 ** min(8, attempts - 1)))
        with session_factory.begin() as db:
            db.execute(owned.values(status="retry", next_run=int(time.time()) + delay, lease_token=None,
                                    error=f"{type(exc).__name__}: {exc}"[:500]))
        return "retry"
    with session_factory.begin() as db:
        finished = int(time.time())
        completed = db.execute(owned.values(status="ready", last_success=finished, attempts=0,
            next_run=finished + interval, lease_token=None, error=None,
            result={**counts, "skipped": skipped, "refresh_cursor": refresh}))
        return "ready" if completed.rowcount else "superseded"
