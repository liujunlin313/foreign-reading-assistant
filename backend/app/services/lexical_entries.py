"""将选区词形、局部上下文与词典条目对应，保留有依据的缩略词展开。"""

from functools import lru_cache
from reader_lexicon import base_language, lookup, normalize, table
from reader_lexicon.basic import LOCAL
from reader_lexicon.acronyms import CONNECTORS, ENGLISH_WORD, acronym_entry, acronym_key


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


def prepare_english_dictionary():
    """Load the shared English reading tables once before accepting lookups."""
    for name in ("en", "en-exceptions", "definitions"):
        table(name)
    chinese_terms_by_sense()


@lru_cache(maxsize=1)
def dictionary_initials():
    """Accept a spelled-out name only when WordNet links both forms to the same sense."""
    result = {}
    en = table("en")
    for phrase, senses in en.items():
        if " " not in phrase:
            continue
        words = phrase.split()
        if not all(ENGLISH_WORD.fullmatch(w) for w in words):
            continue
        for parts in (words, [w for w in words if w not in CONNECTORS]):
            initials = "".join(w[0] for w in parts)
            if not 2 <= len(initials) <= 12 or initials not in en:
                continue
            for sense in set(senses.split()).intersection(en[initials].split()):
                result.setdefault(initials.upper(), {})[(phrase, sense)] = parts
    return result


def resolve_acronym(short, language, text="", start=0):
    entry = acronym_entry(short, language, text, start)
    if entry.get("full_form"):
        return entry
    names = dictionary_initials().get(short, {})
    if len(names) != 1:
        return entry
    (name, sense), parts = next(iter(names.items()))
    zh = "；".join(chinese_terms_by_sense().get(sense, ()))
    en = table("definitions")[sense]
    return {**entry, "full_form": name, "gloss_zh": zh or None, "detail_en": en,
            "definition": zh or en, "definition_language": "zh" if zh else "en",
            "source": "Princeton WordNet" + (" / Chinese Open Wordnet" if zh else ""),
            "source_url": "https://wordnet.princeton.edu/",
            "components": [{"letter": letter, "word": word} for letter, word in zip(short, parts)]}


@lru_cache(maxsize=16384)
def local_entry(lemma,language):
    short = acronym_key(lemma)
    if short:
        return resolve_acronym(short, language)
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
        return resolve_acronym(hit.lemma, language, text, hit.start)
    return local_entry(hit.lemma, language)

