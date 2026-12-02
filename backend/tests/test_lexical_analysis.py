from reader_lexicon import coverage, lookup
from reader_lexicon.analysis import occurrences, selection


def test_phrase_and_original_unicode_offsets():
    text = "🌿 They took it into account. Then they take it into account."
    rows = list(occurrences(text,"take into account","en","lemma"))
    assert [text[a:b] for a,b in rows] == ["took it into account","take it into account"]
    a = text.index("took")
    assert any(hit.lemma=="take into account" and (hit.start,hit.end)==rows[0]
               for hit in selection(text,a,a+4,"en"))
    assert list(occurrences(text,"take into account","en","literal")) == []


def test_japanese_and_chinese_use_original_offsets():
    text="🍙昨日は食べました。明日も食べる。"
    rows=list(occurrences(text,"食べる","ja","lemma"))
    assert [text[a:b] for a,b in rows]==["食べました","食べる"]
    assert lookup("食べる","ja")["definition_language"]=="en"
    text="📚學校氣候和氣候學。"
    assert [text[a:b] for a,b in occurrences(text,"气候","zh-Hant","lemma")]==["氣候","氣候"]
    assert any(hit.lemma=="气候" for hit in selection(text,3,4,"zh-Hant"))
    assert lookup("學校","zh-Hant")["lemma"]=="学校"
    assert coverage("ar")["local"] is False


def test_selection_and_download_preserve_same_original_phrase_and_gloss():
    from app.api.lexicon import Packet, Paragraph, Selection, offline_packet, resolve
    text = "🪶 They took it into account."
    start = text.index("took")
    chosen = resolve(Selection(text=text,start=start,end=start+4,language="en"))
    phrase = next(item for item in chosen["options"] if item["lemma"]=="take into account")
    assert phrase["surface"]=="took it into account" and phrase["definition_language"]=="zh"
    saved = offline_packet(Packet(language="en",paragraphs=[Paragraph(block_no=7,text=text)]))
    assert saved["entries"][phrase["lemma"]]["definition"]==phrase["definition"]
    assert [phrase["start"],phrase["end"],phrase["lemma"],"phrase"] in saved["paragraphs"][0]["spans"]
