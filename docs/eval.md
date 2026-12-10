# The eval

Sixteen questions over a ten-note fixture: eight the vault can answer, four it only touches,
four it cannot answer at all. Five of the sixteen are **held back** and never used to tune
anything. Run it yourself:

```bash
python3 tests/eval/run.py                  # the eleven tuning questions, three runs each
python3 tests/eval/heldback.py             # the five held back, and only those
python3 tests/eval/evidence.py             # how much of the question the passages quote
```

**False coverage: 0.00.** That is the number to read first: it counts how often the tool claims
the vault answers a question it does not, which is the one failure an agent cannot recover
from, because a false "covered" becomes a fabricated answer with a citation attached.

Every project in this neighbourhood publishes latency, or a recall figure on its own queries.
None publishes this one.

## Result, 0.3.0

```
11 questions · 3 runs each · 9 ms each
5 held back, skipped

  metric                median     min     max  spread
  false coverage          0.00    0.00    0.00    0.00
  recall@1                1.00    1.00    1.00    0.00
  recall@5                1.00    1.00    1.00    0.00
  answer precision        1.00    1.00    1.00    0.00
  abstention rate         1.00    1.00    1.00    0.00
  verdict accuracy        1.00    1.00    1.00    0.00

spread 0 on all 6 metrics over 3 runs: the engine returned the same value every time.
```

Held back, graded once and not used for anything else: **5 of 5 verdicts match their labels.**

## What those numbers mean, and what they do not

The labels were rewritten from the rule itself — the evidence a note has (name, alias, tag,
body), the score that evidence reaches, and the band that score falls in. So `verdict accuracy
1.00` measures that **the engine implements its own rule**, not that the rule is right. That is
a real property (it catches a scoring change that moves a verdict) and a weak one (it cannot
tell you the rule is too strict).

The honest reading of the six relabelled questions is the opposite of a victory: they moved
from `covered` to `partial` or `no coverage` because the fixture has no aliases and no registry,
so the words a person would use (`chunked`, `chose`, `iva`) never meet the words the fixture
uses (`chunk`, `postgres`, `vat`). The rule is strict by design, and this fixture shows the
price of that design more clearly than any claim could.

Every relabel is written out with its evidence in
[`labels-rationale.md`](../tests/eval/labels-rationale.md), including why those five were
held back and why the fragile rows stayed in the tuning set.

## The spread is zero, and that is a finding

Three runs per question, and every metric is identical across all three: the ranking is
lexical, the corpus is on local disk, and nothing in the path is random. So a future spread can
only come from a change that introduced nondeterminism — a model in the loop (`--rerank`), a
sampler, or a cache that returns a different answer the second time. The eval prints `spread 0`
explicitly rather than hiding the columns, because a value you never see is a value you never
check.

## The evidence metric: calibrated, and rejected

A hit list is not an answer, and list length is not a measure of evidence. The proxy was:

```
evidence_share = |terms of the question found in the quoted passages| / |terms of the question|
```

Only passage text counted, so a term living only in a note's title, alias or path scored zero —
the reader already had those, they are the reason the note ranked. On the fixture it read
mean 0.358, median 0.416 across the ten answered questions.

Then ten of those answers were judged blind — the metric hidden until each row was answered, so
the labels are a reading of the text and not of the number. Ten hand labels against the metric's
yes/no, at a threshold of 0.50:

| Question | metric | metric says | reader said |
|---|---|---|---|
| What does ADR 001 decide about Postgres? | 0.250 | no | **sí** |
| What chunk size should definitions use? | 0.750 | yes | **no** |
| How do we back up the database? | 0.667 | yes | **no** |
| How do we rotate the restic encryption key? | 0.500 | yes | **no** |
| How is the restic key rotated? | 0.667 | yes | **no** |
| How does the hiring loop work? | 0.333 | no | **sí** |
| How do interviewers give feedback in the hiring loop? | 0.400 | no | **sí** |

**Agreement: 3 of 10.** The metric was not close: it says yes to four answers the reader threw
out and no to three the reader kept, and the same value (0.750, 0.667, 0.500) lands on both
sides of the judgement. It measures lexical overlap, and overlap is not answerhood — a paragraph
about nightly snapshots matches the words of a question about rotating the key without saying
anything about rotation.

So it is **dropped**, not published with a caveat, exactly as the task required. `calibrate.py`
now exits 2 when agreement falls below 0.80 and prints `rejected`; the proxy code stays in
`tests/eval/evidence.py` as the record of what was tried, and `labels.md` keeps the ten human
labels. A future proxy has to pass the same gate before it earns a decimal point in this file.

Two things the rejected proxy did surface, which outlive it: two `partial` answers quote
**nothing** (Kafka partitioning, pothos) and one `covered` answer scores zero (cache incident) —
the verdict says an answer exists while the reader gets no quotable text. That is a product
defect independent of any metric.

## The numbers cannot drift quietly

`tests/eval/baseline.json` remembers the line, and `tests/eval/gate.py` fails when it moves the
wrong way:

