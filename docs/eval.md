# The eval

Sixteen questions over a ten-note fixture: eight the vault can answer, four it only touches,
four it cannot answer at all. Run it yourself:

```bash
python3 tests/eval/run.py
```

**False coverage: 0.00** on the sixteen questions below, measured on a ten-note fixture. That is
the number to read first: it counts how often the tool claims the vault answers a question it
does not, which is the one failure an agent cannot recover from, because a false "covered"
becomes a fabricated answer with a citation attached.

Every project in this neighbourhood publishes latency, or a recall figure on its own queries.
None publishes this one.

## Result, 0.3.0

```
16 questions · 7 ms each

  false coverage        0.00   (lower is better — lead with this one)
  recall@1              0.88
  recall@5              0.88
  answer precision      1.00   (a 'covered' that is true)
  abstention rate       1.00   (questions the vault cannot answer, not claimed)
  verdict accuracy      0.62   (three classes, exact)
```

The port bought what it was supposed to buy: **false coverage 0.12 → 0.00**, and answer
precision and abstention both at 1.00. The verdict rule it replaced was permissive enough to
call a body mention an answer; the one it now shares with the reference is not.

What it cost is visible in verdict accuracy, 0.75 → 0.62, and the cause is the fixture, not
the ranking: these sixteen labels were written against the old rule ("the share of the
question's terms that one note holds"), which counted body hits where the ported rule does not.
Under the reference's rule, "the note mentions the words" is not "the note answers", and those
labels are wrong. Re-labelling them is a task, not a number to be tuned away.

## The six disagreements, in full

| Question | Said | Wanted | Best | Terms that matched |
|---|---|---|---|---|
| How should documents be chunked before embedding? | partial | covered | 0.50 | `before`, `document`, `embedd` — **not** `chunked` |
| What is the Kafka retention policy? | partial | covered | 0.44 | `kafka`, `retention` |
| How do we back up the database? | partial | covered | 0.44 | `database`, `up` |
| Why did we choose Postgres? | no coverage | covered | 0.17 | `postgr` |
| Qué tipo de IVA aplica a los servicios? | partial | covered | 0.44 | `iva`, `servicio`, `tipo` |
| How do we tune Postgres replication lag? | no coverage | partial | 0.17 | `postgr` |

Two causes, both readable in that column:

- The stemmer is deliberately small. `chunked` is not reduced to `chunk` (the suffix list
  strips `-ing`, `-ado`, `-ando`, `-es`, `-s`, not `-ed`), so the first question scores on its
  generic words and never touches the note about chunking. Same shape for `choose` / `chose`.
- Two questions match only `postgr`, in the body, which is 1.0 out of the 3.6 the band wants.
  The fix for both is a certified registry row (`postgres` → the ADR), which this fixture
  never had: `chak registry build` was not run on it, and the reference vault that carries the
  hand-certified registry is where these questions come from.

## What it does not prove

Sixteen questions on ten notes is a smoke test, not a benchmark. It catches regressions and
keeps the claim honest; it does not tell you how the tool behaves on a 5,000-note vault with
ambiguous titles. A bigger fixture is the next step, not a bigger claim.

The measurement that does say something about a real vault is the parity run in
`tests/parity.py`: the same questions, the same vault, this engine against the implementation
it was ported from, failing on any verdict that disagrees.
