"""Token and phrase spans in original Unicode code points, including inflected surfaces."""
from dataclasses import dataclass
import re
from threading import local

from . import base_language, english_bases, normalize, table
from .acronyms import INITIALS, acronym_key


@dataclass(frozen=True)
class Anchor:
    start: int
    end: int
    lemma: str
    kind: str


EN_WORD = re.compile(r"(?:[A-Z]\.){2,8}|[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f]+")
OBJECTS = {"it","us","them","him","her","me","you"}
PHRASES = {"take into account","in turn","set out","artificial intelligence"}
_worker = local()


def ja_tokenizer():
    if not hasattr(_worker, "tokenizer"):
        from janome.tokenizer import Tokenizer
        _worker.tokenizer = Tokenizer()
    return _worker.tokenizer


def japanese(text):
    # Split before tokenizing so leading whitespace never disappears from offsets.
    for run in re.finditer(r"\S+",text):
        units = []
        at = run.start()
        for token in ja_tokenizer().tokenize(run.group()):
            end = at + len(token.surface)
            pos = token.part_of_speech.split(",")
            units.append((at,end,token.base_form if token.base_form != "*" else token.surface,pos))
            at = end
        for i,(start,end,lemma,pos) in enumerate(units):
            if pos[0] in ("記号","助詞","助動詞"):
                continue
            j = i + 1
            if pos[0] in ("動詞","形容詞"):
                while j < len(units):
                    kind = units[j][3]
                    if not (kind[0] == "助動詞" or kind[:2] in (["助詞","接続助詞"], ["動詞","非自立"])):
                        break
                    end = units[j][1]
                    j += 1
            yield Anchor(start,end,lemma,"lemma" if text[start:end] != lemma else "word")


def en_windows(text):
    tokens = list(EN_WORD.finditer(text))
    lexicon = table("en")
    for i, token in enumerate(tokens):
        short = acronym_key(token.group())
        if short:
            yield Anchor(token.start(), token.end(), short, "acronym")
            continue
        bases = english_bases(token.group())
        for lemma in bases:
            yield Anchor(token.start(),token.end(),lemma,"lemma" if lemma != normalize(token.group(),"en") else "word")
        words = []
        for j in range(i+1,min(i+6,len(tokens))):
            if not text[tokens[j-1].end():tokens[j].start()].isspace():
                break
            words.append(normalize(tokens[j].group(),"en"))
            tails = [words]
            if len(words)>1 and words[0] in OBJECTS:
                tails.append(words[1:])
            for tail in tails:
                for base in bases:
                    phrase = " ".join((base,*tail))
                    if phrase in PHRASES or phrase in lexicon:
                        yield Anchor(token.start(),tokens[j].end(),phrase,"phrase")


def chinese(text):
    lexicon = table("zh")
    for run in HAN.finditer(text):
        folded=normalize(run.group(),"zh")
        same_width=len(folded)==len(run.group())
        for start in range(run.start(),run.end()):
            for end in range(start+1,min(run.end(),start+12)+1):
                value=(folded[start-run.start():end-run.start()] if same_width else normalize(text[start:end],"zh"))
                if value in lexicon:
                    yield Anchor(start,end,value,"word" if end==start+1 else "subword")


def anchors(text, language):
    lang = base_language(language)
    if lang != "en":
        for match in re.finditer(r"(?<![A-Za-z0-9])(?:" + INITIALS.pattern + r")(?![A-Za-z0-9])", text):
            yield Anchor(match.start(), match.end(), acronym_key(match[0]), "acronym")
    if lang == "ja":
        yield from japanese(text)
    elif lang == "zh":
        yield from chinese(text)
    elif lang == "en":
        yield from en_windows(text)


def selection(text, start, end, language):
    if not 0 <= start < end <= len(text):
        raise ValueError("选区超出原文范围")
    lang = base_language(language)
    surface=text[start:end]
    short = acronym_key(surface)
    literal = (Anchor(start, end, short, "acronym") if short else
               Anchor(start, end, normalize(surface, lang), "selected"))
    candidates=[literal]
    # Limit contextual processing while keeping original paragraph coordinates.
    left=max(0,start-120)
    for hit in anchors(text[left:min(len(text),end+120)],lang):
        a,b=hit.start+left,hit.end+left
        if a<=start and end<=b:
            candidates.append(Anchor(a,b,hit.lemma,hit.kind))
    return list(dict.fromkeys(candidates))


def occurrences(text, term, language, mode):
    lang=base_language(language)
    short = acronym_key(term)
    if short and mode == "lemma":
        for token in EN_WORD.finditer(text):
            if acronym_key(token.group()) == short:
                yield token.start(), token.end()
        return
    key=normalize(term,lang)
    if mode=="literal" or lang not in {"en","ja","zh"}:
        pattern=re.escape(term)
        if lang not in {"ja","zh"}:
            pattern=r"(?<!\w)"+pattern+r"(?!\w)"
        for match in re.finditer(pattern,text,re.IGNORECASE):
            yield match.start(),match.end()
        return
    if lang=="zh":
        for run in HAN.finditer(text):
            width=len(term)
            for start in range(run.start(),run.end()-width+1):
                if normalize(text[start:start+width],lang)==key:
                    yield start,start+width
        return
    if lang=="en":
        query = key.split()
        bases = set(english_bases(query[0]))
        tokens=list(EN_WORD.finditer(text))
        for i,t in enumerate(tokens):
            if acronym_key(t.group()) or not bases.intersection(english_bases(t.group())):
                continue
            if len(query)==1:
                yield t.start(),t.end()
                continue
            for skip in (0,1):
                other=tokens[i+1:i+len(query)+skip]
                if len(other)!=len(query)-1+skip:
                    continue
                if skip and normalize(other[0].group(),"en") not in OBJECTS:
                    continue
                if any(not text[a.end():b.start()].isspace() for a,b in zip([t]+other,other)):
                    continue
                if [normalize(w.group(),"en") for w in other[skip:]]==query[1:]:
                    yield t.start(),other[-1].end()
                    break
        return
    query=list(japanese(term))
    lemmas={key}
    if len(query)==1:
        lemmas.add(query[0].lemma)
    for hit in japanese(text):
        if hit.lemma in lemmas:
            yield hit.start,hit.end

