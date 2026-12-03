"""Read initials as written; prefer an expansion supplied by the author."""
import re


NAMES = {
    "PLOS": ("Public Library of Science", "公共科学图书馆", "A nonprofit publisher of open-access research journals, including PLOS Biology.", "https://plos.org/about/"),
    "WHO": ("World Health Organization", "世界卫生组织", "The United Nations agency that coordinates international public health.", "https://www.who.int/about"),
    "UN": ("United Nations", "联合国", "An international organization whose members cooperate on peace, security and development.", "https://www.un.org/en/about-us"),
    "GDP": ("gross domestic product", "国内生产总值", "The value of final goods and services produced within an economy over a given period.", None),
    "AI": ("artificial intelligence", "人工智能", "Computer systems that perform tasks such as learning, reasoning or interpreting language.", None),
    "DOI": ("digital object identifier", "数字对象标识符", "A persistent identifier used to find a digital object, such as a research article.", "https://www.doi.org/"),
    "PDF": ("portable document format", "便携式文档格式", "A document format that preserves the layout of a page across devices.", None),
}
INITIALS = re.compile(r"(?:[A-Z][A-Z0-9]{1,11}|(?:[A-Z]\.){2,8}|PLoS)")
ENGLISH_WORD = re.compile(r"[A-Za-z]+(?:[-’'][A-Za-z]+)*")
CONNECTORS = {"and", "of", "the", "for", "in", "to", "on", "at", "with", "a", "an"}


def acronym_key(surface):
    if INITIALS.fullmatch(surface):
        return surface.replace(".", "").upper()
    return None


def _components(short, words):
    for components in (words, [word for word in words if word.lower() not in CONNECTORS]):
        if "".join(word[0].upper() for word in components) == short:
            return [{"letter": letter, "word": word} for letter, word in zip(short, components)]
    return []


def _expanded_form(short, text, position):
    # Accept only adjacent parenthesized initials and words whose initials agree.
    notation = r"\.?".join(map(re.escape, short)) + r"\.?"
    matches = []
    for match in re.finditer(r"\(\s*" + notation + r"\s*\)", text, re.I):
        before = re.search(r"([A-Za-z][A-Za-z ’'\-]*)\s*$", text[:match.start()])
        words = ENGLISH_WORD.findall(before[1])[-16:] if before else []
        for index in range(len(words) - 1, -1, -1):
            phrase = words[index:]
            parts = _components(short, phrase)
            if parts:
                matches.append((abs(match.start() - position), " ".join(phrase), parts))
                break
    for match in re.finditer(r"(?<!\w)" + notation + r"\s*\(\s*([A-Za-z][A-Za-z ’'\-]{1,160})\s*\)", text, re.I):
        words = ENGLISH_WORD.findall(match[1])
        parts = _components(short, words)
        if parts:
            matches.append((abs(match.start() - position), " ".join(words), parts))
    return min(matches, key=lambda item: item[0])[1:] if matches else (None, [])


def acronym_entry(short, language, text="", start=0):
    left = max(0, start - 650)
    full, parts = _expanded_form(short, text[left:start + 650], start - left)
    known = NAMES.get(short)
    entry = {"lemma": short, "term_language": language, "local": True, "acronym": True,
             "definition": None, "definition_language": None, "source": None}
    if known and (not full or full.casefold() == known[0].casefold()):
        full, zh, en, url = known
        entry.update(gloss_zh=zh, detail_en=en, definition=zh, definition_language="zh",
                     full_form=full, components=_components(short, full.split()),
                     source="缩略语词表", source_url=url)
    elif full:
        entry.update(full_form=full, components=parts, detail_en=full, definition=full,
                     definition_language="en", source="原文中的全称")
    return entry
