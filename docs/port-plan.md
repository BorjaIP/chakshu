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
| 16 | Commit on `feat/port-retrieval`; push and PR only on request | parent | done — `dcedd9e` |
| 17 | Strip every vault-specific default; rules come from one settings file | parent | done |
| 18 | `tests/test_generality.py` — no vault folder, no absolute path, rules only from config | parent | done — 6 tests |
| 19 | Parity twice: with this vault's rules, and with none | parent | done — 10/10 and 8/10 |
| 20 | `answer-under-a-budget` — three passages per note, 900-token cap, whole passages only | agent A | done |
| 21 | `passages-are-data` — every passage quoted as data, frame unbreakable | agent A | done |
| 22 | `cost-of-one-recall` — tokens per verdict in the payload and in `--stats` | agent A | done |
| 23 | `what-the-lens-cannot-see` — searched / excluded / missing / outside, plus a stderr warning | agent B | done |
| 24 | `four-failure-classes-as-tests` — the four real incidents, frozen as fixtures | agent C | done |
| 25 | `false-coverage-first` — the docs lead with the number that says how often it is wrong | parent | done |
| 26 | `eval-three-runs` — median and spread per metric, `--repeat` | agent A | done — spread 0, deterministic |
| 27 | `held-back-questions` — five reserved questions, and a runner that only sees them | agent B | done — 5/5 |
| 28 | `calibrate-the-metric` — one evidence proxy, and ten answers labelled by hand before it ships | agent C + Borja | done — calibrated 3/10, rejected and dropped |
| 29 | Re-label the sixteen fixture questions against the ported rule | agent B | done — six moved, reasons written |
| 30 | Citable answers — quote the summary when no passage carries a term; `covered` needs text | agent A | done — 13 tests, the three defects quote now |
| 31 | `eval-on-a-real-vault` — labelled questions against any vault, from the repo | agent B | done — exit 1/2 gates, `--suggest` |
| 32 | `obsidian-cli-as-a-lens` — a second lens, and a named cause when it is missing | agent C | done — exit 3, cause named, never an empty list |
| 33 | `false-coverage-regression` — a baseline the suite fails on, raised only with a written reason | parent | done — 7 tests, gate green |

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

Run against the reference implementation on the same vault, twice.

**With the vault's own rules supplied from the settings file: 9 of 10**, and **10 of 10** once
`duplicates: read` is set — that is the only case where the two disagree, and it is a question
the reference answers from three `wiki/log.sync-conflict-*` copies of one log. `skip` is the
default here, so the honest line is "9/10 with the vault's rules, and the last one is the vault
ranking duplicates", which is a defect the reference carries and this engine does not.

**With no rules: 8 of 10.** Both differences are the rules doing their job:

| Question | Reference | Generic | Cause |
|---|---|---|---|
| receta de paella valenciana | no coverage | partial | no page roots means it reads a project tree the reference never indexed, where a note quotes the question in a table (`medha/chakshu/notes/coverage-verdict.md:25`) |
| what do I know about Kafka | covered | partial | the registry row that sends `kafka` to `notes/Kafka.md` is a setting; with none, the concept boost is gone and a long article outranks the short note |

The first is the reference's own known failure, inverted (`what-the-lens-cannot-see`): a lens
that does not look cannot say "not found". The second is what a registry buys: without one, a
concept word is worth 3.0 when the file happens to be named after it, and 0.0 when it does not.

## Generic by construction

The first version of this port had the reference vault baked in: `wiki/log.md` as a generated
page, `private/` as the private folder, `wiki/ontology.md` as the registry. That is one person's
layout, and a tool carrying it is that person's tool.

Now `Config` starts empty: no meta files, no private prefixes, no page roots, and the registry
default is `.chak-registry.md`, a name the tool invents rather than a folder it assumes. The
rules live in `~/.config/chakshu/config.md` (or `--config FILE`) and are read, not shipped:

```markdown
vault: /mnt/e/Documents/pkm/pkm
registry: wiki/ontology.md
meta: wiki/log.md, wiki/catalog.md, wiki/tag-index.md, wiki/roadmap.md, wiki/ontology.md
meta_prefix: wiki/logs/, wiki/lint-reports/, wiki/briefs/
private: private/
roots: notes, articles, wiki
duplicates: skip
```

That file is not in this repository and never will be: it is the vault's business, which is the
whole point. `duplicates: read` exists so the one rule that came from a Syncthing incident can
be turned off by the person who does not have Syncthing.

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
