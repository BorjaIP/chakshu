<div align="center">

<img src="docs/images/hero-neutral.jpg" width="100%" alt="Chak-shu: one great eye set in a concrete wall, its cables running down to a floor of dead televisions, in near-black.">

# Chak-shu

**An answer you can check, or an honest no.** Ask your Markdown vault a question and get the
notes that answer it, with the line to cite, and one word you cannot fake: whether they answer
it at all.

> The only search that says no.

[![license](https://img.shields.io/github/license/BorjaIP/chakshu)](LICENSE)
[![Hermes](https://img.shields.io/badge/Hermes-plugin-black)](hermes/README.md)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-SKILL.md-black)](SKILL.md)

</div>

<p align="center">
  <a href="docs/coverage.md">How coverage works</a> ·
  <a href="docs/eval.md">The eval, failures included</a> ·
  <a href="skill/README.md">The skill alone</a>
</p>

```
$ chak ask "how does chunking affect retrieval"
chak: 1 note(s) · 2/3 terms · 10 scanned

1. rag/chunking.md:5 · Chunking strategies
   # Chunking strategies

coverage: covered (2/3 terms · best note 0.67)
```

```
$ chak ask "receta de paella valenciana"
coverage: none — the store cannot answer this. Say so instead of guessing. (0/3 terms)

$ chak ask "why did we choose postgres"
coverage: partial — related notes, none answers this. Say what they cover, and that the rest
is outside the notes. (1/2 terms · best note 0.50)
```

That second line is the whole point. Every search tool in this space returns a list and shuts
up; an agent then builds an answer on notes that only half-match, and nothing in the loop says
stop. Chak-shu says stop.

## What it does

- Walks a folder of Markdown: any vault, nested, frontmatter, headings, wikilinks.
- Ranks the notes against the **whole question**, not a keyword salad.
- Returns path, line and a quotable snippet, so the answer can be cited.
- Prints a verdict — `covered`, `partial` or `none` — and exits `0`, `2` or `3`, so a hook or a
  script can act on it.

## What it refuses

- **No writes.** It opens files for reading and nothing else.
- **No index.** No embeddings, no database, no daemon, no port, no network. Nothing to rebuild,
  nothing to go stale.
- **No copy.** One copy of your notes, the one you already have. Delete Chak-shu and your vault
  is untouched.
- **No second brain.** Medha keeps the record of what was done; Chak-shu reads what is known.

## Install

| You are | Use | One line |
|---|---|---|
| A terminal | the CLI | `pipx install git+https://github.com/BorjaIP/chakshu` |
| Any agent | the [skill](skill/README.md) | copy `SKILL.md` and `hermes/` into your skills folder |
| Hermes | the [plugin](hermes/README.md) | `hermes plugins install BorjaIP/chakshu#hermes` |
| Nothing yet | the source | `git clone https://github.com/BorjaIP/chakshu && cd chakshu` |

Point it at a vault once, any of these, first match wins: `export CHAKSHU_ROOT=~/notes`, a
`vault:` line in `~/.config/chakshu/config.md`, or `--root` on each call.

Or hand it to the agent, which is the same thing with fewer steps:

```text
Install Chak-shu from https://github.com/BorjaIP/chakshu. Read its README, run the skill, and
stop when `chak ask` returns a coverage verdict.
```

## Commands

| | |
|---|---|
| `chak ask "<question>"` | notes, lines, snippet, verdict |
| `--root PATH` | another vault for this call |
| `--limit N` | how many notes to return, 6 by default |
| `--min-coverage F` | share of the question one note must hold to count, 0.6 by default |
| `--skip NAME` | a folder to ignore, repeatable |
| `--json` | fields instead of text |
| `--context` | the block the Hermes hook injects |

Exit codes: `0` covered, `2` partial, `3` none, `1` the folder could not be read.

## Measured

Sixteen questions over a ten-note fixture, four of them the vault cannot answer:

```
recall@1 0.88 · answer precision 0.88 · abstention 0.88 · false coverage 0.12
verdict accuracy 0.75 (three classes, exact)
```

The four disagreements are named in [docs/eval.md](docs/eval.md). No other project in this
space publishes how often it claims an answer it does not have.

## Docs

| | |
|---|---|
| [coverage](docs/coverage.md) | how the verdict is computed, and why the threshold is 0.6 |
| [eval](docs/eval.md) | the sixteen questions and every failure |
| [skill](skill/README.md) | the page on its own, no plugin, no Medha |
| [hermes](hermes/README.md) | the plugin, its tool, the optional hook |
| [Medha](https://github.com/BorjaIP/medha) | the ledger it reads |

## Status

0.2.0 — 16 tests, one eval, run daily against a 972-note vault. Python 3.10+, standard library
only, Linux, macOS and Windows. One file of logic, three doors: CLI, skill, plugin.

## License

MIT.
