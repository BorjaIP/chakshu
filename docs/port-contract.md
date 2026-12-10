# Port contract — the retrieval that already works, in this repo

Chak-shu today is a smaller engine than the one it was supposed to package. The reference
implementation lives in Borja's vault repository:

```
/mnt/e/Documents/pkm/.claude/scripts/answerable.py    the contract and the coverage score
/mnt/e/Documents/pkm/.claude/scripts/ontology.py      the concept registry
/mnt/e/Documents/pkm/.claude/scripts/index.py         the BM25 index and its freshness proof
/mnt/e/Documents/pkm/.claude/scripts/cache.py         the content-addressed answer cache
/mnt/e/Documents/pkm/.claude/scripts/pkmlib.py        Page, iter_pages, summary_of
```

It is read-only material: **never modify anything under `/mnt/e/Documents/pkm`**. Read it,
port it, make it generic. Nothing in this repo may import from that path, hardcode it, or
depend on the vault's folder names.

The rule for this port is one sentence: **a question must get the same verdict here as it
gets there, and a user who has never seen that repo must be able to install this one and
reach the same state in the same steps.**

## Package layout

| File | Owner | What it is |
|---|---|---|
| `hermes/text.py` | done | tokenizer, stopwords, `norm`, `terms`, `occurrences` |
| `hermes/vault.py` | A | config, `Page`, `iter_pages`, `summary_of`, content hashes, meta and sync-conflict rules |
| `hermes/registry.py` | A | the concept registry: parse, resolve, expand, and bootstrap one for a new user |
| `hermes/index.py` | B | BM25 index: build, freshness, search |
| `hermes/cache.py` | B | content-addressed answers |
| `hermes/rerank.py` | C | the optional Jev filter: passage privacy, call, pins, gate |
| `hermes/context.py` | C | the context block every agent reads |
| `hermes/rank.py` | D | lexical score, title/alias signal, RRF routing |
| `hermes/answer.py` | D | solve: coverage, verdict, payload |
| `hermes/cli.py` | D | `chak ask`, `chak index build`, `chak registry build`, `chak init` |
| `hermes/recall.py` | D | the compatibility facade the plugin, the eval and the old tests call |

Each module stays under 300 lines. No comments: names and docstrings carry the meaning.
Standard library only. Python 3.10+.

## Settings

One object, built once, read by every module:

```python
@dataclass(frozen=True)
class Config:
    root: Path                 # the folder of Markdown being read
    registry: str = "wiki/ontology.md"      # relative to root; may not exist
    meta: tuple[str, ...] = ("wiki/log.md", "wiki/catalog.md", "wiki/tag-index.md",
                             "wiki/roadmap.md", "wiki/ontology.md")
    meta_prefix: tuple[str, ...] = ("wiki/logs/", "wiki/lint-reports/", "wiki/briefs/")
    private_prefixes: tuple[str, ...] = ("private/",)
    index_dir: str = ".chak-index"          # relative to root
    page_roots: tuple[str, ...] = ()        # empty means the whole root
    skip_dirs: tuple[str, ...] = (".obsidian", ".git", "templates", ".chak-index")
```

`vault.load_config(root=None) -> Config` resolves, first match wins: the `root` argument,
`$CHAKSHU_ROOT`, `~/.config/chakshu/config.md` (`vault:` line), then `Path.cwd()`.

The config file is Markdown with `key: value` lines, one per setting:

```
vault: /home/me/notes
registry: wiki/ontology.md
meta: wiki/log.md, wiki/catalog.md
private: private/, work/
```

Anything unset keeps the default above. `chak init --root PATH` writes this file.

## Data shapes

```python
class Page:                 # hermes/vault.py
    path: Path
    rel: str                # posix path relative to root
    name: str               # stem
    title: str              # frontmatter title, else stem
    aliases: list[str]
    tags: list[str]
    body: str               # text after the frontmatter
    fm: str
    source_hash: str        # sha256 of the file text
    mtime: float
```

```python
{"note": "notes/rag.md", "score": 4.0, "rrf": 0.032, "terms": ["rag", "chunk"],
 "snippet": "…", "tokens": 60, "jev": {"relevance": 0.81, "injection": 0.02},
 "kept": True, "pinned": True}

{"query": "...", "coverage": 0.67, "verdict": "covered" | "partial" | "no coverage",
 "concepts": ["RAG"], "matches": [...], "index": {"fresh": True},
 "lens": {"searched": ["."], "excluded": [...], "missing": [], "outside": []},
 "cost": {"matched_sections": 12, "estimated_tokens": 240,
          "passage_tokens": 180, "budget_tokens": 900}, "jev": {...}, "cached": True}

{"note": "...", "score": 4.0, "rrf": 0.032, "terms": [...], "snippet": "<first passage>",
 "passages": [{"path": "...", "line": 12, "heading": "...", "text": "..."}], "tokens": 60}
```

Verdict and exit codes, unchanged from the reference: `coverage = min(1.0, best_score / 6.0)`;
`covered` at 0.6 or more, `partial` at 0.3 or more, `no coverage` below; exit `0`, `2`, `3`,
and `1` for bad arguments or an unreadable root.

## What must not change, ported literally

1. **Title/alias/tag/body weights** — 3.0 title, 2.5 alias, 2.0 tag, 1.0 summary, body
   `0.5 + min(n, 6) * 0.15`.
2. **Registry boost weights** — 5.0 for an alias of 10 characters or more, 4.0 from 4, 1.5
   below; related notes get a quarter; the specific concept beats the general one
   (`docker compose` over `docker`).
3. **Candidate generation and RRF** — BM25, registry and title/alias rankings fused with
   `1 / (60 + rank)`, the top 100 of each as candidates, only candidates scored.
4. **Meta and sync-conflict files never rank** — generated logs repeat the question and
   answer nothing; `*sync-conflict*` copies are one note written twice.
5. **Stale index never decides an answer** — when the index does not match the sources, score
   the corpus in memory and report `index.fresh = False`.
6. **Jev is a filter with two pins, never a reorderer** — keep the lexical order, keep the
   lexical first and Jev's first, drop only what Jev scores below the threshold; the gate
   closes only when nothing clears it *and* `answerable < 0.35`.
7. **Private text leaves the machine as a lead only** — first 300 characters after the
   frontmatter for private notes, 900 for public, nothing at all with `public-only`.
8. **Every path fails open** — a missing registry, a missing index, a missing Jev or any
   exception degrades to the lexical answer, never to an error in the agent's loop.

## Bootstrap for a new user

The reference vault has a hand-certified `wiki/ontology.md`. A new user has none, so:

- The engine works with no registry (lexical only), as the reference does when the file is
  missing.
- `chak registry build` writes a registry skeleton from the vault itself: one row per note
  with a frontmatter `title`, its `aliases`, and the note as owner, marked `certified: no`.
  A human certifies rows by editing the file; nothing is invented.
- `chak index build` writes the BM25 index; `chak ask` works without it.

The happy path for someone who just cloned the repo, and the one to document and test:

```
pipx install git+https://github.com/BorjaIP/chakshu
chak init --root ~/notes
chak registry build --root ~/notes      # optional, improves coverage
chak index build --root ~/notes         # optional, faster after the first run
chak ask "the question"
```

## Tests

`python3 -m pytest tests -q` from the repository root. Each module ships its own test file,
no network, no dependency on a real vault: build a small fixture vault in `tmp_path`.
