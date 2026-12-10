"""The concept registry: one table in which a human says which note owns which word.

A row is a claim, not a guess. `load_registry` reads the claims, `expand` turns the ones a
question touches into boosts for the note that owns them, and `build_registry` writes a
skeleton a human can certify. The engine works with no registry at all: lexical only.

The table lives at `root / config.registry` and is ordinary Markdown, so the vault stays
readable in any editor and a missing file is not an error.
"""

from __future__ import annotations

import re
from pathlib import Path

from text import norm, terms, tokenize
from vault import has_title

CELL_SPLIT = re.compile(r"(?<!\\)\|")
LINK = re.compile(r"\[\[([^\]|#]+)")
SEPARATOR = re.compile(r":?-{2,}:?")
CELL_UNESCAPE = re.compile(r"\\\|")
WHITESPACE = re.compile(r"\s+")

GENERAL_CUTOFF = 0.75
ALIAS_SHARE = 0.5


def parse_rows(text: str) -> list[dict]:
    """Rows of every table in the file, keyed by the lowercased header."""
    rows: list[dict] = []
    header = None
    for lineno, line in enumerate(text.split("\n"), 1):
        if not line.startswith("|"):
            header = None
            continue
        cells = [CELL_UNESCAPE.sub("|", c).strip() for c in CELL_SPLIT.split(line)[1:-1]]
        if all(SEPARATOR.fullmatch(c) for c in cells if c):
            continue
        if header is None:
            header = [c.lower() for c in cells]
            continue
        if len(cells) != len(header):
            rows.append({"__error__": "line %d has %d cells, header has %d"
                         % (lineno, len(cells), len(header))})
            continue
        row = dict(zip(header, cells))
        row["__line__"] = str(lineno)
        rows.append(row)
    return rows


def note_index(root) -> dict[str, str]:
    """Lowercased stem -> path without suffix, for every Markdown file under the root."""
    root = Path(root)
    index: dict[str, str] = {}
    for path in sorted(root.rglob("*.md")):
        parts = path.relative_to(root).parts
        if any(part.startswith(".") for part in parts):
            continue
        index.setdefault(path.stem.lower(), path.relative_to(root).with_suffix("").as_posix())
    return index


def resolve_owner(raw: str, index: dict[str, str], root) -> str:
    """A relative path, a bare title, or a stem -> the note that owns it; empty if unknown."""
    raw = (raw or "").strip().strip("`")
    if not raw:
        return ""
    root = Path(root)
    direct = root / (raw + ".md")
    if direct.is_file():
        return direct.relative_to(root).with_suffix("").as_posix()
    return index.get(raw.split("/")[-1].lower(), "")


def split_aliases(raw: str) -> list[str]:
    """Comma-separated aliases, lowercased, keeping commas that sit inside `fresh, not`."""
    return [alias.strip().lower() for alias in re.split(r",(?![^(]*\))", raw or "") if alias.strip()]


def load_registry(root, config, pages=None) -> list[dict]:
    """Certified-or-not rows as `{concept, aliases, owner, related}`; empty when absent.

    Rows without a concept and rows that do not parse are dropped: a broken table must
    degrade the answer to lexical, never raise inside the agent's loop.
    """
    root = Path(root)
    path = root / config.registry
    if not path.is_file():
        return []
    index = note_index(root)
    for page in pages or []:
        index.setdefault(page.name.lower(), Path(page.rel).with_suffix("").as_posix())
    concepts: list[dict] = []
    for row in parse_rows(path.read_text(encoding="utf-8")):
        if "__error__" in row or "concept" not in row:
            continue
        concept = row["concept"].strip()
        if not concept:
            continue
        related = [resolve_owner(target, index, root) for target in LINK.findall(row.get("related", ""))]
        concepts.append({
            "concept": concept,
            "aliases": split_aliases(row.get("aliases", "")),
            "owner": resolve_owner(row.get("owner note", ""), index, root),
            "related": [target for target in related if target],
        })
    return concepts


