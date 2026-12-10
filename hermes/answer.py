"""The answer as data: coverage, verdict, the notes that justify it, and what it cost.

Coverage is not a relevance score with a nicer name. It is the question "does one note hold
enough of this question to be cited as the answer", computed from title, alias and registry
evidence, so a body mention alone can never produce `covered`. The verdict, not the prompt,
decides whether the agent may answer at all.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import cache as cache_mod
import passages as passages_mod
import rank
import registry as registry_mod
import rerank as rerank_mod
import vault as vault_mod
from text import terms as question_terms, tokenize

SNIPPET_CHARS = 240
COVERED_AT = 0.6
PARTIAL_AT = 0.3
FULL_EVIDENCE = 6.0
NO_QUOTE = "the best note has no quotable text"
EXIT = {"covered": 0, "partial": 2, "no coverage": 3}


def estimate_tokens(text):
    """Rough but stable: four characters per token, the usual English and Spanish ratio."""
    return passages_mod.estimate_tokens(text)


def citable(payload):
    """Hold a verdict to what it can quote: `covered` without text is a pointer, not an answer.

    A `covered` answer means one note holds the question, and a reader holding nothing citable
    has been handed a claim with no evidence. When the best note ends up with no passage — a
    note that is only a heading and a fence, or a cached answer whose passages were trimmed
    away — the verdict drops to `partial`, the band that means "related, no answer", and the
    payload carries the reason so nothing has to be inferred from an empty list.
    """
    if str(payload.get("verdict") or "") != "covered":
        return payload
    matches = [match for match in (payload.get("matches") or []) if isinstance(match, dict)]
    if matches and (matches[0].get("passages") or []):
        return payload
    payload["verdict"] = "partial"
    payload["verdict_adjusted"] = NO_QUOTE
    return payload


def retrim(payload, budget=None):
    """Hold an answer of any age to today's cap: whole passages only, dropped from the end."""
    cap = int(budget or passages_mod.budget_tokens())
    matches = [match for match in (payload.get("matches") or []) if isinstance(match, dict)]
    cost = payload.get("cost") if isinstance(payload.get("cost"), dict) else {}
    groups = [(match.get("note"), match.get("passages") or []) for match in matches]
    kept, spent = passages_mod.under_budget(groups, budget=cap)
    for match in matches:
        quoted = kept.get(match.get("note")) or []
        match["passages"] = quoted
        match["quoted"] = bool(quoted)
        if quoted:
            match["snippet"] = quoted[0]["text"]
            match["tokens"] = estimate_tokens(quoted[0]["text"])
    payload["cost"] = {
        "matched_sections": int(cost.get("matched_sections") or 0),
        "estimated_tokens": sum(int(match.get("tokens") or 0) for match in matches),
        "passage_tokens": spent,
        "budget_tokens": cap,
    }
    return citable(payload)


def registry_hash(root, config):
    """Content hash of the concept registry: routing depends on it, so caching does too."""
    try:
        return hashlib.sha256((Path(root) / config.registry).read_bytes()).hexdigest()
    except OSError:
        return ""


def json_matches(routed, legacy_scores, snippets, quoted=None):
    """One row per match: score, matched terms, its passages, and a compatible lead.

    `snippet` stays the first passage's text so the compatibility facade keeps reading the
    same key; `passages` is the quotable evidence the answer is actually built from, and
    `quoted` says without opening the list whether this note contributed any text at all.
    """
    legacy = {row[1]: row[0] for row in legacy_scores}
    snippets = snippets or {}
    quoted = quoted or {}
    rows = []
    for fused, rel, matched, _via_registry in routed:
        passages = quoted.get(rel) or []
        snippet = passages[0]["text"] if passages else (snippets.get(rel) or "")[:SNIPPET_CHARS]
        rows.append({
            "note": rel,
            "score": round(legacy.get(rel, 0.0), 2),
            "rrf": round(fused, 6),
            "terms": matched,
            "snippet": snippet,
            "tokens": estimate_tokens(snippet),
            "passages": passages,
            "quoted": bool(passages),
        })
    return rows


def verdict_for(coverage, covered_at=COVERED_AT, partial_at=PARTIAL_AT):
    if coverage >= covered_at:
        return "covered"
    return "partial" if coverage >= partial_at else "no coverage"


def common_filter(pages, terms, config, min_notes=5):
    """A word every note carries cannot decide which note answers: it is not evidence.

    A vault full of transcripts has 'dos' and 'sola' in every file; scoring those as if they
    were topic words is how a question with no answer reached `partial`. A term is dropped
    when it appears in at least five notes and in `common_share` of the corpus (0.7 by
    default), and dropping it can only make the verdict stricter.
    """
    if not terms or len(pages) < min_notes:
        return terms
    share = float(getattr(config, "common_share", 0.7))
    token_sets = []
    for page in pages:
        haystack = page.name + " " + " ".join(page.aliases) + " " + page.body
        token_sets.append(set(tokenize(haystack)))
    ceiling = share * len(pages)
    kept = [term for term in terms
            if sum(1 for found in token_sets if term in found) < max(min_notes, ceiling)]
    return kept


