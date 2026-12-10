"""One tokenizer for the whole package.

The index, the coverage score and the registry all have to agree on what a word is, or a
question that the index finds can fail to score. Accents are folded, a small Spanish and
English stemmer removes the endings that carry no meaning, and code names (`c#`, `c++`, `r`)
survive whole because they are one character long and still mean something.
"""

from __future__ import annotations

import re
import unicodedata

TOKEN = re.compile(r"[a-z0-9][a-z0-9.+#-]*")
SPECIAL_SINGLE = {"c#", "c++", "r"}
SPANISH_SUFFIXES = (
    "ando", "iendo", "ados", "adas", "idos", "idas", "ado", "ada", "ido", "ida",
    "amos", "emos", "imos", "aron", "ieron", "ar", "er", "ir", "as", "o",
)
STOPWORDS = frozenset("""
de la el los las un una unos unas y o que en con por para del al se su sus mi mis tu tus
lo como mas menos pero si no es son esta estan hay tengo tiene cuando donde quien
cual cuales cuanto cuanta cuantos cuantas sobre entre desde hasta muy ya tambien
the a an and or of to in on for with about from by is are was were be been being do does
did have has had how what when where which who whom why not no yes my me i you we they it
this that these those there their than then too very can could should would may might
know tell show say said
""".split())


def norm(text: str) -> str:
    """Lowercase and strip accents: `diseño` and `diseno` are the same word."""
    folded = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in folded if not unicodedata.combining(ch))


def stem(term: str) -> str:
    if term in SPECIAL_SINGLE:
        return term
    if term.endswith("ing") and len(term) > 7:
        term = term[:-3]
    else:
        for suffix in SPANISH_SUFFIXES:
            if term.endswith(suffix) and len(term) - len(suffix) >= 4:
                term = term[: -len(suffix)]
                break
    if len(term) > 5 and term.endswith("es"):
        term = term[:-2]
    elif len(term) > 4 and term.endswith("s"):
        term = term[:-1]
    return term


def tokenize(text: str) -> list[str]:
    """Every searchable term of a text, folded and stemmed, in order."""
    text = norm(text)
    text = re.sub(r"\bdata\W+sets?\b", "dataset", text)
    out = []
    for raw in TOKEN.findall(text):
        term = stem(raw.strip(".-"))
        if len(term) >= 2 or term in SPECIAL_SINGLE:
            out.append(term)
    return out


def terms(text: str) -> list[str]:
    """The terms of a question: the same tokenizer minus the words that carry no signal."""
    return [term for term in tokenize(text) if term not in STOPWORDS and len(term) >= 2]


def occurrences(term: str, text: str) -> int:
    """Word-boundary hits: `ia` must not match `via`, `ColBERTia` or `familia`."""
    return sum(candidate == term for candidate in tokenize(text))
