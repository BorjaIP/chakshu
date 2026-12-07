#!/usr/bin/env python3
"""Chakshu: the eye that reads what Medha kept.

Read-only recall over a folder of Markdown. It finds the notes that answer a question and
says whether they answer it at all. It never writes, never indexes, keeps no database and
starts no daemon: it reads the files as they are, every time.

    python3 recall.py ask "how do I chunk a document for rag" --root ~/vault
    python3 recall.py ask "..." --root ~/vault --json

Exit codes: 0 the store answers, 3 it does not, 2 it could not read the store.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import unicodedata
from pathlib import Path

VERSION = "0.1.0"

# Folders that never hold a note worth citing.
SKIP_DIRS = frozenset({
    ".git", ".obsidian", ".trash", ".venv", "venv", "node_modules", "__pycache__",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build", "site-packages",
})

# Short, high-frequency words that carry no signal in a question. English and Spanish,
# because the store is usually bilingual even when the notes are not.
STOPWORDS = frozenset("""
a al algo an and are as at be been but by can con como cual cuando de del desde donde do does
el en es esa ese eso esta este esto for from fue ha has have hay he how i if in is it its la
las le lo los me mi more most my no not o of on or para pero por porque que qué se si sin so
sobre su sus than that the their them then there these they this those to too un una uno was
we were what when where which who why will with y ya yo your
cuando cuanto cuanta cuantos cuenta cuentame dime donde explica funciona funcionan hace hacer
hay puedes puedo quien quienes quiero quiere significa sirve tengo
""".split())

WORD_RE = re.compile(r"[a-z0-9]+")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
FRONT_RE = re.compile(r"^---\s*$")


def normalize(text: str) -> str:
    """Lowercase and strip accents, so `diseño` finds `diseno` and vice versa."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn").lower()


def tokens(text: str) -> list[str]:
    return [w for w in WORD_RE.findall(normalize(text)) if len(w) > 1 and w not in STOPWORDS]


def _frontmatter_title(lines: list[str]) -> str:
    """The `title:` of a YAML block, when the file opens with one."""
    if not lines or not FRONT_RE.match(lines[0]):
        return ""
    for line in lines[1:40]:
        if FRONT_RE.match(line):
            break
        if line.startswith("title:"):
            return line.split(":", 1)[1].strip().strip("\"'")
    return ""


class Doc:
    """One Markdown file, as much of it as ranking needs."""

    __slots__ = ("path", "title", "headings", "body_tokens", "text", "lines", "mtime",
                 "path_tokens", "heading_tokens", "counts", "prefixes")

    def __init__(self, path: Path, root: Path):
        raw = path.read_text(encoding="utf-8", errors="replace")
        self.path = path
        self.text = normalize(raw)
        self.lines = raw.splitlines()
        self.mtime = path.stat().st_mtime
        self.headings: list[tuple[int, str]] = []
        for number, line in enumerate(self.lines, start=1):
            match = HEADING_RE.match(line)
            if match:
                self.headings.append((number, match.group(2)))
        stem = path.stem.replace("-", " ").replace("_", " ")
        self.title = _frontmatter_title(self.lines) or (
            self.headings[0][1] if self.headings else stem
        )
        self.body_tokens = WORD_RE.findall(self.text)
        self.path_tokens = set(tokens(stem)) | set(tokens(str(path.relative_to(root).parent)))
        self.heading_tokens = set(tokens(" ".join(h for _, h in self.headings)))
        self.counts: dict[str, int] = {}
        for word in self.body_tokens:
            self.counts[word] = self.counts.get(word, 0) + 1
        # Prefix buckets, so `chunk` finds `chunking` and `chunked` without a stemmer:
        # five characters is long enough that two unrelated words rarely share one.
        self.prefixes: dict[str, int] = {}
        for word, count in self.counts.items():
            if len(word) >= 5:
                key = word[:5]
                self.prefixes[key] = self.prefixes.get(key, 0) + count


