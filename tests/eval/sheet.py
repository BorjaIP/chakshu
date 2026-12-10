#!/usr/bin/env python3
"""Render the calibration sheet: ten answers, and one question per answer.

The sheet is a form, not a report. The only thing the person is asked is whether the quoted
text would let them answer the question; the metric stays hidden until the row is answered,
because a number on screen is an anchor and this sheet exists to find out whether the number
agrees with a person.

    python3 tests/eval/sheet.py --open /mnt/c/Users/borja/Downloads/chak-labels.html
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
:root { --bg:#0a0a0a; --fg:#e6e6e6; --dim:#8f8f8f; --pink:#de73be; --line:#242424; --card:#121212; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:17px/1.6 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif; }
main { max-width:820px; margin:0 auto; padding:44px 24px 90px; }
h1 { font-size:30px; margin:0 0 10px; letter-spacing:-.02em; }
h1 span { color:var(--pink); }
p.lead { color:var(--dim); margin:0 0 30px; font-size:16.5px; }
.how { border:1px solid var(--line); border-radius:12px; padding:18px 20px; margin:0 0 30px; background:#0f0f0f; }
.how p { margin:0 0 10px; }
.how p:last-child { margin:0; }
.how b { color:#fff; }
.how code { color:var(--pink); font-family:ui-monospace,SFMono-Regular,monospace; font-size:14px; }
.example { border:1px dashed var(--line); border-radius:10px; padding:12px 16px; margin:12px 0 0; font-size:15px; color:var(--dim); }
.example b { color:var(--fg); }
.card { border:1px solid var(--line); border-radius:14px; background:var(--card); padding:22px; margin:0 0 20px; }
.card.done { border-color:#2f3f33; }
.step { color:var(--dim); font-size:13px; letter-spacing:.08em; text-transform:uppercase; margin:0 0 6px; }
.q { font-size:20px; font-weight:600; margin:0 0 14px; line-height:1.35; }
.found { font-size:13.5px; color:var(--dim); margin:0 0 8px; }
.where { color:var(--pink); font-family:ui-monospace,SFMono-Regular,monospace; font-size:13px; }
blockquote { margin:0 0 10px; padding:12px 14px; border-left:3px solid #3a3a3a; background:#0b0b0b; color:#d0d0d0; font-size:16px; border-radius:0 8px 8px 0; }
.ask { font-size:16.5px; font-weight:600; margin:18px 0 10px; color:#fff; }
.choices { display:flex; gap:12px; flex-wrap:wrap; }
.choice { cursor:pointer; border:1px solid var(--line); background:#0d0d0d; color:var(--fg); border-radius:10px; padding:12px 18px; font-size:16px; font-family:inherit; }
.choice:hover { border-color:#3a3a3a; }
.choice.yes.on { border-color:#2ea043; background:#0f1c13; color:#7ee787; }
.choice.no.on { border-color:#a23b35; background:#1d1110; color:#ff9d95; }
.reveal { display:none; margin:14px 0 0; color:var(--dim); font-size:14px; }
.card.done .reveal { display:block; }
.reveal b { color:var(--fg); font-variant-numeric:tabular-nums; }
.footer { border:1px solid var(--line); border-radius:12px; padding:18px 20px; background:#0f0f0f; margin-top:26px; }
.footer h2 { font-size:17px; margin:0 0 10px; }
#status { color:var(--pink); font-size:15px; margin:10px 0 0; }
#out { width:100%; height:200px; margin-top:12px; background:#0b0b0b; color:var(--fg); border:1px solid var(--line); border-radius:10px; padding:12px; font-family:ui-monospace,SFMono-Regular,monospace; font-size:13px; }
.copy { cursor:pointer; border:1px solid var(--pink); color:var(--pink); background:transparent; border-radius:8px; padding:8px 14px; font:inherit; font-size:14px; }
"""

SCRIPT = """
const rows = %s;
function refresh() {
  const picks = {};
  rows.forEach(r => {
    const on = document.querySelector(`button.choice[data-row="${r.n}"].on`);
    picks[r.n] = on ? on.dataset.value : "";
    document.querySelector(`.card[data-row="${r.n}"]`).classList.toggle('done', Boolean(on));
  });
  const lines = ["| # | question | metric | hand (sí or no) |", "|---|---|---|---|"];
  rows.forEach(r => {
    lines.push(`| ${r.n} | ${r.q} | ${r.m} | ${picks[r.n]} |`);
  });
  document.getElementById("out").value = lines.join("\\n");
  const done = Object.values(picks).filter(Boolean).length;
  document.getElementById("status").textContent =
    `${done} de ${rows.length} contestadas` + (done === rows.length
      ? " — copia la tabla y corre calibrate.py" : "");
}
document.querySelectorAll('button.choice').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll(`button.choice[data-row="${btn.dataset.row}"]`)
      .forEach(other => other.classList.remove('on'));
    btn.classList.add('on');
    refresh();
  });
});
document.getElementById('copy').addEventListener('click', async () => {
  const text = document.getElementById('out').value;
  try {
    await navigator.clipboard.writeText(text);
    document.getElementById('status').textContent = 'tabla copiada al portapapeles';
  } catch (err) {
    document.getElementById('out').select();
    document.getElementById('status').textContent = 'selecciona y copia a mano (Ctrl+C)';
  }
});
refresh();
"""


