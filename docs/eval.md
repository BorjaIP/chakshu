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

## The evidence metric, not yet published

A hit list is not an answer, and list length is not a measure of evidence. `evidence.py`
computes one proxy:

```
evidence_share = |terms of the question found in the quoted passages| / |terms of the question|
```

Only passage text counts, so a term living only in a note's title, alias or path scores zero —
the reader already had those, they are the reason the note ranked at all. The competing proxy
(passage volume) was rejected: it measures how much text was quoted, not whether it answers,
and it gives `no coverage` a free zero.

On the fixture: **mean 0.358, median 0.416 over the 10 answered questions.** Two of them are
`partial` with **zero passages** (Kafka partitioning, pothos) and one is `covered` at 0.000
(the cache incident): the verdict says an answer exists while the reader gets nothing quotable.
Those are exactly the rows the sheet exists to argue with.

None of those numbers may be quoted as a metric until a human has labelled ten answers.
`tests/eval/labels.md` holds the ten, and `calibrate.py` refuses to run below ten fills:

```
not calibrated: 0/10 labelled
```

That is the state it ships in, on purpose.

## What it does not prove

Sixteen questions on ten notes is a smoke test, not a benchmark. It catches regressions and
keeps the claim honest; it does not tell you how the tool behaves on a 5,000-note vault with
ambiguous titles. A bigger fixture is the next step, not a bigger claim.

The measurement that does say something about a real vault is the parity run in
`tests/parity.py`: the same questions, the same vault, this engine against the implementation
it was ported from, failing on any verdict that disagrees, and failing on an error in either
engine because a run that died says nothing about agreement.
