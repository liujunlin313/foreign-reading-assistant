"""A portable stream of licensed public versions. No user, shelf or activity tables are exported."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from sqlalchemy import select
from app.models.catalog import PublicArticle, PublicRevision
from app.models.entities import ArticleVersion
from app.services.article_import import clean_text
from app.services.publication import article_key, credits, publish, verify_license

FORMAT = "linguaflow-public-version-1"


def export_file(db, destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    rows = db.execute(select(PublicArticle, ArticleVersion, PublicRevision)
                      .join(ArticleVersion, PublicArticle.article_id == ArticleVersion.article_id)
                      .join(PublicRevision, PublicRevision.version_id == ArticleVersion.id)
                      .order_by(PublicArticle.article_id, ArticleVersion.version_number)
                      .execution_options(yield_per=8))
    staged = None
    count = 0
    try:
        with NamedTemporaryFile(mode="w", dir=destination.parent, encoding="utf-8", newline="\n",
                                delete=False) as out:
            staged = Path(out.name)
            for entry, version, revision in rows:
                record = dict(format=FORMAT, provider=entry.provider, external_id=entry.external_id,
                              article_id=entry.article_id, version_id=version.id, version_number=version.version_number,
                              retrieved_at=revision.retrieved_at, sha256=version.content_hash, parser_version=version.parser_version,
                              version_created_at=version.created_at.replace(tzinfo=timezone.utc).isoformat(),
                              **revision.attribution, content=version.plain_text)
                out.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                count += 1
        staged.replace(destination)
    finally:
        if staged:
            staged.unlink(missing_ok=True)
    return count


def load_file(db, path, *, seed=False):
    total = {"created": 0, "updated": 0, "duplicate": 0}
    with Path(path).open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
                source, id = row["provider"], row["external_id"]
                meta = credits(row)
                verify_license(source, id, meta)
                checksum = sha256(clean_text(row["content"]).encode()).hexdigest()
                if checksum != row["sha256"]:
                    raise ValueError("正文校验失败")
                key = article_key(source, meta["language"], id)
                if seed:
                    if db.get(PublicArticle, key):
                        total["duplicate"] += 1
                        continue
                else:
                    if row["format"] != FORMAT or row["article_id"] != key:
                        raise ValueError("资料包格式或文章编号不匹配")
                    existing = db.get(ArticleVersion, row["version_id"])
                    if existing:
                        record = db.get(PublicRevision, existing.id)
                        if (existing.article_id != key or existing.version_number != row["version_number"]
                                or existing.content_hash != checksum or not record or record.attribution != meta):
                            raise ValueError("已有版本与资料包冲突")
                        total["duplicate"] += 1
                        continue
                article, status = publish(db, source, id, row, retrieved_at=row["retrieved_at"],
                                          expected_version=None if seed else row["version_id"])
                if not seed:
                    version = db.get(ArticleVersion, article.current_version_id)
                    if version.version_number != row["version_number"]:
                        raise ValueError("资料包缺少先前版本")
                    if row.get("parser_version", version.parser_version) != version.parser_version:
                        raise ValueError("不支持的段落解析版本")
                    if row.get("version_created_at"):
                        version.created_at = datetime.fromisoformat(row["version_created_at"])
                total[status] += 1
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"第 {line_no} 行无效：{exc}") from exc
    return total
