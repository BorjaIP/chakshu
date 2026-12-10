#!/usr/bin/env python3
"""Render the calibration sheet: ten answers, their passages, and a yes/no per row.

The sheet is generated from the fixture and the engine, never hand-edited, so it always shows
what the code does today. Write it wherever the person can actually open it — on a machine
whose browser runs outside this filesystem, that is a shared folder, not the repository path.

    python3 tests/eval/sheet.py                        # writes docs/labels-sheet.html
    python3 tests/eval/sheet.py --out ~/Downloads/labels.html
    python3 tests/eval/sheet.py --open /mnt/c/Users/me/Downloads/chak-labels.html
"""

from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "hermes"))
sys.path.insert(0, str(HERE))

import answer  # noqa: E402
import evidence  # noqa: E402
import vault  # noqa: E402

VAULT = HERE / "vault"
SHEET = REPO / "docs" / "labels-sheet.html"

STYLE = """
:root { --bg:#0a0a0a; --fg:#d4d4d4; --dim:#8a8a8a; --pink:#de73be; --line:#1f1f1f; --card:#111; }
body { margin:0; background:var(--bg); color:var(--fg); font:16px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif; }
main { max-width:960px; margin:0 auto; padding:40px 24px 80px; }
h1 { font-size:28px; margin:0 0 8px; letter-spacing:-.02em; } h1 span { color:var(--pink); }
p.lead { color:var(--dim); margin:0 0 24px; }
.how { border:1px solid var(--line); border-radius:10px; padding:16px 18px; margin:0 0 28px; background:#0d0d0d; font-size:15px; }
.how code { color:var(--pink); font-family:ui-monospace,SFMono-Regular,monospace; font-size:13.5px; }
.card { border:1px solid var(--line); border-radius:12px; background:var(--card); padding:18px 20px; margin:0 0 18px; }
.head { display:flex; align-items:baseline; gap:12px; flex-wrap:wrap; }
.head h2 { font-size:17px; margin:0; font-weight:600; flex:1 1 320px; }
.n { color:var(--dim); font-variant-numeric:tabular-nums; }
.badge { font-size:12.5px; text-transform:uppercase; letter-spacing:.06em; padding:3px 9px; border-radius:99px; border:1px solid; }
.badge.ok { color:#7ee787; border-color:#2b4a33; } .badge.mid { color:#e3b341; border-color:#4a3c1d; } .badge.none { color:#ff7b72; border-color:#4a2523; }
.meta { color:var(--dim); font-size:13.5px; margin:8px 0 14px; font-variant-numeric:tabular-nums; }
.passage { margin:0 0 12px; }
.where { color:var(--pink); font-family:ui-monospace,SFMono-Regular,monospace; font-size:12.5px; margin-bottom:4px; }
blockquote { margin:0; padding:8px 12px; border-left:2px solid #333; color:#c6c6c6; background:#0c0c0c; font-size:14.5px; }
.empty { color:#ff7b72; font-size:14px; border-left:2px solid #4a2523; padding:8px 12px; }
.judge { display:flex; align-items:center; gap:14px; flex-wrap:wrap; margin-top:14px; padding-top:12px; border-top:1px solid var(--line); font-size:14px; color:var(--dim); }
.judge span { flex:1 1 380px; }
.judge label { cursor:pointer; padding:4px 10px; border:1px solid var(--line); border-radius:8px; }
.judge input { accent-color:var(--pink); margin-right:6px; }
#out { width:100%; height:220px; margin-top:12px; background:#0d0d0d; color:var(--fg); border:1px solid var(--line); border-radius:10px; padding:12px; font-family:ui-monospace,SFMono-Regular,monospace; font-size:13px; }
#status { color:var(--pink); font-size:14px; margin-top:8px; }
"""

SCRIPT = """
const rows = %s;
function refresh() {
  const picks = {};
  rows.forEach(r => {
    const el = document.querySelector(`input[name="q${r.n}"]:checked`);
    if (el) picks[r.n] = el.value;
  });
  const lines = ["| # | question | verdict | metric | hand (yes or no) |", "|---|---|---|---|---|"];
  rows.forEach(r => {
    lines.push(`| ${r.n} | ${r.q} | ${r.v} | ${r.m} | ${picks[r.n] || "fill"} |`);
  });
  document.getElementById("out").value = lines.join("\\n");
  const done = Object.keys(picks).length;
  document.getElementById("status").textContent = `${done}/${rows.length} marcadas` +
    (done === rows.length ? " — copia el bloque y corre calibrate.py" : "");
}
document.querySelectorAll('input[type=radio]').forEach(el => el.addEventListener('change', refresh));
refresh();
"""


