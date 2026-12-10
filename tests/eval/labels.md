# Ten answers, labelled by hand

The evidence metric measures how much of a question the returned passages quote, and a proxy
is not a fact until a person has looked at it. These ten answers are that look. Run
`python3 tests/eval/evidence.py --labels` to print the ten questions with their metric value,
read each answer with `python3 hermes/recall.py ask "<question>" --root tests/eval/vault`, then
write `yes` or `no` in the last column: `yes` when the quoted passages carried evidence the
reader did not already have from the hit list, `no` when they did not. Do not fill them by
guessing what the metric would say — the whole point of the exercise is to find where the
metric and you disagree. Once all ten cells hold `yes` or `no`, run
`python3 tests/eval/calibrate.py`: with fewer than ten it prints `not calibrated: N/10
labelled` and exits non-zero, so no mean can be quoted before this sheet is finished.

The ten are drawn from the tuning questions only. None of them is held back: the held-back set
exists to catch drift in the published eval, and calibrating the metric on it would spend it.

| # | question | verdict | metric | hand (yes or no) |
|---|---|---|---|---|
| 1 | How should documents be chunked before embedding? | partial | 0.750 | fill |
| 2 | How do we back up the database? | partial | 0.667 | fill |
| 3 | How does the hiring loop work? | covered | 0.333 | fill |
| 4 | Que tipo de IVA aplica a los servicios? | partial | 0.500 | fill |
| 5 | What is our Kafka partitioning strategy for tenants? | partial | 0.000 | fill |
| 6 | How do we rotate the restic encryption key? | partial | 0.500 | fill |
| 7 | Why did we choose Postgres? | no coverage | 0.000 | fill |
| 8 | How do we tune Postgres replication lag? | no coverage | 0.000 | fill |
| 9 | How many vacation days do new joiners get? | no coverage | 0.000 | fill |
| 10 | How do I renew Kubernetes ingress certificates? | no coverage | 0.000 | fill |