def expand(query: str, concepts: list[dict], pages=None) -> tuple[list[str], dict[str, float]]:
    """Concept names the question touches, and the boost each owner note earns.

    An alias counts when the question contains it whole; failing that, when every term of
    a multi-word alias is at least half present and the owner note shares two terms with
    the question. The specific concept wins over the general one.
    """
    q = " " + norm(query) + " "
    query_terms = set(terms(query))
    hits: list[str] = []
    boost: dict[str, float] = {}
    matched: list[tuple[int, dict]] = []
    owner_pages = {Path(page.rel).with_suffix("").as_posix(): page for page in (pages or [])}
    for concept in concepts:
        names = [concept["concept"].lower()] + list(concept.get("aliases") or [])
        best = max((len(norm(name)) for name in names if name and re.search(
            r"(?<![a-z0-9])" + re.escape(norm(name)) + r"(?![a-z0-9])", q)), default=0)
        if not best and len(query_terms) >= 2:
            alias_matches = []
            for alias in concept.get("aliases") or []:
                alias_terms = set(tokenize(alias))
                overlap = query_terms & alias_terms
                if len(alias_terms) >= 2 and len(overlap) / len(alias_terms) >= ALIAS_SHARE:
                    alias_matches.append(max(map(len, overlap)))
            owner = concept.get("owner") or ""
            page = owner_pages.get(Path(owner).with_suffix("").as_posix()) if alias_matches and owner else None
            if page is not None:
                owner_terms = set(tokenize(page.name + " " + " ".join(page.aliases) + " " + page.body))
                if len(query_terms & owner_terms) >= 2:
                    best = max(alias_matches)
        if best:
            matched.append((best, concept))
    keep = [(size, concept) for size, concept in matched
            if not any(size < other and size / other < GENERAL_CUTOFF for other, _row in matched)]
    for size, concept in keep:
        hits.append(concept["concept"])
        weight = 5.0 if size >= 10 else (4.0 if size >= 4 else 1.5)
        if concept.get("owner"):
            boost[concept["owner"]] = boost.get(concept["owner"], 0) + weight
        for related in concept.get("related") or []:
            boost[related] = boost.get(related, 0) + weight / 4
    return hits, boost


def _cell(value: str) -> str:
    return WHITESPACE.sub(" ", value or "").strip().replace("|", "\\|")


def build_registry(pages, certified: str = "no") -> str:
    """A registry skeleton from the vault itself: one row per note with a title.

    Nothing is invented. Every row is marked uncertified until a human edits the file,
    because only a human can say that a note really owns a word.
    """
    lines = [
        "# Concept registry",
        "",
        "One row per note that declares a `title` in its frontmatter. A row claims that the",
        "owner note is where that concept is written down; `aliases` are the other words a",
        "question may use for it. A human certifies a row by editing this file: replace the",
        "`certified` value with a `YYYY-MM-DD` date once the claim is true.",
        "",
        "| concept | aliases | owner note | related | certified |",
        "| --- | --- | --- | --- | --- |",
    ]
    for page in sorted(pages, key=lambda page: page.rel):
        if not has_title(page):
            continue
        owner = Path(page.rel).with_suffix("").as_posix()
        lines.append("| %s | %s | %s |  | %s |" % (
            _cell(page.title), _cell(", ".join(page.aliases)), _cell(owner), _cell(certified)))
    return "\n".join(lines) + "\n"


def validate(rows: list[dict], root) -> tuple[list[str], int, int]:
    """Every problem in the table: missing owners, alias clashes, bad dates, dangling links."""
    index = note_index(root)
    problems: list[str] = []
    seen: dict[str, str] = {}
    concepts: set[str] = set()
    for row in rows:
        if "__error__" in row:
            problems.append(row["__error__"])
            continue
        concept = row.get("concept", "").strip()
        if not concept:
            problems.append("line %s: row with no concept" % row["__line__"])
            continue
        if concept.lower() in concepts:
            problems.append("line %s: duplicate concept %r" % (row["__line__"], concept))
        concepts.add(concept.lower())
        if not resolve_owner(row.get("owner note", ""), index, root):
            problems.append("line %s: owner note %r does not exist"
                            % (row["__line__"], row.get("owner note", "")))
        if not row.get("definition", "").strip():
            problems.append("line %s: %r has no definition" % (row["__line__"], concept))
        cert = row.get("certified", "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cert):
            problems.append("line %s: %r certified %r is not a YYYY-MM-DD date"
                            % (row["__line__"], concept, cert))
        for target in LINK.findall(row.get("related", "")):
            if not resolve_owner(target, index, root):
                problems.append("line %s: %r relates to missing note %r"
                                % (row["__line__"], concept, target))
        for alias in split_aliases(row.get("aliases", "")):
            owner = seen.get(alias)
            if owner and owner != concept:
                problems.append("line %s: alias %r claimed by both %r and %r"
                                % (row["__line__"], alias, owner, concept))
            seen[alias] = concept
    return problems, len(concepts), len(seen)
