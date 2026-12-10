# Ten answers, judged by a person

This sheet is the only thing between the evidence metric and the README. The metric is a proxy:
it counts how much of a question the quoted text repeats. Whether that is evidence or noise is
a judgement, so it needs a human — and the human judges blind, because a number on the screen
is an anchor.

For each of the ten questions: read the quoted text and answer one thing —

> **¿Con este texto podrías contestar a la pregunta?**

`sí` when the quote actually carries the answer, `no` when it does not (irrelevant, too thin,
or the right note quoted at the wrong place). Do not judge style, length or the verdict: only
whether the quote answers the question.

Easiest path:

```bash
python3 tests/eval/sheet.py --open /mnt/c/Users/borja/Downloads/chak-labels.html
```

That renders the ten with their quotes and two buttons each, keeps the metric hidden until the
row is answered, and emits this table already filled.

When all ten cells hold `sí` or `no`, run `python3 tests/eval/calibrate.py`. Below ten it prints
`not calibrated: N/10 labelled` and exits non-zero, so no mean can be quoted before this is done.

| # | question | metric | hand (sí or no) |
|---|---|---|---|
| 1 | What is the Medha ledger for? | 0.500 | |
| 2 | What does ADR 001 decide about Postgres? | 0.250 | |
| 3 | How should documents be chunked before embedding? | 0.750 | |
| 4 | What chunk size should definitions use? | 0.750 | |
| 5 | How do we back up the database? | 0.667 | |
| 6 | How do we rotate the restic encryption key? | 0.500 | |
| 7 | How is the restic key rotated? | 0.667 | |
| 8 | How does the hiring loop work? | 0.333 | |
| 9 | How do interviewers give feedback in the hiring loop? | 0.400 | |
| 10 | Que tipo de IVA aplica a los servicios? | 0.500 | |
