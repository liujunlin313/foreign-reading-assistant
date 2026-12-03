import pytest
from app.services import plos

XML = b"""<article xml:lang="en" xmlns:xlink="http://www.w3.org/1999/xlink">
<front><article-meta><article-id pub-id-type="pmcid">PMC42</article-id>
<article-id pub-id-type="doi">10.1371/journal.pone.12345</article-id>
<title-group><article-title>Solar <italic>fields</italic></article-title></title-group>
<contrib-group><contrib contrib-type="author"><name><surname>River</surname>
<given-names>June</given-names></name></contrib></contrib-group>
<pub-date><year>2025</year><month>02</month><day>20</day></pub-date>
<permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"/></permissions>
</article-meta></front><body><sec><title>Results</title><p>The <italic>first</italic> result.</p>
<fig><caption><p>Diagram caption.</p></caption></fig><p>Another result.</p></sec></body>
<back><ref-list><p>References.</p></ref-list></back></article>"""


def test_ncbi_archive_fallback_verifies_the_same_pmc_article(monkeypatch):
    def get(path, limit, repository=plos.BASE):
        if repository == plos.BASE:
            raise plos.SourceError("network") from OSError()
        assert repository == plos.NCBI and "id=42" in path
        return b"<pmc-articleset>" + XML + b"</pmc-articleset>"
    monkeypatch.setattr(plos,"_get",get)
    assert plos.download("PMC42")["title"] == "Solar fields"


def test_plos_extracts_readable_body_and_attribution():
    paper = plos.parse_article(XML, "PMC42")
    assert paper["title"] == "Solar fields"
    assert paper["content"] == "The first result.\n\nAnother result."
    assert paper["published_at"].year == 2025
    assert paper["author"] == "June River"
    assert paper["source_url"].endswith("/PMC42")
    assert paper["license_name"].startswith("https://creativecommons.org/")


@pytest.mark.parametrize(("source", "doi"), [("elife", "10.7554/eLife.15078.2"),
                                              ("plos-medicine", "10.1371/journal.pmed.1001234")])
def test_added_journals_require_the_correct_edition_and_original_credit(source, doi):
    from app.services.editions import JOURNALS
    paper = plos.parse_article(XML.replace(b"10.1371/journal.pone.12345", doi.encode()), "PMC42", JOURNALS[source])
    assert paper["source_name"] == JOURNALS[source][0] and paper["author"] == "June River"
    with pytest.raises(plos.SourceError):
        plos.parse_article(XML, "PMC42", JOURNALS[source])


def test_author_group_does_not_credit_editors():
    grouped = XML.replace(b'<contrib-group><contrib contrib-type="author">',
                          b'<contrib-group content-type="author"><contrib>')
    editor = b'<contrib contrib-type="editor"><name><surname>Editor</surname></name></contrib>'
    grouped = grouped.replace(b'</contrib-group>', editor + b'</contrib-group>')
    assert plos.parse_article(grouped, "PMC42")["author"] == "June River"
    with pytest.raises(plos.IneligibleArticle):
        plos.parse_article(grouped.replace(b'content-type="author"', b'content-type="editor"'), "PMC42")


@pytest.mark.parametrize("replace", [
    (b"/by/", b"/by-nc-nd/"), (b"journal.pone", b"other"), (b"PMC42", b"PMC41"),
])
def test_plos_rejects_unlicensed_and_mismatched_records(replace):
    with pytest.raises(plos.SourceError):
        plos.parse_article(XML.replace(*replace), "PMC42")