def rows_of_sheet():
    """The ten rows of labels.md, answered today, with only the best note's quotes."""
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
        matches = payload["matches"]
        top = matches[0] if matches else {"note": "", "passages": []}
        out.append({
            "n": int(cells[0]),
            "question": question,
            "verdict": payload["verdict"],
            "metric": "%.3f" % evidence.evidence_share(payload, question),
            "note": top.get("note") or "",
            "passages": [{"line": passage["line"], "heading": passage["heading"],
                          "text": passage["text"]} for passage in (top.get("passages") or [])],
            "more": max(0, len(matches) - 1),
        })
    return out


def card(row):
    quotes = "".join(
        '<div class="found">línea %d%s</div><blockquote>%s</blockquote>'
        % (passage["line"], " · " + html.escape(passage["heading"]) if passage["heading"] else "",
           html.escape(passage["text"]))
        for passage in row["passages"]) or '<blockquote>esta nota no trae ningún pasaje</blockquote>'
    more = ('<div class="found">y %d nota(s) más, que no se muestran aquí</div>' % row["more"]
            if row["more"] else "")
    return """
<section class="card" data-row="%d">
  <div class="step">Pregunta %d de 10</div>
  <h2 class="q">%s</h2>
  <div class="found">El buscador dice que responde esta nota: <span class="where">%s</span></div>
  %s
  %s
  <div class="ask">¿Con este texto podrías contestar a la pregunta?</div>
  <div class="choices">
    <button class="choice yes" data-row="%d" data-value="sí">Sí, me sirve para contestar</button>
    <button class="choice no" data-row="%d" data-value="no">No, no me sirve</button>
  </div>
  <div class="reveal">Lo que mide la máquina para esta respuesta: <b>%s</b>. Estaba oculto hasta
  ahora para no condicionarte; si no coincide contigo, es justo el dato que buscamos.</div>
</section>""" % (row["n"], row["n"], html.escape(row["question"]), html.escape(row["note"] or "—"),
                 quotes, more, row["n"], row["n"], row["metric"])


def render(rows):
    cards = "".join(card(row) for row in rows)
    payload = json.dumps([{"n": row["n"], "q": row["question"], "m": row["metric"]}
                          for row in rows], ensure_ascii=False)
    return """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>Chak-shu · diez respuestas que juzgar</title>
<style>%s</style></head><body><main>
<h1>Diez respuestas de tu buscador, <span>para juzgar</span></h1>
<p class="lead">Esto no es un examen: es un control de calidad de una medida automática. Tú solo
haces de juez, una respuesta cada vez, sin cuentas ni vocabulario técnico.</p>

<div class="how">
  <p><b>Qué haces en cada tarjeta.</b> Arriba está la pregunta que se le hizo al buscador y el
  texto que encontró. Abajo, una sola pregunta para ti. Dos botones, uno u otro, nada más.</p>
  <p><b>Qué significa «me sirve».</b> Que leyendo lo citado puedes contestar, aunque sea con una
  frase. No importa si el estilo es malo, si es corto o si la nota era la correcta: solo si el
  texto <i>dice</i> algo que responde.</p>
  <p><b>Qué NO tienes que hacer.</b> No compares números ni leas las notas enteras. El número
  aparece al final de cada tarjeta y solo después de que contestes: si no coincide contigo, eso
  es exactamente el hallazgo.</p>
  <div class="example">
    <b>Ejemplo que sirve:</b> «How do we back up the database?» → el texto dice «restic takes an
    encrypted snapshot every night, kept for thirty days» → <b>sí</b>.<br>
    <b>Ejemplo que no sirve:</b> «How do we rotate the restic key?» → el texto dice «backups run
    every night at 03:00» → habla de copias, no de rotar la clave → <b>no</b>.
  </div>
</div>

%s

<div class="footer">
  <h2>Cuando termines las diez</h2>
  <p>Pulsa copiar y pega la tabla en <code>tests/eval/labels.md</code>, sustituyendo la que hay.
  Luego corre <code>python3 tests/eval/calibrate.py</code>: con las diez contesta el acuerdo y
  lista cada desacuerdo; con menos, se niega a publicar nada.</p>
  <button class="copy" id="copy">Copiar la tabla</button>
  <div id="status">0 de 10 contestadas</div>
  <textarea id="out" readonly></textarea>
</div>
</main>
<script>%s</script>
</body></html>""" % (STYLE, cards, SCRIPT % payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Render the calibration sheet")
    parser.add_argument("--out", default=str(SHEET))
    parser.add_argument("--open", default=None,
                        help="also write a copy here, for a browser that cannot read this filesystem")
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
        windows = str(copy).startswith("/mnt/c/")
        command = ["explorer.exe", str(copy).replace("/mnt/c", "C:")] if windows else ["xdg-open", str(copy)]
        try:
            subprocess.Popen(command)
            print("opened with %s" % command[0])
        except OSError as exc:
            print("could not open automatically: %s" % exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