def quotations(pages, routed, verdict, budget=None):
    """The passages this answer may quote: three per note at most, the cap kept whole.

    A note matched by its file name, an alias or a registry row carries no matched term in its
    prose, so it yields no passage; the summary stands in, because a verdict that says an
    answer exists has to hand the reader text to read. A `no coverage` verdict quotes nothing:
    the store does not hold an answer, so a passage offered as one would be the false
    confidence the verdict exists to prevent.
    """
    if verdict == "no coverage":
        return {}, 0
    by_rel = {page.rel: page for page in pages}
    groups = []
    for _fused, rel, matched, _via_registry in routed:
        page = by_rel.get(rel)
        found = passages_mod.note_passages(page, matched)
        if not found:
            summary = passages_mod.summary_passage(page, terms=matched)
            found = [summary] if summary else []
        groups.append((rel, found))
    return passages_mod.under_budget(groups, budget=budget)


def solve(root, config, query, roots=None, rerank_passages=False, min_coverage=COVERED_AT,
          limit=5):
    """The whole answer as data: verdict, concepts, capped passages and what they cost."""
    config = config or vault_mod.load_config(root)
    root = Path(root) if root else config.root
    terms = question_terms(query)
    if not terms:
        return {"query": query, "coverage": 0.0, "verdict": "no coverage", "concepts": [],
                "matches": [], "index": {"fresh": False},
                "cost": {"matched_sections": 0, "estimated_tokens": 0,
                         "passage_tokens": 0,
                         "budget_tokens": passages_mod.budget_tokens()}}, 3

    concepts = registry_mod.load_registry(root, config)
    pages = vault_mod.iter_pages(root, config, roots=roots) + vault_mod.iter_private(root, config)
    common = set(terms) - set(common_filter(pages, terms, config))
    hits, boost = registry_mod.expand(query, concepts, pages)
    scored, legacy_scores, snippets, fresh = rank.route(query, pages, concepts, terms, boost,
                                                        config, roots=roots, concept_hits=hits)
    evidence = legacy_scores
    if common:
        filtered = [term for term in terms if term not in common]
        if not filtered:
            evidence = []
        else:
            _routed, evidence, _leads, _fresh = rank.route(
                query, pages, concepts, filtered, boost, config, roots=roots, concept_hits=hits)
    best = max((row[0] for row in evidence), default=0.0)
    coverage = min(1.0, best / FULL_EVIDENCE)
    verdict = verdict_for(coverage, covered_at=min_coverage)
    routed = scored[:limit]
    quoted, passage_cost = quotations(pages, routed, verdict,
                                      budget=passages_mod.budget_tokens())
    matches = json_matches(routed, legacy_scores, snippets, quoted)
    payload = {
        "query": query,
        "coverage": round(coverage, 2),
        "verdict": verdict,
        "concepts": hits,
        "matches": matches,
        "index": {"fresh": fresh},
        "lens": vault_mod.lens_report(root, config, roots=roots),
        "cost": {"matched_sections": len(scored),
                 "estimated_tokens": sum(match["tokens"] for match in matches),
                 "passage_tokens": passage_cost,
                 "budget_tokens": passages_mod.budget_tokens()},
    }
    code = EXIT[verdict]
    if rerank_passages:
        payload, code = rerank_mod.apply_rerank(payload, code, rerank_mod.jev_rerank(
            query, matches, root, rerank_mod.settings_from_env(),
            private_prefixes=config.private_prefixes))
    payload = citable(payload)
    return payload, EXIT.get(str(payload.get("verdict") or "no coverage"), code)


def cache_dir(root, config):
    return Path(root) / config.index_dir / "cache"


def cached_solve(root, config, query, roots=None, rerank_passages=False,
                 min_coverage=COVERED_AT, limit=5, use_cache=True):
    """Serve from the content-addressed cache when every note it cited is unchanged."""
    config = config or vault_mod.load_config(root)
    root = Path(root) if root else config.root
    directory = cache_dir(root, config)
    scope = {"registry": registry_hash(root, config)}
    entry = None
    if use_cache and not rerank_passages and roots is None:
        entry = cache_mod.read_entry(query, scope, directory=directory)
    if entry and cache_mod.entry_is_current(entry, root):
        payload = retrim(entry.get("answer") or {})
        payload["cached"] = True
        return payload, EXIT.get(str(payload.get("verdict") or "no coverage"), 3)
    payload, code = solve(root, config, query, roots=roots, rerank_passages=rerank_passages,
                          min_coverage=min_coverage, limit=limit)
    if use_cache and not rerank_passages and roots is None:
        cited = {match["note"]: cache_mod.content_hash(root / match["note"])
                 for match in payload["matches"]}
        try:
            cache_mod.write_cached(query, scope, payload, directory=directory, cited=cited)
        except OSError:
            pass
    return payload, code


def as_json(payload):
    return json.dumps(payload, ensure_ascii=False, indent=1)
