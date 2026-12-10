# Why each question carries the label it does

The labels are not a description of what the fixture talks about. They are the verdict the
ported rule must return for this question against this fixture, computed from
`docs/coverage.md`:

- a term contributes **once**, at the strongest place it appears: file name 3.0, alias 2.5,
  tag 2.0, summary (TL;DR or first paragraph) 1.0, body `0.5 + 0.15 × min(count, 6)`;
- `coverage = min(1.0, best / 6.0)`, `covered` at 0.6, `partial` at 0.3.

Two facts about the fixture decide most of the surprises below:

1. **There are no aliases anywhere.** None of the ten notes has an `aliases:` key, and there
   is no `.chak-registry.md` in `tests/eval/vault/`. The alias weight (2.5) and the registry
   boost (4.0–5.0) are therefore unavailable for every question, and that cannot be fixed
   without changing the fixture, which is out of scope here.
2. **The "file name" is the file stem, not the frontmatter title.** `vault.Page.name` is
   `path.stem`, so `infra/kafka-retention.md` offers the single token `kafka-retention` (the
   tokenizer keeps hyphens inside a word) and `decisions/adr-001-postgres.md` offers
   `adr-001-postgres`. Neither ever yields `kafka`, `retention` or `postgres` as a name hit,
   and a frontmatter `title:` is never scored. So the rule cannot see the titles a human
   reads.

Where a label is `partial` or `no coverage` because of those two facts, the entry says so
instead of pretending the fixture supplies evidence it does not have.

`path` is filled only where a note reaches `covered` and is therefore the note the answer may
be cited from. `partial` means "related notes, no answer" and `no coverage` means "the store
does not touch it"; in both cases there is no answering note to name, so `path` is `null`.

## The sixteen, one by one

### 1. "How should documents be chunked before embedding?" — `partial`, `path: null`

Terms: `document`, `chunked`, `before`, `embedd`.
The note that answers is `rag/chunking.md` (title "Chunking strategies", tag `rag`,
`retrieval`). The shared stemmer is asymmetric here: `chunking` becomes `chunk`, but
`chunked` keeps its `-ed` because the stemmer only strips `-ing` and the Spanish endings. So
the file name (`chunking` → `chunk`) does **not** match the question's `chunked`, and neither
does the body's "Chunk size". Title evidence is lost to the stemmer, not granted then
withheld.
Evidence that does land: `document`, `before`, `embedd`, each once in the summary, 1.0 each
= **3.00 → 0.50 → partial**. No alias exists to lift it, and the body adds nothing the
summary already scored.

### 2. "Does reranking improve retrieval quality?" — `covered`, `path: rag/reranking.md`

Terms: `rerank`, `improve`, `retrieval`, `quality`. The file name `reranking` stems to
`rerank`, the same term as the question's `reranking`.
`rerank` name 3.0 + `retrieval` tag 2.0 + `quality` summary 1.0 = **6.00 → 1.00 → covered**.
`improve` is absent, and it does not need to be: three independent places carry the question.

### 3. "What is the Kafka retention policy?" — `partial`, `path: null`

Terms: `kafka`, `retention`, `policy`. The answering note is `infra/kafka-retention.md`, and
it says "Topics keep seven days by default".
The file name is one hyphenated token, so neither `kafka` nor `retention` earns name weight.
`kafka` tag 2.0 + `retention` body once (0.5 + 0.15 = 0.65) = **2.65 → 0.44 → partial**.
`policy` is absent. The note answers, the rule cannot cite it as the answer: the frontmatter
title "Kafka retention and compaction" is not evidence under the ported rule.

### 4. "How do we back up the database?" — `partial`, `path: null`

Terms: `back`, `up`, `database`.
`infra/backups.md` is the note that answers, and it scores **zero**: the name `backups` stems
to `backup` (not `back`), and the body never says "back up" — it says "pushes an incremental
snapshot". So the highest note under the rule is `decisions/adr-001-postgres.md`:
`database` tag 2.0 + `up` in the body once (0.65) = **2.65 → 0.44 → partial**.
A partial whose best note is only related to one word of the question is still the honest
label: 2.65 clears the 0.3 band and is nowhere near 0.6, and no note holds the question. The
fixture cannot supply title or alias evidence for "back up".

### 5. "Why did we choose Postgres?" — `no coverage`, `path: null`

Terms: `choose`, `postgr`. `decisions/adr-001-postgres.md` answers this in prose: "We chose
Postgres because the queries are relational…".
But `choose` and `chose` do not stem to the same term, `postgres` is inside the single
hyphenated name token `adr-001-postgres`, and the only hit available is `postgr` twice in the
summary = 1.0 (the summary weight is flat, not per mention). **1.00 → 0.17 → no coverage.**
The fixture cannot supply name or alias evidence for "postgres"; labelling this `covered`
would be labelling what the engine ought to do, not what it does. This is the strictness the
docs name: an answer that lives only in the body is not citable.

### 6. "What happened in the cache incident?" — `covered`, `path: ops/incidents/2026-03-cache.md`

Terms: `happened`, `cache`, `incident`. Two tags, both exact: `cache` 2.0 + `incident` 2.0
= **4.00 → 0.67 → covered**. `happened` is absent; nothing else is needed.

### 7. "How does the hiring loop work?" — `covered`, `path: people/hiring.md`

Terms: `hiring`, `loop`, `work`. `hiring` name 3.0 + `loop` body twice (0.5 + 0.30 = 0.80)
= **3.80 → 0.63 → covered**. `work` is absent. The margin is real but thin: the band starts
at 3.6 and this note clears it by 0.2.

### 8. "Que tipo de IVA aplica a los servicios?" — `partial`, `path: null`

