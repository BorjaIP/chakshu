#!/usr/bin/env python3
"""Chak-shu: read-only recall over Markdown, with a verdict you cannot fake.

This module is the compatibility door. The engine lives in `answer`, `rank`, `index`,
`registry` and `rerank`; `ask()` keeps the shape the plugin, the eval and older callers
were written against, so the port did not break them.

    chak ask "how do I chunk a document for rag" --root ~/vault

Exit codes: 0 covered, 2 partial, 3 no coverage, 1 the store could not be read.
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import answer
import cli
import context
import vault as vault_mod
from text import terms as text_terms, tokenize

VERSION = cli.VERSION
COVERED, PARTIAL, NONE = "covered", "partial", "none"
EXIT = {COVERED: 0, PARTIAL: 2, NONE: 3}

_BLOCK_PUNCT = ("-", ">", "|", "#", "```", "!", "[", "http")


def _quotable(line):
    stripped = line.strip()
    if not stripped or stripped.startswith(_BLOCK_PUNCT):
        return False
    return len(stripped.split()) >= 5


def _best_line(page, matched, limit=160):
    """The first prose line that carries a matched term, so `path:line` stays citable."""
    wanted = set(matched)
    lines = page.body.splitlines()
    for number, line in enumerate(lines, start=1):
        if not _quotable(line):
            continue
        if wanted & set(tokenize(line)):
            return number, " ".join(line.split())[:limit]
    return 1, ""


def _legacy_verdict(verdict):
    return NONE if verdict == "no coverage" else verdict


def ask(root, question, limit=6, min_coverage=0.6, extra_skip=()):
    """The engine's answer in the older shape: verdict, terms, hits, scanned."""
    root = Path(root).expanduser().resolve()
    config = vault_mod.load_config(str(root))
    payload, _code = answer.cached_solve(root, config, question, min_coverage=min_coverage,
                                         limit=limit, use_cache=False)
    hits = []
    for match in payload.get("matches", []):
        page_path = root / match["note"]
        page = vault_mod.Page(page_path, root)
        line, snippet = _best_line(page, match.get("terms") or [])
        hits.append({
            "path": match["note"],
            "line": line,
            "title": page.title or page_path.stem,
            "heading": "",
            "snippet": snippet or (match.get("snippet") or ""),
            "score": match.get("score", 0.0),
            "matched": [t for t in match.get("terms") or [] if t != "registry"],
        })
    return {
        "question": question,
        "terms": text_terms(question),
        "coverage": float(payload.get("coverage") or 0.0),
        "best": float(payload.get("coverage") or 0.0),
        "matched": [t for t in (payload.get("concepts") or [])],
        "verdict": _legacy_verdict(payload.get("verdict") or "no coverage"),
        "hits": hits,
        "root": str(root),
        "scanned": len(vault_mod.iter_pages(root, config)) +
        len(vault_mod.iter_private(root, config)),
        "payload": payload,
    }


def render(result, max_chars=2000):
    text = context.render_text(result.get("payload") or {})
    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + "\n… (truncated)"
    return text


def format_context(result, max_chars=1500):
    block = context.context_block(result.get("payload") or {})
    return block[:max_chars]


def main(argv=None):
    return cli.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
