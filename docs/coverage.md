# The verdict

One page, because the verdict is the only thing here that other tools do not do.

## The question becomes terms

Lowercase, accents stripped, split into words, stopwords removed (English and Spanish),
plus a five-character prefix bucket so `chunk` finds `chunking` and `chunked` without a
stemmer and without a dictionary.

## Each note is scored

| Where the term appears | Weight |
|---|---|
| the file name or its folder | 4 |
| a heading | 3 |
| the body | 1, damped by `1 + log(count)` |
| the whole question as a phrase | `+3 × terms` |

Each term is weighted by `idf = log((N+1)/(df+1)) + 1`, so a word that appears in every note
ranks nothing and a word that appears in three ranks a lot.

## Two numbers, one verdict

- **`coverage`** — how much of the question's weight the whole vault holds. Useful to read,
  dangerous to decide on: five notes that each hold one word look like a complete answer.
- **`best`** — the share of the question's terms that the *single best note* holds.

A note answers a question. The vault does not — unless a digest note does it for the vault,
and then that note is the one with the high `best`. So the verdict is `best`, in three bands:

```
covered   best >= 0.6     one note holds the question
partial   0.35 <= best < 0.6   related notes, no answer
none      best < 0.35     the store does not touch it
```

`partial` is not decoration: without it every "related but not an answer" question has to be
called `covered`, and the false-coverage rate in the [eval](eval.md) doubles.

## Why this rule

| Question | Best note | Verdict | Why |
|---|---|---|---|
| chunking effects on retrieval | 3/3 | yes | one note holds the whole question |
| kv cache paged attention | 2/4 | none | the notes have attention and have cache, no note has the pair |
| receta de paella | 1/2 | none | one word is not an answer |

The middle row is the reason the tool exists: a plain search returns "attention" and lets the
model fill the rest from memory. `none` is what forces it to say "my notes do not cover that".

## Limits, honestly

- **No synonyms.** `retrieval` does not find `RAG` unless a note says so. A digest note that
  uses both fixes it, which is exactly what a curated vault is for.
- **No semantics.** It cannot tell that two notes contradict each other. It finds, it does not
  reason.
- **Language-agnostic only mechanically.** The stopword list is English and Spanish; other
  languages work, with slightly worse precision.
- **Prefix buckets can over-match** on short roots (`auto` → `autoscaling`). Five characters is
  the compromise; raise it if your vault is full of shared prefixes.
