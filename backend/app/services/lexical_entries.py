from functools import lru_cache
from reader_lexicon import base_language, lookup, normalize
from reader_lexicon.basic import LOCAL


@lru_cache(maxsize=16384)
def local_entry(lemma,language):
    key=normalize(lemma,base_language(language))
    if base_language(language)=="en" and key in LOCAL:
        return {"lemma":key,"term_language":language,"definition":LOCAL[key],"definition_language":"zh",
                "source":"内置基础词表","local":True}
    return lookup(key,language)

