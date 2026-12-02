"""Local lexical entries. All offsets in the companion analysis module are Unicode code points."""
from functools import lru_cache
import gzip
from importlib.resources import files
import json
import unicodedata


DATA = files(__package__).joinpath("data")
SOURCES = {"en":"Princeton WordNet 3.0", "ja":"Japanese Wordnet / Princeton WordNet",
           "zh":"Chinese Open Wordnet / Princeton WordNet"}
URLS = {"en":"https://wordnet.princeton.edu/", "ja":"https://bond-lab.github.io/wnja/",
        "zh":"https://bond-lab.github.io/cow/"}


def base_language(code):
    return code.lower().split("-",1)[0]


@lru_cache(maxsize=5)
def table(name):
    with DATA.joinpath(name + ".tsv.gz").open("rb") as stream:
        with gzip.open(stream, "rt", encoding="utf8") as text:
            return dict(line.rstrip("\n").split("\t",1) for line in text)


@lru_cache(maxsize=1)
def chinese_converter():
    from opencc import OpenCC
    return OpenCC("t2s")


@lru_cache(maxsize=32768)
def normalize(surface, language):
    value = " ".join(unicodedata.normalize("NFKC",surface).casefold().replace("’","'").split())
    return chinese_converter().convert(value) if language == "zh" else value


@lru_cache(maxsize=1)
def manifest():
    return json.loads(DATA.joinpath("manifest.json").read_text(encoding="utf8"))


def coverage(language):
    lang = base_language(language)
    return {"language":language,"local":lang in SOURCES,"entries":manifest()["entries"].get(lang,0),
            "source":SOURCES.get(lang),"definition_language":"en" if lang in SOURCES else None}


# Consult the WordNet exception lists before productive suffix rules. Keep a lexical
# surface as an alternative, e.g. "saw" can also name the tool.
@lru_cache(maxsize=32768)
def english_bases(word):
    lexemes = table("en")
    word = normalize(word,"en")
    guesses = table("en-exceptions").get(word,"").split("|")
    for ending, replacements in (("ies",("y",)),("ves",("f","fe")),("es",("","e")),
                                 ("ed",("","e")),("ing",("","e")),("s",("",)),
                                 ("ier",("y",)),("iest",("y",)),("er",("",)),("est",("",))):
        if len(word) <= len(ending)+1 or not word.endswith(ending):
            continue
        stem = word[:-len(ending)]
        guesses.extend(stem + replacement for replacement in replacements)
        if ending in ("ed","ing","er","est") and len(stem)>2 and stem[-1]==stem[-2]:
            guesses.append(stem[:-1])
    return tuple(dict.fromkeys([g for g in guesses if g and g in lexemes]+[word]))


def lookup(lemma, language):
    lang = base_language(language)
    if lang not in SOURCES:
        return None
    key = normalize(lemma,lang)
    ids = table(lang).get(key)
    if not ids:
        return None
    definitions = table("definitions")
    senses = [definitions[s] for s in ids.split()[:2]]
    return {"lemma":key, "term_language":language, "definition":" / ".join(senses),
            "definition_language":"en", "source":SOURCES[lang], "source_url":URLS[lang],
            "license":"WordNet", "local":True}

