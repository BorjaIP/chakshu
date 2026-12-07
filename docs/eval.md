# The eval

Sixteen questions over a ten-note fixture: eight the vault can answer, four it only touches,
four it cannot answer at all. Run it yourself:

```bash
python3 tests/eval/run.py
```

Nobody in this space publishes this number. Every project in the neighbourhood reports
latency, or a recall figure on its own queries; none reports **how often it claims the vault
answers something it does not**. That is the only number that matters for an agent, because
a false "covered" becomes a fabricated answer.

## Result, 0.2.0

```
16 questions · 1 ms each

  recall@1              0.88
  recall@5              0.88
  answer precision      0.88   (a 'covered' that is true)
  abstention rate       0.88   (questions the vault cannot answer, not claimed)
  verdict accuracy      0.75   (three classes, exact)
  false coverage        0.12   (lower is better)
```

## The four disagreements, in full

| Question | Said | Wanted | Why |
|---|---|---|---|
| Why did we choose Postgres? | partial | covered | `choose` and `chose` share no five-character prefix; no stemmer, so the verb is unmatched |
| What is our Kafka partitioning strategy for tenants? | none | partial | `partitioning` matches `partitions`, but 1 of 5 terms is under the partial band |
| How do we rotate the restic encryption key? | **covered** | partial | the note contains rotate, restic, encryption and key — and does not explain rotation. Lexical coverage cannot tell *mentions the words* from *answers the question* |
| When should I fertilise the pothos in winter? | none | partial | 1 of 3 terms, just under the band |

The third one is the honest limit of the whole approach, and it is why the verdict is three
values instead of two: `partial` is the room where a lexical tool admits doubt.

## What the eval forced, and what it did not

- **Four auxiliary verbs left the stopword list** (`did`, `should`, `would`, `could` were
  being counted as content). "Why did we choose Postgres?" moved from `none` to `partial`
  because a filler verb was diluting the question.
- **`partial` did not change the false-coverage rate.** With two values it would still be
  0.12: the middle band was never claimed as covered. What it changes is what the agent
  *says* — "related notes, but none answers this" instead of "I have nothing" — and that is a
  difference in honesty, not in arithmetic. Measured, not assumed.

## What it does not prove

Sixteen questions on ten notes is a smoke test, not a benchmark. It catches regressions and
it keeps the claim honest; it does not tell you how the tool behaves on a 5,000-note vault
with ambiguous titles. A bigger fixture is the next step, not a bigger claim.