def walk(root: Path, extra_skip: tuple[str, ...] = ()) -> list[Path]:
    """Every `*.md` under root, minus the folders nobody wants cited."""
    skip = SKIP_DIRS | frozenset(extra_skip)
    found: list[Path] = []
    for current, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in skip and not d.startswith(".")]
        for name in files:
            if name.lower().endswith(".md"):
                found.append(Path(current) / name)
    return sorted(found)


def load(root: Path, extra_skip: tuple[str, ...] = ()) -> list[Doc]:
    docs: list[Doc] = []
    for path in walk(root, extra_skip):
        try:
            docs.append(Doc(path, root))
        except OSError:
            continue
    return docs


def score(docs: list[Doc], terms: list[str]) -> tuple[list[dict], float, list[str], float]:
    """Rank documents against the question's terms and report how much of it they cover."""
    if not docs or not terms:
        return [], 0.0, [], 0.0

    total = len(docs)
    df = {term: sum(1 for d in docs if term in d.counts) for term in terms}
    # A term nobody uses is worthless to rank by, but it is what makes the verdict honest:
    # if half the question is nowhere in the store, the store does not answer it.
    idf = {term: math.log((total + 1) / (df[term] + 1)) + 1.0 for term in terms}

    def near(term: str, words: set[str]) -> bool:
        if term in words:
            return True
        return len(term) >= 5 and any(w.startswith(term) for w in words)

    phrase = " ".join(terms)
    hits = []
    for doc in docs:
        points = 0.0
        matched = []
        for term in terms:
            count = doc.counts.get(term, 0)
            if not count and len(term) >= 5:
                count = doc.prefixes.get(term[:5], 0)
            in_title = near(term, doc.path_tokens)
            in_heading = near(term, doc.heading_tokens)
            if not (count or in_title or in_heading):
                continue
            matched.append(term)
            weight = 4.0 if in_title else (3.0 if in_heading else 1.0)
            points += idf[term] * weight * (1.0 + math.log(count) if count else 1.0)
        if not matched:
            continue
        if len(terms) > 1 and phrase in doc.text:
            points += 3.0 * len(terms)
        hits.append({"doc": doc, "score": points, "matched": matched})

    if not hits:
        return [], 0.0, [], 0.0

    hits.sort(key=lambda h: (-h["score"], -h["doc"].mtime))
    top = hits[0]["score"]
    relevant = [h for h in hits if h["score"] >= max(1.0, 0.35 * top)]
    covered = sorted({term for h in relevant for term in h["matched"]})
    # Weight the verdict by how rare each term is. "kv cache paged attention" is not
    # answered by a note that only says "attention": the term that carries the question
    # is the one no note has, and counting heads equally hides that.
    total_weight = sum(idf[t] for t in terms)
    covered_weight = sum(idf[t] for t in covered)
    best = max(len(h["matched"]) / len(terms) for h in relevant)
    # Two numbers, because they answer different questions: `coverage` is how much of the
    # question the vault holds anywhere, `best` is how much one note holds. A note answers
    # a question; the vault does not, unless a digest note does it for the vault.
    return relevant, (covered_weight / total_weight if total_weight else 0.0), covered, best


def _body_start(doc: "Doc") -> int:
    """First line after the YAML block, so a snippet quotes prose and not `title: …`."""
    if not doc.lines or not FRONT_RE.match(doc.lines[0]):
        return 0
    for index, line in enumerate(doc.lines[1:40], start=1):
        if FRONT_RE.match(line):
            return index + 1
    return 0


def _quotable(line: str) -> bool:
    """A line worth quoting: prose, not a bullet, a table row, a link or a code fence."""
    stripped = line.strip()
    if not stripped or stripped.startswith(("-", ">", "|", "#", "```", "!", "[", "http")):
        return False
    return len(stripped.split()) >= 5


