
"""Normalize titles and author names consistently across sources."""
import re
import unicodedata


def normalize(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))
