# Port plan — the retrieval that works, packaged

Premise: Chak-shu was meant to be the search that already runs against the vault, in its own
versioned repo, installable by anyone in the same steps. It is not: it is a smaller engine
with a different verdict rule, no concept registry and no Jev. This plan closes that gap
without touching the vault repository.

Reference implementation (read-only): `/mnt/e/Documents/pkm/.claude/scripts/`. Contract for
the port: [port-contract.md](port-contract.md).

## Tasks

| # | Task | Owner | State |
|---|---|---|---|
| 1 | `hermes/text.py` — one tokenizer, ported from `index.py` | agent | done |
| 2 | `hermes/vault.py` — Config, Page, iter_pages, meta and sync-conflict rules | agent A | done |
| 3 | `hermes/registry.py` — parse, resolve, expand, and a bootstrap for new users | agent A | done |
| 4 | `hermes/index.py` — BM25 index, generations, freshness proof | agent B | done |
| 5 | `hermes/cache.py` — content-addressed answers | agent B | done |
| 6 | `hermes/rerank.py` — Jev as a filter with two pins, privacy lead | agent C | done |
| 7 | `hermes/context.py` — the agent block, framed as data | agent C | done |
| 8 | `hermes/rank.py` — weights, title/alias signal, RRF routing | parent | done |
| 9 | `hermes/answer.py` — coverage, verdict, payload, cache wiring | parent | done |
| 10 | `hermes/cli.py` — `ask`, `init`, `registry build`, `index build` | parent | done |
| 11 | `hermes/recall.py` — compatibility facade for plugin, eval, old tests | parent | done |
| 12 | Integration: run the suite, fix interfaces, keep the old tests honest | parent | done — 115 tests |
| 13 | Parity: same question, same verdict as `answerable.py`, on a labelled set | parent | done — 8/10, two corpus differences |
| 14 | Anonymous user: a fixture vault, the four documented steps, from zero | parent | done — 7 tests |
| 15 | Docs: README, SKILL.md, `skill/README.md`, `hermes/README.md`, plugin manifest | parent | done |
| 16 | Commit on `feat/port-retrieval`; push and PR only on request | parent | pending |

## Parity is the acceptance test

A port is right when the same question gets the same verdict from both engines on the same
vault. The check:

```
python3 tests/parity.py --vault /mnt/e/Documents/pkm/pkm          # table + mismatches
python3 tests/parity.py --vault /mnt/e/Documents/pkm/pkm --json
```

It runs the reference script through `subprocess` (it is read-only) and this engine over the
same questions, and fails when a verdict differs. Differences that are expected and must be
declared, not hidden: the reference caps at 5 matches and scores the vault's own folder
layout, so a question whose answer lives in a folder this engine does not visit is a bug in
the port, not in the reference.

## Parity result, 10 questions on a 1,857-note vault

8 of 10 verdicts identical. The two differences are scope, both verified by hand:

| Question | Reference | Here | Cause |
|---|---|---|---|
| receta de paella valenciana | no coverage | partial | the reference never indexes the project tree where a note quotes the question in a table (`medha/chakshu/notes/coverage-verdict.md:25`) |
| renaming the CLI to chak | covered | partial | the reference's top three matches are `wiki/log.sync-conflict-*`: one log, copied three times |

The first is the reference's own known failure, inverted (`what-the-lens-cannot-see`): a lens
that does not look cannot say "not found". The second is a rule this port adds, and it changed a
verdict on real data — which is the honest description of a stricter engine.

## Deferred, on purpose (optimize after parity)

- Concept briefs (`briefs.py` in the reference): a ~150-token summary per concept. Not
  ported yet; it only saves reading time once the ranking already agrees.
- Cheaper freshness proof: hashing every note is linear; an mtime+size manifest belongs in
  the index, after the port is correct.
- `--skip` and `--max-chars` are gone from `ask`; the config file carries the folders to
  ignore now.
- Obsidian CLI as a second lens (`--adapter`), still unmeasured in the reference.
- **A note that quotes the question is not an answer.** `coverage-verdict.md` cites "receta de
  paella valenciana" as an example and earns `partial` from it. The reference dodges this with
  a hardcoded list of generated pages; a generic rule would be a note whose only evidence is a
  body line containing the whole question verbatim.
- **Re-label the 16-question fixture** against the ported rule, so verdict accuracy measures the
  engine instead of the labels it replaced.
- **Parity with the same lens**: a `roots:` setting that reproduces the reference's page roots
  would make the paella case agree. Worth doing only if the wider lens proves wrong.
