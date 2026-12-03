"""Match bibliographic titles across spacing, word order and known translations."""
from functools import lru_cache
import re
import unicodedata


# These are work titles, not edition IDs. Every returned edition must exist in the catalogue.
WORKS = (
    ("红与黑", "紅與黑", "黑与红", "The Red and the Black", "Le Rouge et le Noir"),
    ("战争与和平", "戰爭與和平", "War and Peace", "La Guerre et la Paix"),
    ("傲慢与偏见", "傲慢與偏見", "Pride and Prejudice", "Orgueil et Préjugés"),
    ("悲惨世界", "悲慘世界", "Les Misérables", "The Wretched"),
    ("基督山伯爵", "The Count of Monte Cristo", "Le Comte de Monte-Cristo"),
    ("双城记", "雙城記", "A Tale of Two Cities", "Le Conte de deux cités"),
    ("简爱", "簡愛", "Jane Eyre"),
    ("白鲸", "白鯨", "Moby Dick", "Moby-Dick"),
    ("小王子", "The Little Prince", "Le Petit Prince"),
    ("爱丽丝梦游仙境", "愛麗絲夢遊仙境", "Alice's Adventures in Wonderland", "Alice au pays des merveilles"),
)
PARTICLES = set("a an the and of in to le la les l de du des un une et".split())


def normalized(text):
    folded = unicodedata.normalize("NFKD", text or "").casefold()
    return " ".join(re.findall(r"[^\W_]+", "".join(ch for ch in folded if not unicodedata.combining(ch))))


def significant(words):
    return tuple(w for w in words.split() if w not in PARTICLES)


def spellings(name):
    words = normalized(name)
    parts = significant(words)
    yield words.replace(" ", "")
    if 1 < len(parts) <= 8:
        for series in (parts, parts[::-1]):
            for glue in ("", "and", "et"):
                yield glue.join(series)


ALIASES = {spelling: group for group in WORKS for title in group for spelling in spellings(title)}


@lru_cache(maxsize=256)
def variants(query):
    name = normalized(query)
    translations = ALIASES.get(name.replace(" ", ""), ())
    if not translations and len(significant(name)) > 1:
        translations = ALIASES.get("".join(significant(name)), ())
    return tuple(dict.fromkeys(normalized(t) for t in (name, *translations) if t))


class TitleQuery:
    def __init__(self, query):
        self.forms = [(q, q.replace(" ", ""), significant(q)) for q in variants(query)]

    def rank(self, title, authors=""):
        heading = normalized(title)
        name = normalized(re.split(r"[:;：；]", title, maxsplit=1)[0])
        compact = heading.replace(" ", "")
        author = normalized(authors)
        words = set((heading + " " + author).split())
        best = None
        for query, joined, parts in self.forms:
            if query == name or query == heading:
                return 0
            if joined == name.replace(" ", "") or heading.startswith(query + " "):
                score = 1
            elif query in heading or (len(joined) >= 4 and joined in compact):
                score = 2
            elif len(self.forms) > 1:
                # For a known work, two scattered words can point to an unrelated local book
                # and incorrectly suppress discovery of the requested translation.
                if not parts or sorted(parts) != sorted(significant(name)):
                    continue
                score = 2
            elif parts and all(w in words for w in parts):
                score = 3
            elif len(joined) >= 4 and joined in author.replace(" ", ""):
                score = 3
            elif len(parts) == 1 and len(joined) >= 5 and joined in spellings(name):
                score = 3
            else:
                continue
            best = score if best is None else min(best, score)
        return best
