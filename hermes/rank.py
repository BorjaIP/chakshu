"""Ranking: lexical evidence, the registry's opinion, and fusion without scale tuning.

Three signals rank the same corpus independently — BM25 over sections, the concept registry,
and a title/alias match — and reciprocal rank fusion merges them. Fusing by rank rather than
by score means no threshold has to be calibrated between three scorers that were never on the
same scale, which is the whole reason the fusion step exists.

Only the fusion's candidates are scored by hand: tokenising every body costs about half a
second per question, and a note in no candidate list can neither reach the answer nor raise
the coverage ceiling.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import index as index_mod
import registry as registry_mod
from text import norm, tokenize
from vault import is_meta, summary_of

CANDIDATE_LIMIT = 100
RRF_K = 60


def reciprocal_rank_fusion(rankings, k=RRF_K):
    """Fuse independently ranked path lists without score-scale tuning."""
    fused = {}
    for ranking in rankings:
        seen = set()
        for rank, item in enumerate(ranking, 1):
            if item in seen:
                continue
            seen.add(item)
            fused[item] = fused.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(fused.items(), key=lambda row: (-row[1], row[0]))


def score(pages, terms, boost, config, only=None):
    """Per page: weighted hits. Title, alias and tag count more than a body mention."""
    scored = []
    for page in pages:
        rel = page.rel
        if only is not None and rel not in only:
            continue
        stem = Path(rel).with_suffix("").as_posix()
        title_terms = Counter(tokenize(page.name))
        alias_terms = [Counter(tokenize(alias)) for alias in page.aliases]
        tags = {norm(tag) for tag in page.tags}
        summary_terms = Counter(tokenize(summary_of(page, 400)))
        body_terms = Counter(tokenize(page.body))
        total, matched = 0.0, []
        for term in terms:
            weight = 0.0
            if title_terms.get(term):
                weight = 3.0
            elif any(alias.get(term) for alias in alias_terms):
                weight = 2.5
            elif any(term == tag for tag in tags):
                weight = 2.0
            if weight == 0 and summary_terms.get(term):
                weight = 1.0
            elif weight == 0:
                count = body_terms.get(term, 0)
                if count:
                    weight = 0.5 + min(count, 6) * 0.15
            if weight:
                total += weight
                matched.append(term)
        extra = boost.get(stem, 0) + boost.get(rel, 0)
        if extra:
            total += extra
            matched.append("registry")
        if total:
            scored.append((total, rel, sorted(set(matched)), extra > 0))
    scored = [row for row in scored if not is_meta(row[1], config)]
    scored.sort(key=lambda row: (-row[0], row[1]))
    return scored


def title_alias_ranking(query, pages, concepts=None, concept_hits=None):
    """Rank pages by normalized title and alias terms, as an independent signal."""
    query_terms = set(tokenize(query))
    ranked = []
    for page in pages:
        title_terms = set(tokenize(page.name))
        alias_terms = {term for alias in page.aliases for term in tokenize(alias)}
        weight = len(query_terms & title_terms) * 3.0 + len(query_terms & alias_terms) * 2.5
        if weight:
            ranked.append((weight, page.rel))
    ranked.sort(key=lambda row: (-row[0], row[1]))
    paths = [rel for _weight, rel in ranked]
    if concepts:
        if concept_hits is None:
            concept_hits, _boosts = registry_mod.expand(query, concepts, pages)
        hit_set = set(concept_hits)
        owner_paths = []
        for concept in concepts:
            if concept["concept"] in hit_set and concept.get("owner"):
                owner = Path(concept["owner"]).with_suffix("").as_posix()
                owner_paths.extend(page.rel for page in pages
                                   if Path(page.rel).with_suffix("").as_posix() == owner)
        paths = list(dict.fromkeys(owner_paths + paths))
    return paths


def route(query, pages, concepts, terms, boost, config, roots=None, concept_hits=None):
    """Rank with RRF over BM25, registry and title/alias; score only their candidates.

    Returns `(routed, legacy_scores, snippets, fresh)`. When the index no longer matches the
    store, the whole corpus is scored instead: a stale index must never decide an answer.
    """
    if roots:
        legacy = score(pages, terms, boost, config)
        return legacy, legacy, {}, False

    index_dir = Path(config.root) / config.index_dir
    source_hashes = {page.rel: page.source_hash for page in pages if not is_meta(page.rel, config)}
    if not index_mod.index_is_fresh(index_dir, source_hashes):
        legacy = score(pages, terms, boost, config)
        return legacy, legacy, {}, False

    _direct_hits, direct_boosts = registry_mod.expand(query, concepts)
    sections = index_mod.search_index(query, index_dir, limit=1000)
    bm25_paths, snippets = [], {}
    for section in sections:
        rel = section["path"]
        snippets.setdefault(rel, section.get("snippet", ""))
        if not is_meta(rel, config) and rel not in bm25_paths:
            bm25_paths.append(rel)

    registry_rows = []
    for page in pages:
        stem = Path(page.rel).with_suffix("").as_posix()
        weight = direct_boosts.get(stem, 0.0) + direct_boosts.get(page.rel, 0.0)
        if weight:
            registry_rows.append((weight, page.rel))
    registry_rows.sort(key=lambda row: (-row[0], row[1]))
    registry_paths = [rel for _weight, rel in registry_rows]
    title_paths = title_alias_ranking(query, pages, concepts, concept_hits=concept_hits)

    candidates = set(title_paths[:CANDIDATE_LIMIT]) | set(registry_paths)
    candidates.update(bm25_paths[:CANDIDATE_LIMIT])
    legacy_scores = score(pages, terms, boost, config, only=candidates)

    fused = reciprocal_rank_fusion([bm25_paths, registry_paths, title_paths])
    if not fused:
        return legacy_scores, legacy_scores, snippets, True
    legacy = {row[1]: row for row in legacy_scores}
    registry_set = set(registry_paths)
    routed = []
    for rel, fused_score in fused:
        prior = legacy.get(rel)
        matched = prior[2] if prior else (["registry"] if rel in registry_set else ["bm25"])
        via_registry = rel in registry_set or bool(prior and prior[3])
        routed.append((fused_score, rel, matched, via_registry))
    return routed, legacy_scores, snippets, True
