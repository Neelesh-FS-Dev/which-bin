"""Text normalisation shared by the matcher, the item loader and the product name mapper.

Queries and aliases go through the same function, so a rule like "tins -> tin" stays consistent.
See docs/matching.md.
"""

from __future__ import annotations

import re
import unicodedata

# Filler words are removed from queries and aliases alike. "bin" is here, so "black bin" -> "black".
FILLER = frozenset(
    {
        "the",
        "a",
        "an",
        "my",
        "some",
        "of",
        "please",
        "what",
        "which",
        "where",
        "do",
        "i",
        "put",
        "go",
        "in",
        "to",
        "should",
        "bin",
        "and",
    }
)
# Words whose trailing "s" is not a plural marker.
NO_STRIP = frozenset({"glass", "grass", "gas", "swiss", "bus", "plus", "lens", "this", "is", "was", "has", "its"})

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def singularise(token: str) -> str:
    if len(token) <= 3 or token in NO_STRIP:
        return token
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith(("sses", "xes", "ches", "shes")):
        return token[:-2]
    if token.endswith("ss"):
        return token
    if token.endswith("s"):
        return token[:-1]
    return token


def normalise(text: str) -> str:
    """Return the canonical form of text, or '' if nothing meaningful remains."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    ascii_ish = _NON_ALNUM.sub(" ", stripped.casefold())
    tokens = [singularise(t) for t in ascii_ish.split() if t not in FILLER]
    return " ".join(tokens)
