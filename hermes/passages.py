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
SENTENCE_END = re.compile(r"[.!?](?:\s|$)")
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
    """About `span` characters around `term`, widened to the sentence it belongs to.

    A quote that stops mid-sentence is a misquote, and one that starts mid-sentence is a
    riddle: both are refused in a citation. So the window is first taken around the term, then
    widened to the nearest full stop on each side when it is close enough, and only trimmed at
    a word boundary when it is not.
    """
    at = line.lower().find(str(term).lower())
    at = 0 if at < 0 else at
    length = len(str(term))
    pad = max(0, (span - length) // 2)
    start = max(0, at - pad)
    end = min(len(line), start + span)
    start = max(0, end - span)
    if start > 0:
        opened = max((found.end() for found in SENTENCE_END.finditer(line, max(0, start - 140), at)),
                     default=None)
        if opened is not None:
            start = opened
        else:
            space = line.find(" ", start, at)
            start = space + 1 if space != -1 else 0
    closed = SENTENCE_END.search(line, max(end, at + length))
    if closed is not None and closed.end() - end <= 160:
        end = closed.end()
    elif end < len(line):
        space = line.rfind(" ", at + length, end)
        end = space if space != -1 else len(line)
    text = " ".join(line[start:end].split())
    if start > 0:
        text = "…" + text
    if end < len(line):
        text = text + "…"
    return text


def _paragraphs(lines):
    """Prose blocks as `(text, [(offset, line number)])`, with hard-wrapped lines joined.

    A note wraps its sentences at eighty characters, so windowing one line cuts the sentence
    in half wherever the author happened to press enter. A paragraph is the unit that carries
    a thought, and joining it is what makes a quote quotable.
    """
    block, starts, heading = [], [], ""
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line:
            if block:
                yield " ".join(block), starts, heading
                block, starts = [], []
            continue
        if FENCE.match(line):
            if block:
                yield " ".join(block), starts, heading
                block, starts = [], []
            continue
        head = HEADING.match(line)
        if head:
            if block:
                yield " ".join(block), starts, heading
                block, starts = [], []
            heading = head.group(2).strip()
            continue
        if line.startswith(NOT_PROSE):
            if block:
                yield " ".join(block), starts, heading
                block, starts = [], []
            continue
        offset = sum(len(part) + 1 for part in block)
        starts.append((offset, number))
        block.append(line)
    if block:
        yield " ".join(block), starts, heading


def _line_of(starts, offset):
    """Which source line a character offset of a joined paragraph came from."""
    number = starts[0][1] if starts else 1
    for begin, line_number in starts:
        if begin > offset:
            break
        number = line_number
    return number


def note_passages(page, terms, limit=MAX_PASSAGES):
    """Up to `limit` passages from one note, each with its path, line and nearest heading."""
    wanted = [str(term) for term in (terms or []) if term and term != "registry"]
    if not wanted or page is None:
        return []
    lines, offset = _body_lines(page)
    found = []
    for paragraph, starts, heading in _paragraphs(lines):
        if len(paragraph.split()) < MIN_WORDS:
            continue
        present = [term for term in wanted if term in set(tokenize(paragraph))]
        if not present:
            continue
        text = _window(paragraph, present[0])
        if not text or any(item["text"] == text for item in found):
            continue
        at = paragraph.lower().find(present[0].lower())
        found.append({"path": page.rel, "line": offset + _line_of(starts, max(0, at)),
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
