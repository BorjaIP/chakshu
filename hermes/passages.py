"""Quotable passages: the few lines of a note that carry the answer, cut to a budget.

A match used to carry one lead line and the agent then opened the whole note. A passage is
citable text instead: about 220 characters around the term that matched, snapped to word
boundaries, tagged with the note's path, its line number and its nearest heading. The answer
holds at most three per note, and the whole answer is held to a token cap by dropping whole
passages from the end — never by cutting a sentence in half.

The cap is `CHAK_BUDGET_TOKENS` when set, 900 otherwise. Nothing here reads or writes the
vault beyond the note the caller already matched.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from text import tokenize

MAX_PASSAGES = 3
CONTEXT_CHARS = 220
DEFAULT_BUDGET = 900
MIN_WORDS = 4
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
NOT_PROSE = ("|", "---", "<")


def estimate_tokens(text):
    """Rough but stable: four characters per token, the usual English and Spanish ratio."""
    return max(0, round(len(text or "") / 4))


def budget_tokens(default=DEFAULT_BUDGET):
    """The cap on one answer's passages: `CHAK_BUDGET_TOKENS`, else the documented default."""
    raw = os.environ.get("CHAK_BUDGET_TOKENS", "").strip()
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def _body_lines(page):
    """The note body split into lines, plus how many file lines precede it."""
    body = str(getattr(page, "body", "") or "")
    lines = body.splitlines()
    try:
        text = Path(page.path).read_text(encoding="utf-8")
    except (OSError, TypeError):
        return lines, 0
    if body and text.endswith(body):
        return lines, text[: len(text) - len(body)].count("\n")
    return lines, 0


def _window(line, term, span=CONTEXT_CHARS):
    """About `span` characters around `term`, snapped outward to whitespace."""
    at = line.lower().find(str(term).lower())
    at = 0 if at < 0 else at
    pad = max(0, (span - len(str(term))) // 2)
    start = max(0, at - pad)
    end = min(len(line), start + span)
    start = max(0, end - span)
    if start > 0:
        space = line.find(" ", start, at)
        start = space + 1 if space != -1 else 0
    if end < len(line):
        space = line.rfind(" ", at + len(str(term)), end)
        end = space if space != -1 else len(line)
    text = " ".join(line[start:end].split())
    if start > 0:
        text = "…" + text
    if end < len(line):
        text = text + "…"
    return text


def note_passages(page, terms, limit=MAX_PASSAGES):
    """Up to `limit` passages from one note, each with its path, line and nearest heading."""
    wanted = [str(term) for term in (terms or []) if term and term != "registry"]
    if not wanted or page is None:
        return []
    lines, offset = _body_lines(page)
    found, heading, in_fence = [], "", False
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence or not line:
            continue
        head = HEADING.match(line)
        if head:
            heading = head.group(2).strip()
            continue
        if line.startswith(NOT_PROSE) or len(line.split()) < MIN_WORDS:
            continue
        words = set(tokenize(line))
        present = [term for term in wanted if term in words]
        if not present:
            continue
        text = _window(line, present[0])
        if not text or any(item["text"] == text for item in found):
            continue
        found.append({"path": page.rel, "line": offset + number,
                      "heading": heading, "text": text})
        if len(found) >= limit:
            break
    return found


def under_budget(groups, budget=None):
    """Keep a prefix of the flattened passages that fits `budget`, and what it spent.

    `groups` is `(note, passages)` in match order. A passage is kept whole or dropped whole:
    the first one that would cross the cap ends the answer, so no sentence is cut.
    """
    cap = budget_tokens() if budget is None else budget
    kept, spent = {}, 0
    for rel, items in groups:
        for passage in items or []:
            cost = estimate_tokens(passage.get("text"))
            if spent + cost > cap:
                return kept, spent
            kept.setdefault(rel, []).append(passage)
            spent += cost
    return kept, spent
