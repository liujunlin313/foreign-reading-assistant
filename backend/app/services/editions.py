"""Immutable provider and language choices; callers never supply a network address."""
import json
from collections import OrderedDict
from datetime import datetime, timezone
from functools import lru_cache
from html import unescape
from time import monotonic, time
from threading import Lock
from urllib.error import URLError
from urllib.request import build_opener, Request
from urllib.parse import urlencode, urlsplit

from lxml import html

from app.services import debian_news, plos

# The Japanese and traditional Chinese editions use publisher-specific host names.
LANGUAGES = {
    "en": ("英语", ""), "es": ("西班牙语", "es"), "fr": ("法语", "fr"),
    "pt": ("葡萄牙语", "pt"), "it": ("意大利语", "it"), "de": ("德语", "de"),
    "nl": ("荷兰语", "nl"), "ru": ("俄语", "ru"), "el": ("希腊语", "el"),
    "ar": ("阿拉伯语", "ar"), "zh": ("中文（繁体）", "zht"), "ja": ("日语", "jp"),
    "hi": ("印地语", "hi"), "bn": ("孟加拉语", "bn"),
}
EDITION_LABELS = {code: values[0] for code, values in LANGUAGES.items()}
EDITION_LABELS.update({"cs": "捷克语", "ko": "韩语", "sv": "瑞典语"})
GV = "global-voices"
JOURNALS = {"plos-one": ("PLOS ONE", "1932-6203", "pone"),
            "plos-biology": ("PLOS Biology", "1545-7885", "pbio"),
            "plos-climate": ("PLOS Climate", "2767-3200", "pclm"),
            "plos-medicine": ("PLOS Medicine", "1549-1676", "pmed"),
            "elife": ("eLife", "2050-084X", "elife")}


def catalogue():
    return {"languages": [{"code": code, "name": label, "rtl": code == "ar"}
                          for code, label in EDITION_LABELS.items()],
            "sources": [{"id": debian_news.SOURCE, "name": debian_news.NAME, "languages": list(debian_news.LANGUAGES)},
                        {"id": GV, "name": "Global Voices · 全球之声", "languages": list(LANGUAGES)}]
                       + [{"id": key, "name": journal[0], "languages": ["en"]} for key, journal in JOURNALS.items()]}


def endpoint(language):
    subdomain = LANGUAGES[language][1]
    return "https://" + (subdomain + "." if subdomain else "") + "globalvoices.org"


def _request(url):
    request = Request(url, headers={"User-Agent": "LinguaFlow/1.0", "Accept": "application/json"})
    for attempt in range(2):
        try:
            with build_opener(plos.NoRedirect).open(request, timeout=14) as response:
                raw = response.read(4_000_001)
                if len(raw) > 4_000_000:
                    raise plos.SourceError("刊源结果超过大小限制")
                return json.loads(raw)
        except (URLError, OSError, ValueError) as exc:
            if attempt or isinstance(exc, (ValueError, plos.SourceError)) or getattr(exc, "code", 500) < 500:
                raise plos.SourceError("刊源暂时不可用，请重试或切换刊源") from exc


# WordPress search results already contain full public text. Reuse the publisher's
# response when the reader chooses a result, even if the upstream goes offline.
_recent = OrderedDict()
_recent_lock = Lock()


def _remember(key, paper):
    with _recent_lock:
        _recent[key] = (monotonic(), paper)
        _recent.move_to_end(key)
        while len(_recent) > 96:
            _recent.popitem(last=False)


def _clean(markup):
    node = html.fragment_fromstring(markup, create_parent="article")
    for element in node.xpath("//script|//style|//form|//iframe|//figure|//noscript"):
        element.drop_tree()
    parts = [" ".join(el.text_content().split()) for el in node.xpath(".//p|.//h2|.//h3|.//li[not(.//p or .//li)]")]
    return "\n\n".join(part for part in parts if part)


def _paper(data, language):
    base = urlsplit(endpoint(language)).hostname
    uri = urlsplit(data["link"])
    allowed = {base} | ({"zh.globalvoices.org"} if language == "zh" else set())
    if uri.scheme != "https" or uri.netloc not in allowed:
        raise plos.SourceError("文章原文链接不属于该语种的刊源")
    if data.get("status") != "publish" or data["content"].get("protected"):
        raise plos.SourceError("这篇文章没有公开正文")
    body = _clean(data["content"]["rendered"])
    if not body:
        raise plos.SourceError("刊源没有提供可读取的正文")
    credits = [p.get("name") for p in data.get("_embedded", {}).get("author", []) if p.get("name")]
    author = ", ".join(credits) or "Global Voices"
    published = datetime.fromisoformat(data["date_gmt"]).replace(tzinfo=timezone.utc)
    return {"title": unescape(html.fragment_fromstring(data["title"]["rendered"], create_parent="span").text_content())[:500],
            "content": body, "source_url": data["link"], "source_name": "Global Voices", "source_type": "web",
            "author": author, "language": language, "category": "Global Voices", "published_at": published,
            "copyright_status": "attributed", "license_name": "Global Voices · CC BY 3.0 unless otherwise noted; see original credits"}


def _summary(id, paper):
    return {"id": str(id), "title": paper["title"], "url": paper["source_url"], "source": GV,
            "source_name": "Global Voices", "language": paper["language"], "author": paper["author"],
            "published_at": paper["published_at"].date().isoformat()}


@lru_cache(maxsize=48)
def _edition_feed(language, query, limit, bucket):
    args = {"per_page": limit, "_embed": "author"}
    if query:
        args["search"] = query
    data = _request(endpoint(language) + "/wp-json/wp/v2/posts?" + urlencode(args))
    if not isinstance(data, list):
        raise plos.SourceError("刊源未返回文章列表")
    results = []
    for post in data:
        try:
            paper = _paper(post, language)
            _remember((language, str(post["id"])), paper)
            results.append((int(post["id"]), paper))
        except (ValueError, KeyError, TypeError, html.etree.ParserError):
            continue
    return results


def search(source, language, query, limit):
    if source == GV:
        return [_summary(i, p) for i, p in _edition_feed(language, query, limit, int(time() // 900))]
    if source == debian_news.SOURCE:
        return debian_news.search(language, query, limit)
    journal = JOURNALS[source]
    return [{**item, "source": source, "source_name": journal[0], "language": "en"}
            for item in plos.search(query, limit, journal=journal)]


def download(source, language, id, *, refresh=False):
    if source == GV:
        if not id.isascii() or not id.isdigit() or len(id) > 10 or int(id) < 1:
            raise ValueError("无效的文章编号")
        with _recent_lock:
            cached = _recent.get((language, id))
            if cached and not refresh and monotonic() - cached[0] < 900:
                return cached[1]
        data = _request(endpoint(language) + "/wp-json/wp/v2/posts/" + str(int(id)) + "?_embed=author")
        if not isinstance(data, dict) or str(data.get("id")) != id:
            raise plos.SourceError("刊源返回了不同的文章编号")
        return _paper(data, language)
    if source == debian_news.SOURCE:
        return debian_news.download(language, id, refresh=refresh)
    return plos.download(id, journal=JOURNALS[source])
