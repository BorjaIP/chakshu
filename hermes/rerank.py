"""The optional second opinion: Jev as a filter with two pins, never a reorderer.

Jev is a client library that lives in another project. It is imported inside `jev_rerank`,
so the package works without it, and every failure degrades to the lexical answer. This
module is also the only place where a note's text may leave the machine: private notes
leave as a lead, public notes as a passage, and nothing at all when privacy says so.
"""

from __future__ import annotations

import os
import re
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

CANONICAL = "CHAK_JEV_"
LEGACY = "PKM_JEV_"
DEFAULT_ORDER = "bm25"
ORDERS = ("bm25", "jev")
DEFAULT_PRIVACY = "private-lead"
PRIVACIES = ("public-only", "private-lead", "everything")
FRONTMATTER = re.compile(r"\A---\r?\n.*?\r?\n---[ \t]*\r?\n?", re.S)
GATE = 0.35


@dataclass(frozen=True)
class Settings:
    home: str = "~/.hermes/hermes-jev-skills"
    passage_chars: int = 900
    private_chars: int = 300
    threshold: float = 0.5
    top_k: int = 4
    order: str = DEFAULT_ORDER
    privacy: str = DEFAULT_PRIVACY


def _first(environ: Mapping[str, str], name: str) -> str | None:
    for prefix in (CANONICAL, LEGACY):
        value = environ.get(prefix + name)
        if value not in (None, ""):
            return value
    return None


def _int(environ: Mapping[str, str], name: str, default: int) -> int:
    try:
        return max(0, int(str(_first(environ, name)).strip()))
    except (TypeError, ValueError):
        return default


def _float(environ: Mapping[str, str], name: str, default: float) -> float:
    try:
        return float(str(_first(environ, name)).strip())
    except (TypeError, ValueError):
        return default


def _choice(environ: Mapping[str, str], name: str, allowed: tuple[str, ...], default: str) -> str:
    value = (_first(environ, name) or "").strip().lower()
    return value if value in allowed else default


def settings_from_env(environ: Mapping[str, str] | None = None) -> Settings:
    """Every setting, canonical prefix first and the legacy prefix as fallback."""
    env = os.environ if environ is None else environ
    home = _first(env, "HOME") or Settings.home
    return Settings(
        home=str(Path(home).expanduser()) if home else home,
        passage_chars=_int(env, "PASSAGE_CHARS", Settings.passage_chars),
        private_chars=_int(env, "PRIVATE_CHARS", Settings.private_chars),
        threshold=_float(env, "THRESHOLD", Settings.threshold),
        top_k=_int(env, "TOP_K", Settings.top_k),
        order=_choice(env, "ORDER", ORDERS, Settings.order),
        privacy=_choice(env, "PRIVACY", PRIVACIES, Settings.privacy),
    )


