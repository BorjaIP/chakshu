<img src="docs/images/hero.jpg" width="100%" alt="A huge lens set into a concrete wall, a small figure standing inside the glass.">

# Chakshu

**An answer you can check, or an honest no.**

Ask your Markdown vault a question. Get back the notes that answer it, with the line to
cite — and one word you cannot fake: whether they answer it at all.

## Chakshu

**The only search that says no.** Chakshu searches your Markdown vault and returns the notes that answer
the question, with the line to cite. When the vault does not cover it, it says so instead of padding the
answer. Read-only, no index, nothing leaves your disk.

```
$ chakshu ask "how does chunking affect retrieval"
chakshu: 2 note(s) · 3/3 terms · 972 scanned

1. articles/webs/Modular RAG and RAG Flow.md:20 · Modular RAG
   > Modular RAG organises a system as module types → modules → operators…

2. wiki/queries/state-of-rag.md:26 · State of RAG
   > **Indexing and chunking.** Chunks lose meaning without context…

coverage: yes (3/3 terms · best note 1.00)
```

```
$ chakshu ask "receta de paella valenciana"
coverage: none (1/2 terms · best note 0.50) — the store cannot answer this.

$ chakshu ask "how do we rotate the restic key"
coverage: partial (4/4 terms · best note 0.75) — related notes, but none answers this.
```

That second line is the whole point. Every search tool in this space returns a list and
shuts up; an agent then builds an answer on top of notes that only half-match, and nothing
in the loop says stop. Chakshu says stop.

## What it does

- Walks a folder of Markdown — any vault, any editor, nested folders, frontmatter, headings, wikilinks.
- Ranks the notes against the **whole question**, not a keyword salad.
- Returns path, line and a quotable snippet, so the answer can be cited.
- Prints a verdict, **coverage yes or none**, and exits `0` or `3` so a hook or a script can act on it.

## What it refuses

- **No writes.** It never edits a note, a task or a receipt. It opens files for reading and nothing else.
- **No index.** No embeddings, no database, no daemon, no port. There is nothing to rebuild and nothing to go stale.
- **No copy.** One copy of your notes, the one you already have. Delete Chakshu and your vault is untouched.
- **No search box.** It is not a UI. It is a command an agent runs before it answers.

## Try it

```bash
git clone https://github.com/BorjaIP/chakshu && cd chakshu
python3 hermes/recall.py ask "what did I decide about caching" --root ~/notes
```

No dependencies. Python 3.10+, standard library only. Under a second on a 972-note vault.

**Measured, not claimed** — sixteen questions over a ten-note fixture, including four the
vault cannot answer:

```
recall@1 0.88 · answer precision 0.88 · abstention 0.88 · false coverage 0.12
```

Every failure is listed in [docs/eval.md](docs/eval.md). No other project in this space
publishes how often it claims an answer it does not have.

## Three ways to use it

| You are | Use | Install |
|---|---|---|
| Any agent (Claude Code, Codex, Hermes, Cursor) | the [skill](skill/README.md) | copy `SKILL.md` into your skills folder |
| A terminal | the CLI | `python3 hermes/recall.py ask …` |
| Hermes | the [plugin](hermes/README.md) | `hermes plugins install BorjaIP/chakshu#hermes` |

One algorithm, three doors, no duplicated logic.

## Why this one

There are dozens of "Obsidian + AI" projects. Three things are different here, and only three:

1. **A verdict, not a list.** `basic-memory`, `hwiki`, `grounded-recall`, Smart Connections and friends rank results. None of them decides *"the store does not answer this"*, which is the only sentence that stops an agent from inventing.
2. **The vault is the only truth.** No index to sync, no graph to rebuild, no second database to drift. Edit a note in Obsidian and the next question sees it, with no ingestion step.
3. **It answers one question.** It is not a memory layer, a task board or an agent framework. It reads and reports. [Medha](https://github.com/BorjaIP/medha) keeps the record of what was done; Chakshu reads what is known. Two tools, two jobs, no overlap.

## The names

**Medha** (मेधा) is the Vedic goddess of retentive memory: she keeps the record.
**Chakshu** (चक्षु) is the faculty of sight — seeing, and knowing what cannot be seen.

> Medha holds the record. Chakshu reads it.

The contract between the five parts of the system is one page:
[medha/docs/boundaries.md](https://github.com/BorjaIP/medha/blob/main/docs/boundaries.md).

## Status

0.2.0 — works, tested, and run daily against a 972-note vault. Three verdicts, sixteen unit
tests, one eval. Python for now: one file, no dependencies, Linux, macOS and Windows.

Written up on the blog: *why I don't have an agent memory plugin* — the post links to this
repo and to Medha, and both link back.

## License

MIT.
