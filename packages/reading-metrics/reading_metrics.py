"""Sentence and vocabulary estimates for the reading shelf's practice bands."""
from functools import lru_cache
import gzip
from importlib.resources import files
import re


ENGLISH_METHOD = "english_practice_v3"


@lru_cache(maxsize=1)
def vocabulary_ranks():
    with files("reader_lexicon").joinpath("data", "english-frequency.txt.gz").open("rb") as stream:
        with gzip.open(stream, "rt", encoding="ascii") as words:
            return {word.strip(): rank for rank, word in enumerate(words, 1)}


def reading_difficulty(text, language="en"):
    if language != "en":
        from reading_terms import multilingual_difficulty
        return multilingual_difficulty(text, language)
    words = re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", text)
    if not words:
        return None, {"method": ENGLISH_METHOD, "word_count": 0}
    sentences = max(1, len(re.findall(r"[.!?]+(?:\s|$)|[.!?]+(?=[”’'\"])", text)))
    average = len(words) / sentences
    ratio = sum(len(word) >= 9 for word in words) / len(words)
    ranks = vocabulary_ranks()
    word_ranks = [ranks.get(word.lower().replace("’", "'").split("'")[0], 10001) for word in words]
    common = sum(rank <= 3000 for rank in word_ranks) / len(words)
    rare = sum(rank > 10000 for rank in word_ranks) / len(words)
    score = min(100, 1.35 * average + 48 * (1 - common) + 50 * rare + 30 * ratio)
    level = 1 + sum(score >= threshold for threshold in (24, 36, 48, 64))
    return level, {"score": round(score, 1), "average_sentence_words": round(average, 2),
                   "long_word_ratio": round(ratio, 3), "word_count": len(words),
                   "common_word_coverage": round(common, 3), "rare_word_share": round(rare, 3),
                   "method": ENGLISH_METHOD}