```bash
python3 tests/eval/gate.py                      # exit 1 on any regression
python3 tests/eval/gate.py --accept --note "why" # record a better line, with the reason
```

A rise in false coverage or a fall in abstention is a regression even if recall improves: the
tool starting to answer things it should refuse is not progress. The gate also watches recall@1
and verdict accuracy. Raising the baseline needs `--accept` **and** a note, which is appended to
the changelog below — a line loosened in silence is the claim this gate exists to prevent.

## Baseline changelog

- 2026-12-10 — baseline set to false coverage 0.000, abstention 1.000, recall@1 1.000, verdict
  accuracy 1.000 on the eleven tuning questions: the first line recorded, after the citable rule
  and the relabelled fixture.

## On a real vault, with real labels

The fixture is a smoke test. `tests/eval/real_vault.py` scores a vault of any size against
labelled questions, from the repository:

```bash
python3 tests/eval/real_vault.py --vault ~/notes --labels labels.jsonl
python3 tests/eval/real_vault.py --vault ~/notes --suggest 20 > candidates.jsonl
```

One JSON object per line: `{"q": "...", "expect_path": "notes/rag.md", "answerable": true}`.
`answerable: false` marks a question the vault cannot answer, and only abstention is scored for
it — a claim there is a **false coverage**, the failure this tool exists to prevent.

It prints recall@1, recall@5, MRR over the answerable rows, false coverage and abstention over
the rest, and p50 latency; it exits `1` when recall or MRR fall below the gate (0.85 by default,
`--min-recall1`, `--min-mrr`), `2` when the labels are missing or malformed, `0` otherwise.
`--suggest` proposes one question per note from its title or first heading, and says on stderr
that every row must be confirmed by a person before it is used as a label: an unconfirmed
suggestion is a question the engine is being asked to grade itself on.

`tests/eval/real-labels.fixture.jsonl` is four rows against the fixture, so the harness can be
seen working without a vault of your own: recall@1 1.000, exit 0.

## A second lens, and the reason it is not adopted yet

The same questions can be asked of another search engine, which is the only way to know whether
this one is good or merely the only one measured. `tests/eval/lens.py` takes `--adapter`:

| Exit | Meaning |
|---|---|
| `0` | measured — including a real zero: the lens ran and found nothing |
| `2` | bad input: the vault or the labels cannot be read |
| `3` | unavailable: the binary is missing or exited non-zero, with the cause on stderr |
| `4` | unparseable: output that is neither JSON nor one path per line |

Measured here, on 2026-12-10: `--adapter obsidian-cli` → **exit 3**, cause
`obsidian-cli not found: obsidian-cli`. The tool is not installed on this machine, so the lens
has never produced a ranked result. That is the honest state: not a zero, not a rejection on
merit, and not an empty list that would read as "the vault knows nothing". Adopting or rejecting
the lens needs a machine where the binary exists; the harness and its contract do not.

## Is it the same engine as the one it came from?

`tests/compat.py` answers that with three doors over the same vault and the same question:

| Door | What it is |
|---|---|
| reference | the original implementation, run from its own repository layout, read-only |
| `chak ask` | the command the skill tells an agent to run |
| `chak_ask` | the tool a Hermes agent calls, through the plugin's `register()` |

A verdict that differs is a failure, and so is an error in either engine. Coverage is compared
inside a tolerance and the top-five notes are reported, because the two engines do not always
walk the same folders — that difference is the rules, and it is visible, not hidden.

```bash
python3 tests/compat.py --fixture --scripts ~/pkm/.claude/scripts   # a vault both read equally
python3 tests/compat.py --repo ~/pkm --config ~/.config/chakshu/config.md   # the real thing
```

The fixture mode is the strict one: same bytes, same registry, same questions, so any
disagreement is a defect in the port. The `--repo` mode reads the real vault in place, writes
nothing, and takes minutes; it is a manual run, not part of the suite.

Measured on 2026-12-10.

| Corpus | Verdicts | CLI vs plugin | Exit codes | Top note | Coverage |
|---|---|---|---|---|---|
| fixture, 5 questions | **5/5** | 5/5 | 5/5 | 5/5 | identical (0.17 / 0.67) |
| a 1,857-note vault, 11 questions | **11/11** | 11/11 | 11/11 | 11/11 | identical, two decimals, every question |

The real-vault run agreeing on coverage as well as the verdict is the strongest statement in
this file: the ported weights, registry boost, candidate routing and corpus ceiling reproduce
the original's arithmetic on a vault neither implementation was tuned on.

## What it does not prove

Sixteen questions on ten notes is a smoke test, not a benchmark. It catches regressions and
keeps the claim honest; it does not tell you how the tool behaves on a 5,000-note vault with
ambiguous titles. A bigger fixture is the next step, not a bigger claim.

The measurement that does say something about a real vault is the parity run in
`tests/parity.py`: the same questions, the same vault, this engine against the implementation
it was ported from, failing on any verdict that disagrees, and failing on an error in either
engine because a run that died says nothing about agreement.