def _prefixes(private_prefixes: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(p if p.endswith("/") else p + "/" for p in private_prefixes)


def passage(root, rel: str, settings: Settings,
            private_prefixes: tuple[str, ...] = ("private/",)) -> str:
    """The text Jev may see for one note, or '' when privacy forbids any."""
    rel = str(rel or "").replace("\\", "/")
    if rel.startswith("./"):
        rel = rel[2:]
    private = rel.startswith(_prefixes(private_prefixes))
    if private and settings.privacy == "public-only":
        return ""
    limit = settings.passage_chars
    if private and settings.privacy != "everything":
        limit = settings.private_chars
    try:
        text = (Path(root) / rel).read_text(encoding="utf-8", errors="ignore")
    except (OSError, ValueError):
        return ""
    text = FRONTMATTER.sub("", text, count=1)
    return " ".join(text.split())[: max(0, limit)]


def _number(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _note_of(match) -> str:
    if not isinstance(match, dict):
        return ""
    return str(match.get("note") or match.get("path") or "")


def _unavailable(error, withheld: list) -> dict:
    return {"status": "unavailable", "error": str(error)[:200], "withheld": withheld}


def jev_rerank(query: str, matches, root, settings: Settings,
               private_prefixes: tuple[str, ...] = ("private/",)) -> dict:
    """Score the shortlisted notes with Jev. Never raises; never blocks the answer."""
    withheld: list[str] = []
    try:
        candidates = []
        for match in matches or []:
            note = _note_of(match)
            if not note:
                continue
            text = passage(root, note, settings, private_prefixes)
            if text:
                candidates.append({"id": note, "text": text})
            else:
                withheld.append(note)
        if not candidates:
            return {"status": "skipped", "reason": "no passage could be sent",
                    "withheld": withheld}
        home = str(Path(settings.home).expanduser()) if settings.home else ""
        if home and home not in sys.path:
            sys.path.insert(0, home)
        from jevkit import rerank as _rerank

        started = time.monotonic()
        result = _rerank.rerank(query, candidates, top_k=settings.top_k,
                                relevance_threshold=settings.threshold)
        if not isinstance(result, dict):
            raise TypeError("rerank returned no mapping")
        elapsed = round(1000 * (time.monotonic() - started))
        scores = {}
        for note, value in (result.get("scores") or {}).items():
            value = value if isinstance(value, dict) else {}
            scores[str(note)] = {"relevance": round(_number(value.get("relevance")), 2),
                                 "injection": round(_number(value.get("injection")), 2)}
        ordered = sorted(scores, key=lambda note: (-scores[note]["relevance"], note))
        return {
            "status": result.get("status", "ok"),
            "screening": result.get("screening"),
            "selected": list(result.get("selected_ids") or []),
            "order": ordered,
            "scores": scores,
            "answerable": result.get("answerable"),
            "unjudged": list(result.get("unjudged_ids") or []),
            "dropped_injection": list(result.get("dropped_injection_ids") or []),
            "withheld": withheld,
            "latency_ms": result.get("latency_ms") or elapsed,
            "usage": result.get("usage") or {},
        }
    except Exception as exc:
        return _unavailable(f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__,
                            withheld)


def apply_rerank(payload: dict, verdict_code: int, result: dict,
                 order: str = DEFAULT_ORDER) -> tuple[dict, int]:
    """Prune the shortlist, keep the lexical first and Jev's first, and gate on both."""
    mode = order if order in ORDERS else DEFAULT_ORDER
    matches = payload.get("matches") or []
    by_note = {_note_of(match): match for match in matches if _note_of(match)}
    ordered_jev = [note for note in (result.get("order") or []) if note in by_note]
    selected = [note for note in (result.get("selected") or []) if note in by_note]
    if mode == "jev":
        sequence = ordered_jev + [note for note in by_note if note not in ordered_jev]
    else:
        sequence = list(by_note)
    pinned = list(dict.fromkeys(note for note in (sequence[:1] + ordered_jev[:1]) if note))
    kept = list(dict.fromkeys(pinned + selected))
    ordered = [by_note[note] for note in dict.fromkeys(sequence) if note in by_note]
    ordered += [match for match in matches if _note_of(match) not in sequence]
    for match in ordered:
        score = (result.get("scores") or {}).get(_note_of(match))
        if score:
            match["jev"] = score
        match["kept"] = _note_of(match) in kept
        match["pinned"] = _note_of(match) in pinned
    payload["matches"] = ordered
    payload["jev"] = {key: result.get(key) for key in
                      ("status", "screening", "selected", "answerable", "latency_ms",
                       "usage", "withheld", "dropped_injection")}
    payload["jev"]["order"] = mode
    payload["jev"]["kept"] = kept
    payload["jev"]["pinned"] = pinned
    gate = (result.get("screening") == "jev+local" and not selected
            and result.get("answerable") is not None
            and _number(result.get("answerable")) < GATE)
    payload["jev"]["gate"] = "closed" if gate else "open"
    if gate:
        payload["verdict"] = "no coverage"
        payload["coverage"] = round(_number(result.get("answerable")), 2)
        return payload, 3
    return payload, verdict_code
