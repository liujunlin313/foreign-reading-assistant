from functools import lru_cache
from reader_lexicon import base_language, lookup, normalize, table
from reader_lexicon.basic import LOCAL
from reader_lexicon.acronyms import acronym_entry, acronym_key


# These readers' glosses also cover grammatical words absent from WordNet and
# discontinuous phrases whose English explanation cannot be looked up verbatim.
PHRASE_DETAILS = {
    "who": ("谁；哪一位；……的人", "A pronoun used to ask about a person or introduce a clause describing someone."),
    "us": ("我们（宾格）", "The object form of 'we', referring to the speaker and one or more other people."),
    "take into account": (LOCAL["take into account"], "To consider a fact or circumstance when making a judgment or decision."),
    "in turn": (LOCAL["in turn"], "One after another, or as a result of something that happened before."),
    "set out": (LOCAL["set out"], "To begin a journey or task, or to present information in a clear order."),
}


@lru_cache(maxsize=1)
def chinese_terms_by_sense():
    """Crosswalk Chinese Open Wordnet and the source entry by shared synset."""
    terms = {}
    for word, senses in table("zh").items():
        for sense in senses.split():
            names = terms.setdefault(sense, [])
            if len(names) < 3:
                names.append(word)
    return terms


@lru_cache(maxsize=16384)
def local_entry(lemma,language):
    short = acronym_key(lemma)
    if short:
        return acronym_entry(short, language)
    lang = base_language(language)
    key = normalize(lemma, lang)
    if lang == "en" and key in PHRASE_DETAILS:
        zh, en = PHRASE_DETAILS[key]
        return {"lemma": key, "term_language": language, "definition": zh, "definition_language": "zh",
                "gloss_zh": zh, "detail_en": en, "source": "内置基础词表", "local": True}
    entry = lookup(key, language)
    zh = LOCAL.get(key) if lang == "en" else None
    if not (entry or zh):
        return None
    entry = entry or {"lemma": key, "term_language": language, "source": "内置基础词表", "local": True}
    ids = table(lang).get(key, "").split()[:2]
    en = entry.get("definition")
    if not zh:
        for sense in ids:
            words = chinese_terms_by_sense().get(sense, ())
            if words:
                zh = "；".join(words)
                en = table("definitions")[sense]
                entry["source"] += " / Chinese Open Wordnet"
                break
    if zh:
        entry.update(definition=zh, definition_language="zh")
    return {**entry, "gloss_zh": zh, "detail_en": en}


def entry_for_anchor(hit, language, text):
    if hit.kind == "acronym":
        return acronym_entry(hit.lemma, language, text, hit.start)
    return local_entry(hit.lemma, language)

