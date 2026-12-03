"""Unicode spans, frequency and reproducible original-text anchors."""
from collections import Counter
import re
import unicodedata
from reader_lexicon.acronyms import acronym_key

# Stop words are excluded from suggestions, but remain searchable in concordance.
STOP = set("""the and for that with from was were had his her she they this have not are you
who has will but our their le la les des une du et dans pour que die der das den und
ein eine mit el los las una del por para que en con il gli che per uma dos das com
het een van dit naar que não aus och как что это для или του της και και οι
من في على إلى عن هذا هذه الى है में और का के को से এবং এই 的是 です ます する""".split())


def characters(c):
    return any(lo <= ord(c) <= hi for lo, hi in ((0x3400, 0x9fff), (0x3040, 0x30ff), (0xf900, 0xfaff)))


def spans(text):
    i = 0
    while i < len(text):
        start = i
        if characters(text[i]):
            while i < len(text) and characters(text[i]):
                i += 1
            # Overlapping pairs are script-aware segments, not dictionary words.
            for k in range(start, max(start + 1, i - 1)):
                yield text[k:min(k + 2, i)], k, min(k + 2, i)
        elif text[i].isalpha():
            i += 1
            while i < len(text) and not characters(text[i]):
                c = text[i]
                if not (c.isalpha() or unicodedata.category(c).startswith("M")
                        or (c in "'’-" and i + 1 < len(text) and text[i + 1].isalpha())):
                    break
                i += 1
            yield text[start:i], start, i
        else:
            i += 1


def vocabulary_key(term, language="en"):
    short = acronym_key(term.strip())
    if short:
        return f"{language}:abbr:{short}"
    normalized = " ".join(unicodedata.normalize("NFKC", term).casefold().split())
    return normalized if language == "en" else f"{language}:{normalized}"


def profile(passages):
    counts, anchors = Counter(), {}
    for section, block, paragraph_id, text in passages:
        for surface, start, end in spans(text):
            term = unicodedata.normalize("NFKC", surface).casefold()
            if len(term) < 2 or len(term) > 80 or term in STOP:
                continue
            counts[term] += 1
            if term not in anchors:
                anchors[term] = {"section": section, "block_no": block, "paragraph_id": paragraph_id,
                                 "start": start, "end": end, "surface": surface,
                                 "text": text[max(0,start-42):end+52]}
    return [{"term": term, "count": count, **anchors[term]} for term, count in counts.most_common(160)]


def multilingual_difficulty(text, language):
    words = sum(1 for _ in spans(text))
    if words == 0:
        return None, {"method": "script_length_v1", "word_count": 0, "language": language}
    parts = [p for p in re.split(r"[.!?。！？؟।]+", text) if p.strip()]
    average = words / max(1, len(parts))
    thresholds = (14, 24, 38, 55) if language in ("zh", "ja") else (8, 14, 21, 30)
    level = 1 + sum(average >= t for t in thresholds)
    return level, {"method": "script_length_v1", "language": language, "word_count": words,
                   "average_sentence_units": round(average, 2)}
