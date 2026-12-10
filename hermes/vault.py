"""The store: what the notes are, and which of them may be read.

One `Config` is resolved once and read by every module. `Page` is a note as the engine sees
it: frontmatter parsed, body separated, hash taken. `iter_pages` and `iter_private` are the
two walks over the folder, and `is_meta` / `is_sync_conflict` are the two rules that keep
generated pages and duplicated files out of an answer. Nothing here writes to the vault.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path

CONFIG_PATH = Path.home() / ".config" / "chakshu" / "config.md"

FM_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", re.S)
YAML_ITEM_RE = re.compile(r"^\s+-\s*(.*)$")
TITLE_KEY_RE = re.compile(r"^title\s*:[ \t]*\S", re.M | re.I)
TLDR_RE = re.compile(r"# TL;DR\s*\n\s*\n(.+?)(?:\n\s*\n|\Z)", re.S)
PROSE_SKIP = ("|", "!", "#", "```", ">", "---", "<", "- ", "* ", "1.", "+")

@dataclass(frozen=True)
class Config:
    """Every setting the engine reads, in one immutable object."""

    root: Path
    registry: str = ".chak-registry.md"
    meta: tuple[str, ...] = ()
    meta_prefix: tuple[str, ...] = ()
    private_prefixes: tuple[str, ...] = ()
    index_dir: str = ".chak-index"
    page_roots: tuple[str, ...] = ()
    skip_dirs: tuple[str, ...] = (".git", ".obsidian", ".trash", ".chak-index")
    duplicates: str = "skip"


class Page:
    """A Markdown note, split into frontmatter, body and identity.

    `root` is the vault the note belongs to; without it `rel` is just the file name, which
    is enough for a caller that only needs the text.
    """

    __slots__ = ("path", "rel", "name", "title", "aliases", "tags", "body", "fm",
                 "source_hash", "mtime")

    def __init__(self, path, root=None):
        self.path = Path(path)
        self.rel = self.path.relative_to(root).as_posix() if root else self.path.name
        text = read_text(self.path)
        match = FM_RE.match(text)
        self.fm = match.group(1) if match else ""
        self.body = match.group(2) if match else text
        lines = self.fm.split("\n")
        tags, _ = _block_list(lines, r"^tags\s*:\s*(.*)$")
        aliases, _ = _block_list(lines, r"^aliases\s*:\s*(.*)$")
        self.name = self.path.stem
        self.title = get_scalar(self.fm, "title") or self.name
        self.aliases = aliases
        self.tags = [tag.lstrip("#") for tag in tags]
        self.source_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        self.mtime = self.path.stat().st_mtime


def read_text(path) -> str:
    return Path(path).read_text(encoding="utf-8")


def _csv(raw: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def _unquote(value: str) -> str:
    value = value.strip()
    return value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'" else value


def _block_list(lines: list[str], key_re: str) -> tuple[list[str], bool]:
    """Values of a YAML key given inline (`a, b` / `[a, b]`) or as an indented list."""
    for i, line in enumerate(lines):
        match = re.match(key_re, line, re.I)
        if not match:
            continue
        values = []
        inline = match.group(1).strip()
        if inline:
            values += [x.strip().strip('"').strip("'")
                       for x in inline.strip("[]").split(",") if x.strip()]
        j = i + 1
        while j < len(lines) and YAML_ITEM_RE.match(lines[j]):
            values.append(YAML_ITEM_RE.match(lines[j]).group(1).strip().strip('"').strip("'"))
            j += 1
        return [v for v in values if v], True
    return [], False


def get_scalar(fm: str, key: str) -> str:
    match = re.search(r"^" + key + r"\s*:[ \t]*(.*)$", fm, re.I | re.M)
    return _unquote(match.group(1)) if match else ""


def has_title(page: Page) -> bool:
    """Whether the note declares a title, rather than falling back to its filename."""
    return bool(TITLE_KEY_RE.search(page.fm))


def _read_config(path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = read_text(path)
    except OSError:
        return values
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        values[key.strip().lower()] = value.strip()
    return values


def _resolve_root(root, values: dict[str, str]) -> Path:
    if root:
        return Path(root).expanduser()
    from_env = os.environ.get("CHAKSHU_ROOT", "").strip()
    if from_env:
        return Path(from_env).expanduser()
    from_file = values.get("vault", "").strip().strip("\"'")
    if from_file:
        return Path(from_file).expanduser()
    return Path.cwd()


def _text(values: dict[str, str], key: str, default: str) -> str:
    return values.get(key, "").strip() or default


def _group(values: dict[str, str], key: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = values.get(key, "").strip()
    return _csv(raw) if raw else default


def load_config(root=None, path=None) -> Config:
    """The vault, first match wins: `root`, `$CHAKSHU_ROOT`, the config file, the cwd.

    Every rule about *which* notes count — generated pages, private folders, page roots, the
    registry — comes from that file. None of it is a default: this module knows about Markdown
    and nothing about the layout of any particular vault.
    """
    values = _read_config(Path(path).expanduser() if path else CONFIG_PATH)
    base = Config(root=_resolve_root(root, values))
    return Config(
        root=base.root,
        registry=_text(values, "registry", base.registry),
        meta=_group(values, "meta", base.meta),
        meta_prefix=_group(values, "meta_prefix", base.meta_prefix),
        private_prefixes=_group(values, "private", base.private_prefixes),
        index_dir=_text(values, "index", base.index_dir),
        page_roots=_group(values, "roots", base.page_roots),
        skip_dirs=_group(values, "skip", base.skip_dirs),
        duplicates=_text(values, "duplicates", base.duplicates),
    )


def write_config(cfg: Config, path=None) -> Path:
    """Write the settings file `chak init` leaves behind, one `key: value` per line."""
    target = Path(path).expanduser() if path else CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# chakshu",
        "",
        f"vault: {cfg.root}",
        f"registry: {cfg.registry}",
        f"meta: {', '.join(cfg.meta)}",
        f"meta_prefix: {', '.join(cfg.meta_prefix)}",
        f"private: {', '.join(cfg.private_prefixes)}",
        f"index: {cfg.index_dir}",
        f"skip: {', '.join(cfg.skip_dirs)}",
        f"duplicates: {cfg.duplicates}",
    ]
    if cfg.page_roots:
        lines.append(f"roots: {', '.join(cfg.page_roots)}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def make_page(path, root) -> Page:
    """Read one file into a `Page`. Raises `OSError` when it cannot be read."""
    return Page(path, root)


def is_sync_conflict(path) -> bool:
    """A Syncthing duplicate of a note that already exists: one note written twice."""
    return "sync-conflict" in Path(path).name.lower()


def is_meta(rel: str, config: Config) -> bool:
    """Generated logs and indexes repeat the question and answer nothing."""
    return rel in config.meta or rel.startswith(tuple(config.meta_prefix))


def _skip(rel: str, config: Config, private: bool) -> bool:
    if Path(rel).name.startswith("."):
        return True
    parts = rel.split("/")
    if any(part in config.skip_dirs or part.startswith(".") for part in parts[:-1]):
        return True
    if private and rel.startswith(tuple(config.private_prefixes)):
        return True
    index_dir = config.index_dir.rstrip("/")
    if index_dir and (rel == index_dir or rel.startswith(index_dir + "/")):
        return True
    return config.duplicates != "read" and is_sync_conflict(rel)


def _walk(base: Path, root: Path, config: Config, private: bool) -> list[Path]:
    return [path for path in sorted(base.rglob("*.md"))
            if not _skip(path.relative_to(root).as_posix(), config, private)]


def _pages_in(bases: list[Path], root: Path, config: Config, private: bool = True) -> list[Page]:
    pages: list[Page] = []
    seen: set[Path] = set()
    for base in bases:
        for path in _walk(base, root, config, private) if base.is_dir() else [base]:
            if path in seen:
                continue
            seen.add(path)
            try:
                pages.append(make_page(path, root))
            except OSError:
                continue
    return pages


def iter_pages(root, config: Config, roots=None) -> list[Page]:
    """Every public note under the configured page roots, in path order.

    Private folders are left to `iter_private`, so `iter_pages` plus `iter_private` is the
    whole vault and no caller counts a note twice.
    """
    root = Path(root)
    if isinstance(roots, str):
        roots = (roots,)
    folders = tuple(roots) if roots is not None else (config.page_roots or ("",))
    bases = [root / folder if folder else root for folder in folders]
    index = root / "index.md"
    if index.is_file():
        bases.append(index)
    return _pages_in(bases, root, config)


def iter_private(root, config: Config) -> list[Page]:
    """Notes under the private folders, which `iter_pages` leaves out.

    Not filtered by meta: coverage has to see them.
    """
    root = Path(root)
    bases = [root / prefix.rstrip("/") for prefix in config.private_prefixes]
    return _pages_in(bases, root, config, private=False)


def content_hash(path) -> str:
    """sha256 of the file text, the identity a cache key hangs on."""
    return hashlib.sha256(read_text(path).encode("utf-8")).hexdigest()


def plain(text: str) -> str:
    """Strip simple Markdown so a sentence can sit in a table cell or a prompt."""
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_`]", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def cut(text: str, n: int = 140) -> str:
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(",;:.-") + "..."


def summary_of(page: Page, n: int = 400) -> str:
    """The note's TL;DR when it has one, else its first prose paragraph."""
    match = TLDR_RE.search(page.body)
    if match:
        return cut(plain(match.group(1)), n)
    for block in re.split(r"\n\s*\n", page.body):
        block = block.strip()
        if not block or block.startswith(PROSE_SKIP):
            continue
        prose = plain(block.replace("\n", " "))
        if len(prose) >= 60:
            return cut(prose, n)
    return "(no summary)"