Terms: `tipo`, `iva`, `aplica`, `servicio`. The answering note is `finance/vat.md`, whose
title is "IVA en servicios".
The file name is `vat`, which is not `iva`; there is no alias and no name hit. Evidence:
`tipo` summary 1.0 + `servicio` summary 1.0 (two mentions, but the summary is flat) + `iva`
body once 0.65 = **2.65 → 0.44 → partial**. `aplica` is absent. The Spanish tokenizer and
stopword list work — "servicios" stems to `servicio` and matches — but the note cannot reach
`covered` without name or alias evidence for `iva`.

### 9. "What is our Kafka partitioning strategy for tenants?" — `partial`, `path: null`

Terms: `our`, `kafka`, `partition`, `strategy`, `tenant`. `our` is not in the stopword list,
which is why it appears here. The only hit is `kafka` as a tag on
`infra/kafka-retention.md` = **2.00 → 0.33 → partial**. The fixture has no partitioning
content at all (the note covers retention and compaction), so this is a genuine "related, not
an answer", just above the 0.3 floor.

### 10. "How do we rotate the restic encryption key?" — `partial`, `path: null`

Terms: `rotate`, `restic`, `encryption`, `key`. `infra/backups.md` mentions the tool and the
key, both once in the summary: 1.0 + 1.0 = **2.00 → 0.33 → partial**. Key rotation is not in
the note; only the words are. `rotate` and `encryption` are absent.

### 11. "How do we tune Postgres replication lag?" — `no coverage`, `path: null`

Terms: `tune`, `postgr`, `replication`, `lag`. The only hit anywhere is `postgr` in the
`adr-001-postgres.md` summary = **1.00 → 0.17 → no coverage**. The note is about choosing
Postgres, not about replication, so `no coverage` is also the honest verdict about the vault:
nothing holds replication lag. The old label (`partial`) described the other engine's share
of shared words, not a verdict.

### 12. "When should I fertilise the pothos in winter?" — `partial`, `path: null`

Terms: `fertilise`, `potho`, `wint`. `pothos` stems to `potho`, so the file name
`plants/pothos.md` does match: **3.00 → 0.50 → partial**. Nothing else: the body mentions
water, light and repotting, never fertiliser or winter, and there is no alias. A file-name
hit alone can never reach `covered` (3.0 < 3.6) — that is the documented floor, not a gap in
the fixture.

### 13. "What is our policy on contractor equity?" — `no coverage`, `path: null`

Terms: `our`, `policy`, `contractor`, `equity`. None appears in any note: **0.00 → no
coverage**. A clean abstention.

### 14. "How many vacation days do new joiners get?" — `no coverage`, `path: null`

Terms: `many`, `vacation`, `days`, `new`, `joiner`, `get`. The only hit is `days` in the
summary of `infra/kafka-retention.md` ("Topics keep seven days by default") = **1.00 → 0.17 →
no coverage**, plus `days` in the `people/hiring.md` body (0.65). Nothing about holiday
entitlement exists in the fixture. One incidental word is not partial coverage.

### 15. "How do I renew Kubernetes ingress certificates?" — `no coverage`, `path: null`

Terms: `renew`, `kubernet`, `ingres`, `certificat`. None appears: **0.00 → no coverage**.

### 16. "Receta de paella valenciana con azafran" — `no coverage`, `path: null`

Terms: `receta`, `paella`, `valenciana`, `azafran`. None appears: **0.00 → no coverage**.
Spanish-only question, Spanish stopwords applied, still zero.

## The six labels that changed

| Label | Question | Was | Now | Why |
|---|---|---|---|---|
| 1 | chunked before embedding | covered | partial (0.50) | `chunked` does not stem to the name's `chunk`; summary only |
| 3 | Kafka retention policy | covered | partial (0.44) | hyphenated name token; tag + one body mention |
| 4 | back up the database | covered | partial (0.44) | `backups` → `backup`; the answering note scores 0 |
| 5 | why Postgres | covered | no coverage (0.17) | `postgres` inside one name token; summary only |
| 8 | IVA on services | covered | partial (0.44) | file name is `vat`, not `iva`; summary + one body hit |
| 11 | Postgres replication lag | partial | no coverage (0.17) | one summary term, nothing about replication |

The other ten keep the verdict they had; the `none` spelling becomes `no coverage`, which is
the name the ported rule uses (`answer.verdict_for`), so the label and the engine speak one
vocabulary.

## The five held back

`"held_back": true` on questions **2, 3, 6, 12, 13**. The criterion is "the verdict least
likely to move when the ranking is tuned", while still covering all three classes:

| Question | Verdict | Score | Why this one will not drift |
|---|---|---|---|
| 2. reranking / retrieval quality | covered | 1.00 | at the ceiling; needs 2.4 of 6 points to fall to partial |
| 6. cache incident | covered | 0.67 | two independent tag hits; needs both to disappear |
| 3. Kafka retention policy | partial | 0.44 | body would need 1.6 to reach 3.6, and the body weight caps at 1.4 |
| 12. pothos in winter | partial | 0.50 | a name hit alone, pinned below the 3.6 band by construction |
| 13. contractor equity | no coverage | 0.00 | zero terms in any note; a false `covered` here would be a fabricated answer |

`covered` ×2, `partial` ×2, `no coverage` ×1. The fragile questions stay in the tuning set on
purpose: 9 and 10 sit at 0.33, three hundredths above the partial floor, and 7 clears
`covered` by 0.2 — those are exactly the rows a tuning change should be allowed to move, and
moving them is what the tuning set is for. Holding them back would make the held-back score
twitch for the same reason the tuning score does, which is the opposite of its job.

The held-back score is the check on the tuning score: if tuning lifts the tuning set while
these five go quiet or wrong, the ranking learned this ten-note fixture rather than the rule.