def rows_of_sheet():
    """The questions in labels.md, answered today, with what each one actually quotes."""
    config = vault.Config(root=VAULT)
    out = []
    for line in (HERE / "labels.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("| "):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not cells or not cells[0].isdigit():
            continue
        question = cells[1]
        payload, _code = answer.solve(VAULT, config, question)
        share = evidence.evidence_share(payload, question)
        out.append({
            "n": int(cells[0]),
            "question": question,
            "verdict": payload["verdict"],
            "coverage": payload["coverage"],
            "metric": "%.3f" % share,
            "matches": [{"note": match["note"], "passages": match.get("passages") or []}
                        for match in payload["matches"][:3]],
        })
    return out


def card(row):
    tone = {"covered": "ok", "partial": "mid", "no coverage": "none"}.get(row["verdict"], "none")
    passages = []
    for match in row["matches"]:
        for passage in match["passages"]:
            heading = " § " + html.escape(passage["heading"]) if passage["heading"] else ""
            passages.append(
                '<div class="passage"><div class="where">%s:%d%s</div><blockquote>%s</blockquote></div>'
                % (html.escape(passage["path"]), passage["line"], heading,
                   html.escape(passage["text"])))
    if not passages:
        passages.append('<div class="empty">sin pasajes citados — el veredicto dice que hay '
                        'algo y la respuesta no cita nada</div>')
    notes = ", ".join(html.escape(match["note"]) for match in row["matches"]) or "—"
    return """
    <section class="card">
      <div class="head"><span class="n">%d</span><h2>%s</h2><span class="badge %s">%s</span></div>
      <div class="meta">coverage %.2f · métrica de evidencia <b>%s</b> · notas: %s</div>
      %s
      <div class="judge">
        <span>¿Los pasajes aportan evidencia que no tenías ya por la lista de notas?</span>
        <label><input type="radio" name="q%d" value="yes"> sí</label>
        <label><input type="radio" name="q%d" value="no"> no</label>
      </div>
    </section>""" % (row["n"], html.escape(row["question"]), tone, html.escape(row["verdict"]),
                      row["coverage"], row["metric"], notes, "".join(passages),
                      row["n"], row["n"])


def render(rows):
    cards = "".join(card(row) for row in rows)
    payload = json.dumps([{"n": row["n"], "q": row["question"], "v": row["verdict"],
                           "m": row["metric"]} for row in rows], ensure_ascii=False)
    return """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>Chak-shu · hoja de calibración</title>
<style>%s</style></head><body><main>
<h1>Chak-shu · <span>hoja de calibración</span></h1>
<p class="lead">Diez respuestas del fixture, ninguna de ellas reservada. Esto decide si la métrica
de evidencia se publica o se tira.</p>
<div class="how">
<b>Qué estás juzgando.</b> «sí» = los pasajes citados te dan evidencia que <i>no</i> tenías ya
por la lista de notas (path, título, score). «no» = el veredicto podrá ser correcto, pero lo
citado no añade nada.<br><br>
Cuando termines los diez, copia el bloque de abajo en <code>tests/eval/labels.md</code> y corre
<code>python3 tests/eval/calibrate.py</code>. Con 10/10 imprime el acuerdo y lista cada
desacuerdo; con menos, se niega a publicar nada.
</div>
%s
<div class="how">
<b>Filas para labels.md</b>
<textarea id="out" readonly></textarea>
<div id="status">0/%d marcadas</div>
</div>
</main>
<script>%s</script>
</body></html>""" % (STYLE, cards, len(rows), SCRIPT % payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Render the calibration sheet")
    parser.add_argument("--out", default=str(SHEET))
    parser.add_argument("--open", default=None,
                        help="also write a copy here and open it with the browser on this machine")
    args = parser.parse_args(argv)
    page = render(rows_of_sheet())
    target = Path(args.out).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page, encoding="utf-8")
    print("sheet: %s" % target)
    if args.open:
        copy = Path(args.open).expanduser()
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text(page, encoding="utf-8")
        print("copy:  %s" % copy)
        opener = "explorer.exe" if str(copy).startswith("/mnt/c") else "xdg-open"
        try:
            subprocess.Popen([opener, str(copy)] if opener != "explorer.exe"
                             else ["explorer.exe", str(copy).replace("/mnt/c", "C:")])
            print("opened with %s" % opener)
        except OSError as exc:
            print("could not open: %s" % exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
