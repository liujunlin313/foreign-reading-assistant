"""Publish one licensed edition atomically while retaining its previously cited text and credits."""
from datetime import datetime, timezone
import hashlib
import json
import re
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from app.models.catalog import PublicArticle, PublicRevision
from app.models.entities import Article, ArticleVersion, User
from app.services import debian_news, editions, plos
from app.services.article_import import clean_text, import_article
from app.services.catalog_topics import topic_for

PUBLISHER = str(uuid5(NAMESPACE_URL, "urn:linguaflow:public-catalog"))
FIELDS = ("title", "source_name", "source_url", "source_type", "author", "language", "category",
          "published_at", "license_name", "copyright_status")


def article_key(provider, language, external_id):
    return str(uuid5(NAMESPACE_URL, f"urn:linguaflow:publication:{provider}:{language}:{external_id}"))


def credits(paper):
    data = {key: paper.get(key) for key in FIELDS}
    date = data["published_at"]
    if isinstance(date, str):
        date = datetime.fromisoformat(date)
    if date is not None:
        data["published_at"] = (date if date.tzinfo else date.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()
    return data


def verify_license(provider, external_id, data):
    lang = data["language"]
    if not data["title"] or not data["author"] or not data["license_name"]:
        raise ValueError("缺少标题、署名或许可")
    if provider == debian_news.SOURCE:
        debian_news._day(external_id)
        valid = (lang in debian_news.LANGUAGES and data["source_name"] == debian_news.NAME
                 and data["source_url"] in {base + f"{external_id[:4]}/{external_id}.{lang}.html"
                                            for base in (debian_news.WEB, debian_news.ARCHIVE_WEB)}
                 and data["license_name"] == debian_news.PERMISSION)
    elif provider in editions.JOURNALS:
        valid = (lang == "en" and plos.PMC_ID.fullmatch(external_id) and data["source_url"] == plos.source_url(external_id)
                 and data["source_name"] == editions.JOURNALS[provider][0]
                 and re.fullmatch(r"https?://creativecommons\.org/(?:licenses/by|publicdomain/zero)/\d\.\d/?", data["license_name"]))
    else:
        valid = False
    if not valid:
        raise ValueError("文章来源、译本或分发许可不匹配")


def publish(db, provider, external_id, paper, *, retrieved_at=None, expected_version=None):
    data = credits(paper)
    verify_license(provider, external_id, data)
    body = clean_text(paper["content"])
    digest = hashlib.sha256(body.encode()).hexdigest()
    if not body or (paper.get("sha256") and paper["sha256"] != digest):
        raise ValueError("正文为空或校验失败")
    article_id = article_key(provider, data["language"], external_id)
    # The write is first so concurrent SQLite workers serialize before reading the latest edition.
    db.execute(insert(User).values(id=PUBLISHER, username="@public-catalog").on_conflict_do_nothing(index_elements=["id"]))
    article = db.get(Article, article_id, populate_existing=True)
    previous = db.get(ArticleVersion, article.current_version_id) if article else None
    if previous and previous.content_hash == digest and db.get(PublicRevision, previous.id).attribution == data:
        if expected_version and expected_version != previous.id:
            raise ValueError("公共版本历史不一致")
        return article, "duplicate"
    number = previous.version_number + 1 if previous else 1
    fingerprint = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    version_id = str(uuid5(UUID(article_id), f"{number}:{digest}:{fingerprint}"))
    if expected_version and version_id != expected_version:
        raise ValueError("公共版本历史不一致")
    payload = dict(data, content=body, published_at=datetime.fromisoformat(data["published_at"]) if data["published_at"] else None)
    article, status = import_article(db, PUBLISHER, payload, commit=False, public_id=article_id, public_version=version_id)
    article.category = topic_for(provider, data["title"])
    if previous is None:
        group = f"debian-news:{external_id}" if provider == debian_news.SOURCE else None
        db.add(PublicArticle(article_id=article.id, provider=provider, language=data["language"],
                             external_id=external_id, translation_group=group))
    observed = datetime.fromisoformat(retrieved_at) if retrieved_at else datetime.now(timezone.utc)
    db.add(PublicRevision(version_id=version_id, attribution=data, retrieved_at=observed.isoformat()))
    db.flush()
    return article, status
