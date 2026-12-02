"""Small, transparent English-text heuristic shared by both readers."""
import re


def reading_difficulty(text, language="en"):
    if language != "en":
        from reading_terms import multilingual_difficulty
        return multilingual_difficulty(text, language)
    words = re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", text)
    if not words:
        return None, {"method": "sentence_length_v2", "word_count": 0}
    sentences = max(1, len(re.findall(r"[.!?]+(?:\s|$)|[.!?]+(?=[”’'\"])", text)))
    average = len(words) / sentences
    ratio = sum(len(word) >= 9 for word in words) / len(words)
    score = min(100, 2 * average + 100 * ratio)
    level = 1 + sum(score >= threshold for threshold in (20, 35, 50, 70))
    return level, {"score": round(score, 1), "average_sentence_words": round(average, 2),
                   "long_word_ratio": round(ratio, 3), "word_count": len(words),
                   "method": "sentence_length_v2"}