def best_line(doc: Doc, terms: list[str], limit: int = 160) -> tuple[int, str, str]:
    """The line that best represents the match: a heading if one hits, else the best prose."""
    wanted = set(terms)
    for number, heading in doc.headings:
        if wanted & set(tokens(heading)):
            return number, heading, ""
    start = _body_start(doc)
    fallback = None
    for number, line in enumerate(doc.lines[start:], start=start + 1):
        words = set(WORD_RE.findall(normalize(line)))
        if not (wanted & words):
            continue
        text = " ".join(line.split())
        if _quotable(line) and len(wanted & words) > 1:
            return number, "", text[:limit]
        if _quotable(line) and fallback is None:
            fallback = (number, "", text[:limit])
    if fallback:
        return fallback
    return start + 1, "", ""


def ask(root: Path, question: str, limit: int = 6, min_coverage: float = 0.6,
        extra_skip: tuple[str, ...] = ()) -> dict:
    terms = tokens(question)
    docs = load(root, extra_skip)
    relevant, coverage, covered, best = score(docs, terms)
    results = []
    for hit in relevant[:limit]:
        doc = hit["doc"]
        line, heading, snippet = best_line(doc, hit["matched"])
        results.append({
            "path": str(doc.path.relative_to(root)),
            "line": line,
            "title": doc.title,
            "heading": heading,
            "snippet": snippet,
            "score": round(hit["score"], 2),
            "matched": hit["matched"],
        })
    return {
        "question": question,
        "terms": terms,
        "coverage": round(coverage, 3),
        "best": round(best, 3),
        "matched": covered,
        "verdict": "yes" if (best >= min_coverage and relevant) else "none",
        "hits": results,
        "root": str(root),
        "scanned": len(docs),
    }


def render(result: dict) -> str:
    hits = result["hits"]
    matched = len(result["matched"])
    total = len(result["terms"])
    out = []
    if not hits:
        out.append(f"chakshu: nothing in {result['root']} answers that.")
    else:
        out.append(f"chakshu: {len(hits)} note(s) · {matched}/{total} terms · {result['scanned']} scanned")
        for index, hit in enumerate(hits, start=1):
            where = f"{hit['path']}:{hit['line']}"
            out.append(f"\n{index}. {where} · {hit['title']}")
            if hit["heading"]:
                out.append(f"   # {hit['heading']}")
            if hit["snippet"]:
                out.append(f"   > {hit['snippet']}")
    share = f"{matched}/{total} terms · best note {result['best']:.2f}"
    if result["verdict"] == "yes":
        out.append(f"\ncoverage: yes ({share})")
    else:
        out.append(f"\ncoverage: none ({share}) — the store cannot answer this. "
                   "Say so instead of guessing.")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="chakshu",
        description="Read-only recall over Markdown: what answers this, and does it answer it.",
    )
    parser.add_argument("--version", action="version", version=f"chakshu {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    ask_parser = sub.add_parser("ask", help="find the notes that answer a question")
    ask_parser.add_argument("question", help="the question, in words")
    ask_parser.add_argument("--root", default=os.environ.get("CHAKSHU_ROOT", "."),
                            help="folder of Markdown to read (default: $CHAKSHU_ROOT or .)")
    ask_parser.add_argument("--limit", type=int, default=6, help="how many notes to show")
    ask_parser.add_argument("--min-coverage", type=float, default=0.7,
                            help="share of the question's weight that must be found (0-1)")
    ask_parser.add_argument("--skip", action="append", default=[],
                            help="extra folder name to ignore, repeatable")
    ask_parser.add_argument("--json", action="store_true", help="machine-readable output")

    args = parser.parse_args(argv)
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"chakshu: not a folder: {root}", file=sys.stderr)
        return 2

    result = ask(root, args.question, limit=args.limit,
                 min_coverage=args.min_coverage, extra_skip=tuple(args.skip))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))
    return 0 if result["verdict"] == "yes" else 3


if __name__ == "__main__":
    raise SystemExit(main())
