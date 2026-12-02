"""Debian's official news announcements, discovered through their translation directories."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from http.client import HTTPException
import json
import re
from time import time, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from lxml import html

from app.services.plos import NoRedirect, SourceError

SOURCE = "debian-news"
NAME = "Debian News"
LANGUAGES = {
    "en": "english", "de": "german", "es": "spanish", "fr": "french", "it": "italian",
    "nl": "dutch", "pt": "portuguese", "el": "greek", "sv": "swedish", "cs": "czech",
    "ko": "korean",
}
YEAR = re.compile(r"20\d{2}")
NEWS_ID = re.compile(r"20\d{6}(?:\d{2})?")
TREE = "https://salsa.debian.org/api/v4/projects/webmaster-team%2Fwebwml/repository/tree?"
WEB = "https://www.debian.org/News/"
ARCHIVE_WEB = "https://chronicles.debian.org/www/News/"
ARCHIVE_REF = "ed6bc676a123d08bfd9beebc429de7caeede2038"  # Official webwml tree before older news moved out of HEAD.
PERMISSION = "MIT (Expat) · https://www.debian.org/license"
# Shared by simultaneous web requests; cap publisher-side load independently of the number of readers.
_workers = ThreadPoolExecutor(max_workers=3, thread_name_prefix="debian-news")


def _read_once(url, limit):
    req = Request(url, headers={"User-Agent": "LinguaFlow/1.0 multilingual reading client"})
    try:
        with build_opener(NoRedirect).open(req, timeout=12) as response:
            raw = response.read(limit + 1)
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise SourceError("Debian 新闻源暂时无法访问") from exc
    except (HTTPException, URLError, OSError) as exc:
        raise SourceError("Debian 新闻源暂时无法访问") from exc
    if len(raw) > limit:
        raise SourceError("Debian 新闻响应超过大小限制")
    return raw


def _read(url, limit):
    for attempt in range(2):
        try:
            return _read_once(url, limit)
        except SourceError as exc:
            cause = exc.__cause__
            if attempt or cause is None or isinstance(cause, HTTPError) and cause.code < 500:
                raise
            sleep(1)


@lru_cache(maxsize=192)
def _tree(path, bucket, ref=None):
    params = {"path": path, "per_page": 100}
    if ref:
        params["ref"] = ref
    data = _read(TREE + urlencode(params), 350_000)
    if data is None:
        return []
    rows = json.loads(data)
    if not isinstance(rows, list):
        raise SourceError("Debian 未返回翻译目录")
    return rows


def _ids(language, bucket, wanted):
    directory = LANGUAGES[language] + "/News"
    ids = []
    for ref in (None, ARCHIVE_REF):
        tree = lambda path: _tree(path, bucket, ref) if ref else _tree(path, bucket)
        ids.extend(item for item in _tree_ids(directory, tree, wanted) if item not in ids)
        if len(ids) >= wanted:
            break
    return ids[:wanted]


def _tree_ids(directory, tree, wanted):
    years = sorted((item["name"] for item in tree(directory) if item["type"] == "tree"
                    and YEAR.fullmatch(item["name"]) and item["name"] >= "2012"), reverse=True)
    ids = []
    for year in years:
        names = (item["name"].removesuffix(".wml") for item in tree(f"{directory}/{year}")
                 if item["type"] == "blob" and item["name"].endswith(".wml"))
        ids.extend(sorted((name for name in names if NEWS_ID.fullmatch(name) and name.startswith(year)
                           and name[:8] > "20120125"), reverse=True))
        if len(ids) >= wanted:
            break
    return ids[:wanted]


def _day(id):
    if not NEWS_ID.fullmatch(id) or id[:8] <= "20120125":
        raise ValueError("文章日期无效")
    return datetime.strptime(id[:8], "%Y%m%d").replace(tzinfo=timezone.utc)


def _text(el):
    return " ".join(el.text_content().split())


@lru_cache(maxsize=96)
def _paper(language, id, bucket):
    if language not in LANGUAGES:
        raise ValueError("未接入的 Debian 语种")
    published = _day(id)
    path = f"{id[:4]}/{id}.{language}.html"
    url = WEB + path
    try:
        data = _read(url, 800_000)
    except SourceError as exc:
        response = exc.__cause__
        if not isinstance(response, HTTPError) or response.code not in {301, 302, 307, 308}:
            raise
        location = response.headers.get("Location", "").rstrip("/")
        if location not in {ARCHIVE_WEB + id[:4], ARCHIVE_WEB + path}:
            raise
        # Debian's old URL redirects to an entire year. Request the exact edition on its official archive.
        url = ARCHIVE_WEB + path
        data = _read(url, 800_000)
    if data is None:
        return None
    dom = html.fromstring(data, parser=html.HTMLParser(encoding="utf-8"))
    if (dom.get("lang") or "").lower().split("-")[0] != language:
        raise SourceError("Debian 文章语种与所选译本不符")
    area = dom.xpath('//*[@id="content"]')
    if not area or not dom.xpath('//*[@id="fineprint"]//a[@rel="copyright"]'):
        raise SourceError("Debian 正文或版权声明缺失")
    titles = area[0].xpath("./h1")
    content = area[0]
    for extra in content.xpath(".//script|.//style|.//form|.//nav|.//figure|.//*[contains(@class,'trans-note')]"):
        extra.drop_tree()
    # Keep the release tables and lists in publication order, including localized package notes.
    parts = content.xpath(".//p[not(ancestor::li or ancestor::tr)] | .//h2 | .//h3 | .//h4 | "
                          ".//li[not(ancestor::li or ancestor::tr)] | .//tr[not(ancestor::tr)] | .//pre")
    body = "\n\n".join(t for node in parts if (t := (" · ".join(_text(cell) for cell in node.xpath('./th|./td'))
                                                      if node.tag == 'tr' else _text(node))))
    if not titles or not body:
        raise SourceError("Debian 文章没有可用正文")
    years = re.search(r"©\s*(\d{4}(?:\s*[-–]\s*\d{4})?)", _text(dom.xpath('//*[@id="fineprint"]')[0]))
    copyright_year = years.group(1) if years else str(published.year)
    author = f"Debian Project · © {copyright_year} Software in the Public Interest, Inc. and others"
    return {"title": _text(titles[0])[:500], "content": body, "source_url": url, "source_name": NAME,
            "source_type": "web", "author": author,
            "language": language, "category": NAME, "published_at": published,
            "copyright_status": "attributed", "license_name": PERMISSION}


def download(language, id, *, refresh=False):
    if refresh:
        paper = _paper.__wrapped__(language, id, None)
    else:
        paper = _paper(language, id, int(time() // 900))
    if paper is None:
        raise SourceError("Debian 未发布这篇公告的所选译本")
    return paper


def search(language, query, limit):
    bucket = int(time() // 900)
    wanted = max(12, limit) if query else limit
    ids = _ids(language, bucket, wanted)
    result = []
    for id, paper in zip(ids, _workers.map(lambda i: _paper(language, i, bucket), ids)):
        if not paper or query.casefold() not in (paper["title"] + "\n" + paper["content"]).casefold():
            continue
        result.append({"id": id, "title": paper["title"], "url": paper["source_url"], "source": SOURCE,
                       "source_name": NAME, "language": language, "author": paper["author"],
                       "published_at": paper["published_at"].date().isoformat()})
        if len(result) == limit:
            break
    return result
