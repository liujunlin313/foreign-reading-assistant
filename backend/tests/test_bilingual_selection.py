import asyncio

from app.api.lexicon import BilingualSelection, Packet, Paragraph, Selection, fill_gloss, offline_packet, resolve
from app.api.wordbook import Passage, save_passage
from reader_lexicon.analysis import occurrences


def select_word(text, term, language="en"):
    start = text.rindex(term)
    return resolve(Selection(text=text, start=start, end=start + len(term), language=language))["options"]


def test_publisher_and_organization_keep_their_initials_and_offsets():
    text = "📚 PLoS and PLOS Biology published a report about WHO. Guess who wrote it."
    for surface in ("PLoS", "PLOS"):
        rows = select_word(text, surface)
        entry, = rows
        assert entry["gloss_zh"] == "公共科学图书馆"
        assert entry["full_form"] == "Public Library of Science"
        assert [part["word"] for part in entry["components"]] == ["Public", "Library", "of", "Science"]
        assert entry["lemma"] == "PLOS" and text[entry["start"]:entry["end"]] == surface
    org, = select_word(text, "WHO")
    assert org["gloss_zh"] == "世界卫生组织" and org["detail_en"]
    assert [text[a:b] for a, b in occurrences(text, "WHO", "en", "lemma")] == ["WHO"]
    assert [text[a:b] for a, b in occurrences(text, "who", "en", "lemma")] == ["who"]
    assert select_word(text, "who")[0]["gloss_zh"].startswith("谁")


def test_explicit_expansion_overrides_dictionary_and_round_trips_offline():
    text = "Wildlife Habitat Observatory (WHO) opened today. WHO will publish maps."
    entry, = select_word(text, "WHO")
    assert entry["full_form"] == "Wildlife Habitat Observatory"
    assert not entry.get("gloss_zh")
    saved = offline_packet(Packet(language="en", paragraphs=[
        Paragraph(block_no=3, text=text), Paragraph(block_no=4, text="WHO updated its guidance.")
    ]))
    a, b = saved["paragraphs"]
    first_short = next(span for span in a["spans"] if span[2] == "WHO")
    assert saved["entries"][first_short[-1]]["full_form"] == entry["full_form"]
    second_short = next(span for span in b["spans"] if span[2] == "WHO")
    assert saved["entries"][second_short[-1]]["gloss_zh"] == "世界卫生组织"
    reverse, = select_word("The DPH (Department of Public Health) met today.", "DPH")
    assert reverse["components"] == [{"letter":"D","word":"Department"},
                                     {"letter":"P","word":"Public"},{"letter":"H","word":"Health"}]


def test_unknown_initials_have_no_invented_expansion_and_ordinary_word_has_both_languages():
    entry, = select_word("We consulted ZZZQ.", "ZZZQ")
    assert entry["acronym"] and not entry.get("full_form") and not entry.get("definition")
    nasa, = select_word("NASA issued the report.", "NASA")
    assert nasa["full_form"] == "national aeronautics and space administration" and nasa["detail_en"]
    ambiguous, = select_word("The MS was recorded.", "MS")
    assert not ambiguous.get("full_form")
    for text, surface in (("A curious dolphin.", "dolphin"), ("They took it into account.", "took")):
        rows = select_word(text, surface)
        if surface == "took":
            rows = [row for row in rows if row["kind"] == "phrase" and row["lemma"] == "take into account"]
        assert any(row.get("gloss_zh") and row.get("detail_en") for row in rows)


def test_bilingual_supplement_uses_bounded_context_and_preserves_an_explicit_expansion(monkeypatch):
    from app.api import lexicon
    excerpt = "The DPH (Department of Public Health) met today."
    monkeypatch.setattr(lexicon.settings, "deepseek_api_key", "test")

    async def answer(self, messages):
        assert "Department of Public Health" in messages[1]["content"]
        return {"choices":[{"message":{"content":'{"gloss_zh":"公共卫生部门","detail_en":"A department responsible for public health."}'}}]}

    monkeypatch.setattr(lexicon.DeepSeekClient, "chat", answer)
    start = excerpt.index("DPH")
    entry = asyncio.run(fill_gloss(BilingualSelection(text=excerpt, start=start, end=start + 3,
                                                      language="en", lemma="DPH")))
    assert entry["gloss_zh"] == "公共卫生部门" and entry["full_form"] == "Department of Public Health"
    assert "AI" in entry["source"]


def test_saving_acronym_does_not_merge_the_lowercase_word(db):
    text = "WHO asked who wrote it."
    ids = []
    for term in ("who", "WHO"):
        start = text.index(term)
        entry = select_word(text, term)[0]
        saved = save_passage(Passage(kind="book", id="7", version_id="1", block_no=0, title="Notes",
            text=text, term=term, start=start, end=start + len(term), lemma=entry["lemma"],
            definition=entry["gloss_zh"], definition_language="zh"), db)
        ids.append(saved["id"])
    assert len(set(ids)) == 2
