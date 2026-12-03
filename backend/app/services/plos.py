"""Read PLOS ONE's open English edition through Europe PMC's REST API."""
import json
import re
import time
from datetime import datetime, timezone
from http.client import HTTPException
from threading import Lock
from urllib.error import URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from lxml import etree

BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest"
JOURNAL = "PLOS ONE"
DEFAULT_JOURNAL = (JOURNAL, "1932-6203", "pone")
PMC_ID = re.compile(r"PMC[1-9][0-9]{0,10}")
XLINK = "http://www.w3.org/1999/xlink"
_rate_lock = Lock()
_last_request = 0.0


class SourceError(ValueError):
    """Source unavailable, ineligible, or lacking readable text."""


class IneligibleArticle(SourceError):
    """One source record lacks the attribution or license needed for publication."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


NCBI = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def _get(path: str, limit: int, repository=BASE) -> bytes:
    # All callers construct a path under the fixed repository. Redirects are disabled.
    global _last_request
    with _rate_lock:
        pause = 0.35 - (time.monotonic() - _last_request)
        if pause > 0:
            time.sleep(pause)
        _last_request = time.monotonic()
    request = Request(repository + path, headers={"User-Agent": "ForeignReadingAssistant/1.0"})
    try:
        deadline = time.monotonic() + 100
        with build_opener(NoRedirect).open(request, timeout=45) as response:
            data = bytearray()
            while chunk := response.read(64 * 1024):
                if time.monotonic() > deadline:
                    raise SourceError("刊源响应超时，请重试")
                if len(data) + len(chunk) > limit:
                    raise SourceError("刊源响应超过大小限制")
                data.extend(chunk)
            return bytes(data)
    except (HTTPException, URLError, OSError) as exc:
        raise SourceError("Europe PMC 暂时无法提供该资源，请稍后重试") from exc


def source_url(article_id: str) -> str:
    return f"https://europepmc.org/articles/{article_id}"


def search(topic: str, limit: int, journal=DEFAULT_JOURNAL) -> list[dict]:
    words = re.findall(r"[^\W_]+", topic, re.UNICODE)
    phrase = " ".join(words)
    query = f"ISSN:{journal[1]} AND OPEN_ACCESS:Y AND LANG:eng AND IN_EPMC:Y"
    if phrase:
        query = f'TITLE_ABS:"{phrase}" AND ' + query
    params = urlencode({"query": query, "format": "json", "pageSize": limit,
                        "resultType": "lite"}, quote_via=quote)
    try:
        results = json.loads(_get("/search?" + params, 2_000_000))["resultList"]["result"]
        return [
            {"id": item["pmcid"], "url": source_url(item["pmcid"]), "source": journal[0],
             "title": _plain_title(item["title"]), "author": item.get("authorString", ""),
             "published_at": item.get("firstPublicationDate")}
            for item in results if PMC_ID.fullmatch(item.get("pmcid") or "")
            and item.get("isOpenAccess") == "Y"
        ]
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise SourceError("无法识别 Europe PMC 的检索结果") from exc


def _plain_title(title: str) -> str:
    return " ".join("".join(etree.HTML(title).itertext()).split()) if "<" in title else title


def _text(node) -> str:
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def _publication_date(meta):
    dates = meta.findall("pub-date")
    dates.sort(key=lambda d: d.get("pub-type") != "epub")
    for date in dates:
        try:
            return datetime(int(date.findtext("year")), int(date.findtext("month", "1")),
                            int(date.findtext("day", "1")), tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
    return None


def parse_article(data: bytes, article_id: str, journal=DEFAULT_JOURNAL) -> dict:
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
    try:
        root = etree.fromstring(data, parser=parser)
    except etree.XMLSyntaxError as exc:
        raise SourceError("刊源返回了无法读取的文章 XML") from exc
    if root.tag == "pmc-articleset" and len(root.findall("article")) == 1:
        root = root.find("article")
    meta = root.find("front/article-meta")
    if meta is None:
        raise SourceError("缺少文章元数据")
    ids = {n.get("pub-id-type"): _text(n) for n in meta.findall("article-id")}
    if not PMC_ID.fullmatch(article_id) or article_id not in {
        ids.get("pmcid"), "PMC" + ids.get("pmc", "")
    }:
        raise SourceError("文章编号与请求不一致")
    doi_pattern = r"10\.7554/eLife\.\d+(?:\.\d+)?" if journal[2] == "elife" else rf"10\.1371/journal\.{journal[2]}\.\d+"
    if not re.fullmatch(doi_pattern, ids.get("doi", ""), re.I):
        raise SourceError("该文献不属于 " + journal[0])
    if root.get("{http://www.w3.org/XML/1998/namespace}lang", "en").split("-")[0] != "en":
        raise SourceError("此来源只接收英文全文")
    urls = meta.xpath("permissions/license/descendant-or-self::*/@xlink:href",
                      namespaces={"xlink": XLINK})
    license_url = next((u for u in urls if re.fullmatch(
        r"https?://creativecommons\.org/(?:licenses/by|publicdomain/zero)/\d\.\d/?", u)), "")
    if not license_url:
        raise IneligibleArticle("全文未标明可识别的 CC BY 或 CC0 许可")
    title = _text(meta.find("title-group/article-title"))
    paragraphs = [_text(p) for p in root.xpath(
        "body//p[not(ancestor::fig or ancestor::table-wrap or ancestor::boxed-text "
        "or ancestor::supplementary-material or ancestor::p)]")]
    content = "\n\n".join(p for p in paragraphs if p)
    if not title or not content:
        raise SourceError("刊源没有可导入的英文标题或正文")
    authors = []
    for name in meta.xpath("contrib-group/contrib[@contrib-type='author' or "
                           "(not(@contrib-type) and parent::contrib-group[@content-type='author'])]"):
        parts = [name.findtext("name/given-names", ""), name.findtext("name/surname", "")]
        author = " ".join(p for p in parts if p) or _text(name.find("collab"))
        if author:
            authors.append(author)
    if not authors:
        raise IneligibleArticle("全文缺少可核实的作者署名")
    return {"title": title[:500], "content": content, "author": ", ".join(authors),
            "source_url": source_url(article_id), "source_name": journal[0],
            "source_type": "web", "category": "Science", "language": "en",
            "published_at": _publication_date(meta), "license_name": license_url,
            "copyright_status": "open_access"}


def download(article_id: str, journal=DEFAULT_JOURNAL) -> dict:
    if not PMC_ID.fullmatch(article_id):
        raise SourceError("文章编号无效")
    limit = 6 * 1024 * 1024
    try:
        raw = _get(f"/{article_id}/fullTextXML", limit)
    except SourceError as exc:
        if not isinstance(exc.__cause__, (HTTPException, URLError, OSError)):
            raise
        raw = _get(f"/efetch.fcgi?db=pmc&id={article_id[3:]}&retmode=xml", limit, NCBI)
    return parse_article(raw, article_id, journal)

