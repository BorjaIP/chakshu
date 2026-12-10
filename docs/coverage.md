# The verdict

One page, because the verdict is the only thing here that other tools do not do.

This is a port of an implementation that was measured on 41 hand-labelled questions before it
shipped. The weights, the bands and the routing are that implementation's, not a fresh guess:
changing any of them invalidates the numbers, and `tests/parity.py` is there to say when the
answers stop agreeing.

## The question becomes terms

Lowercase, accents folded, split into words, stopwords removed (English and Spanish), then a
small stemmer: `chunking` → `chunk`, `renombrado` → `renombr`. The same function tokenizes the
index, the notes and the question, so a word the index found can never fail to score.

## Each note is scored

Every term contributes **once**, at the strongest place it appears — the places are evidence
of the same thing, not separate votes:

| Where the term appears | Weight |
|---|---|
| the file name (`notes/rag.md` → `rag`) | 3.0 |
| an alias from the frontmatter | 2.5 |
| a tag | 2.0 |
| the TL;DR or first paragraph | 1.0 |
| the body | `0.5 + 0.15 × min(count, 6)` — at most 1.4 |

The concept registry adds a boost to the note that owns a concept the question names: 5.0 when
the alias is ten characters or more, 4.0 from four, 1.5 below (short aliases like `ia` or `db`
are ambiguous), and a quarter of that to the note's `related` notes.

That table is why the verdict can be trusted: **a body mention alone can never reach
`covered`.** Six mentions of a word in one paragraph are worth 1.4; the band starts at 3.6.

## One number, three bands

```
coverage = min(1.0, best / 6.0)     best = the highest-scoring note

covered        coverage >= 0.6      one note holds the question
partial        coverage >= 0.3      related notes, no answer
no coverage    coverage < 0.3       the store does not touch it
```

Worked through, for one note that has the word:

| Evidence | Score | Coverage | Verdict |
|---|---|---|---|
| body only, 3 mentions | 0.95 | 0.16 | no coverage |
| file name only | 3.00 | 0.50 | partial |
| alias only | 2.50 | 0.42 | partial |
| name + one body term | 3.65 | 0.61 | covered |
| registry alias + name | 8.00 | 1.00 | covered |

`partial` is not decoration: without it every "related but not an answer" question has to be
called `covered`, and false coverage is the failure that costs a reader an hour.

## Ordering is separate from the verdict

Three signals rank the same corpus independently — BM25 over heading-sized sections, the
registry, and a title/alias match — and reciprocal rank fusion (`1 / (60 + rank)`) merges them.
Fusion by rank rather than by score means no threshold has to be calibrated between scorers
that were never on the same scale.

Only the fusion's candidates are scored by hand. Tokenising every body costs about half a
second per question, and a note in no candidate list can neither reach the answer nor raise the
coverage ceiling.

A stale index never decides an answer: when the files no longer match what was indexed, the
whole corpus is scored in memory and the payload reports `index.fresh = false`.

Generated pages (`wiki/log.md`, the catalogue, lint reports) and Syncthing's `sync-conflict`
copies never rank. The first repeat the question and answer nothing; the second are one note
written twice.

## The optional second opinion

Jev is a remote decision model that scores a passage for relevance and for hidden
instructions. It is a **filter, never a reorderer**: letting it sort the shortlist measured
34 points of recall@1 worse, because a short atomic note never out-scores a long one that
mentions the same word. So the lexical order stays, the lexical first and Jev's first are
pinned, and only the notes Jev scores below the threshold are dropped — 60 % less text read,
same answer.

The gate closes only when nothing clears the threshold *and* Jev's own `answerable` is below
0.35, and even then the pinned notes stay visible. Private notes leave the machine as their
first 300 characters, after the frontmatter; `CHAK_JEV_PRIVACY=public-only` withholds them.

## Limits, honestly

- **No synonyms without the registry.** `retrieval` does not find `RAG` unless a note says so.
  `chak registry build` turns the vault's own titles and aliases into a starting registry;
  certifying rows is what closes the gap.
- **No semantics.** It finds, it does not reason, and it cannot tell that two notes contradict
  each other.
- **Strict by design.** A question whose answer sits in the body but not in the title, the
  alias or the registry lands in `partial`. That is the price of never claiming an answer it
  cannot cite.
- **The bands were tuned on one person's vault.** Parity with that implementation is the
  acceptance test; another corpus may want different weights, and the eval is the place to
  argue with them.
- **The stopword list is English and Spanish.** Other languages work, with slightly worse
  precision.
