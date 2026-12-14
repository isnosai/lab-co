#!/usr/bin/env python3
"""Fill the data charts of site/index.html from the repository's own data.

Every number drawn by this script comes from:
  - docs/pilots/2026-12-13/summary.json   (runs, criteria passed, failures, judge agreement)
  - tasks/*/metadata.co.json               (criterion categories)
  - docs/taxonomia.md                      (v1.0 targets per practice area, copied below in AREAS)

Usage, from the repository root:  python3 site/charts.py
It rewrites only the blocks between <!-- gen:NAME --> and <!-- /gen:NAME --> markers.
Standard library only.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "site" / "index.html"
SUMMARY = ROOT / "docs" / "pilots" / "2026-12-13" / "summary.json"

MA = "corporate-ma/revisar-cambio-de-control-adquisicion-sas/escenario-01"
LAB = "employment-labor/liquidar-terminaciones-reestructuracion/escenario-01"

MODELS = [  # display order, label, vendor
    ("claude-opus-5-5", "Opus 5.5", "Anthropic"),
    ("gpt-5.5", "GPT-5.5", "OpenAI"),
    ("gemini-4-neon", "Gemini 4 Neon", "Google"),
]

CATEGORIES = {  # metadata category -> (ES, EN)
    "norma": ("Norma: saber qué dice la ley y citarla bien", "Law: know what the law says and cite it right"),
    "analisis": ("Análisis: llegar a la conclusión correcta", "Analysis: reach the right conclusion"),
    "recomendacion": ("Recomendación: decir qué hacer", "Recommendation: say what to do"),
    "formato": ("Formato: entregar lo que se pidió", "Format: deliver what was asked"),
    "calculo": ("Cálculo: hacer bien las cuentas", "Calculation: get the numbers right"),
    "hecho": ("Hecho: encontrar el dato en los documentos", "Fact: find it in the documents"),
    "plazo": ("Plazo: la fecha o el término correcto", "Deadline: the right date or term"),
    "no_alucinacion": ("No inventar: no exigir lo que la ley no exige", "No hallucination: don't invent requirements"),
}

# docs/taxonomia.md, v1.0 targets. (slug, ES, EN, target, not_in_harvey)
AREAS = [
    ("corporate-ma", "Societario y M&A", "Corporate and M&A", 16, False),
    ("employment-labor", "Laboral", "Employment and labor", 16, False),
    ("tax", "Tributario", "Tax", 14, False),
    ("litigation-dispute-resolution", "Litigio", "Litigation", 10, False),
    ("data-privacy-cybersecurity", "Protección de datos", "Data privacy", 10, False),
    ("public-procurement", "Contratación estatal", "Public procurement", 10, True),
    ("corporate-governance", "Gobierno corporativo", "Corporate governance", 8, False),
    ("antitrust-competition", "Libre competencia", "Antitrust", 8, False),
    ("banking-finance", "Bancario y financiero", "Banking and finance", 8, False),
    ("bankruptcy-restructuring", "Insolvencia", "Insolvency", 8, False),
    ("real-estate", "Inmobiliario", "Real estate", 8, False),
    ("constitutional-tutela", "Constitucional (tutela)", "Constitutional (tutela)", 8, True),
    ("arbitration-international-dispute-resolution", "Arbitraje", "Arbitration", 6, False),
    ("energy-natural-resources", "Minero-energético", "Energy and mining", 6, False),
    ("intellectual-property", "Propiedad intelectual", "Intellectual property", 6, False),
    ("administrative-law", "Administrativo", "Administrative law", 6, True),
    ("foreign-exchange", "Cambiario", "Foreign exchange", 4, True),
]

CHECK = '<svg class="visto" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3L13 4.5"/></svg>'


def bi(es: str, en: str) -> str:
    return f'<span class="es">{es}</span><span class="en">{en}</span>'


def pct(x: float, lang: str, nd: int = 1) -> str:
    s = f"{x * 100:.{nd}f}"
    return (s.replace(".", ",") if lang == "es" else s) + "&nbsp;%"


def squares(n: int, ok: int) -> str:
    return "<i></i>" * ok + '<i class="f"></i>' * (n - ok)


def cells(summary: dict) -> dict:
    return {(c["model"], c["task"]): c for c in summary["cells"]}


def runs_block(summary: dict, task: str) -> str:
    by = cells(summary)
    out = []
    for mid, label, vendor in MODELS:
        c = by.get((mid, task))
        out.append('<div class="modelo">')
        out.append(f'<p class="modelo-nombre">{label} <span class="detalle">{vendor}</span></p>')
        if not c:
            cut = sum(1 for x in summary["incomplete"] if x["model"] == mid and x["task"] == task)
            assert cut, (mid, task)
            out.append('<p class="sin-correr nota">' + bi(
                f"Sin resultados: sus {cut} intentos se cortaron cuando se acabó el saldo de la cuenta.",
                f"No results: its {cut} attempts stopped when the account ran out of funds.") + "</p></div>")
            continue
        n = c["n_criteria"]
        out.append('<ol class="corridas">')
        for i, (k, ap) in enumerate(zip(c["criteria_passed"], c["all_pass"]), 1):
            verdict = (f'<span class="veredicto si">{CHECK}{bi("Aprueba", "Passes")}</span>' if ap == 1.0
                       else f'<span class="veredicto">{bi("No aprueba", "Fails")}</span>')
            out.append(
                f'<li><span class="n cifra" aria-hidden="true">{i}</span>'
                f'<span class="sr">{bi(f"Intento {i}:", f"Attempt {i}:")}</span>'
                f'<span class="cuadros" style="--n:{n}" aria-hidden="true">{squares(n, k)}</span>'
                f'<span class="pts cifra">{k}/{n}</span>{verdict}</li>')
        out.append("</ol></div>")
    return "\n".join(out)


def judges_block(summary: dict) -> str:
    j = summary["judge_agreement"]
    n, agree = j["n_verdict_pairs"], round(j["n_verdict_pairs"] * j["raw_agreement"])
    dis = sum(j["disagreements"].values())
    assert agree + dis == n, (agree, dis, n)
    return f'<span class="puntos" style="--n:37" aria-hidden="true">{squares(n, agree)}</span>'


def categories_block(summary: dict) -> str:
    runs = Counter()
    for c in summary["cells"]:
        runs[c["task"]] += c["runs"]
    tot, fail = Counter(), Counter()
    for task, r in runs.items():
        meta = json.loads((ROOT / "tasks" / task / "metadata.co.json").read_text())["criteria_meta"]
        for v in meta.values():
            tot[v["category"]] += r
        for key, k in summary["failures"][task].items():
            fail[meta[key.split(" | ")[0]]["category"]] += k
    order = sorted(tot, key=lambda c: (-fail[c] / tot[c], c))
    top = max(fail[c] / tot[c] for c in tot)
    out = ['<ul class="barras">']
    for c in order:
        rate = fail[c] / tot[c]
        es, en = CATEGORIES[c]
        cls = ' class="destacada"' if rate == top else ""
        k_html, n_html = f'<span class="cifra">{fail[c]}</span>', f'<span class="cifra">{tot[c]}</span>'
        of_es, of_en = f"{k_html} de {n_html}", f"{k_html} of {n_html}"
        out.append(
            f'<li{cls}><span class="etiqueta">{bi(es, en)}</span>'
            f'<span class="pista" aria-hidden="true"><span class="barra" style="--v:{rate / 0.30:.4f}"></span></span>'
            f'<span class="valor"><span class="cifra">{bi(pct(rate, "es"), pct(rate, "en"))}</span> '
            f'<span class="detalle">{bi(of_es, of_en)}</span></span></li>')
    out.append("</ul>")
    total_f, total_n = sum(fail.values()), sum(tot.values())
    out.append(f'<!-- totals: {total_f} failures in {total_n} criterion verdicts -->')
    return "\n".join(out)


def areas_block() -> str:
    pilot = {MA.split("/")[0], LAB.split("/")[0]}
    out = ['<ul class="areas">']
    for slug, es, en, target, co in AREAS:
        have = 1 if slug in pilot else 0
        tag = (' <span class="solo-co">' + bi("solo en LAB-CO", "LAB-CO only") + "</span>") if co else ""
        out.append(
            f'<li><span class="area">{bi(es, en)}{tag}</span>'
            f'<span class="cuadros" aria-hidden="true">{squares(target, have)}</span>'
            # The target counts validated private cases (docs/taxonomia.md), so the draft pilot
            # case is drawn as a square but never counted toward it.
            f'<span class="cifra meta">{target}</span></li>')
    out.append("</ul>")
    assert sum(a[3] for a in AREAS) == 152
    return "\n".join(out)


def allornothing_block(summary: dict) -> str:
    # Two GPT-5.5 M&A attempts scored 42 of 43; both missed only C-015.
    c = cells(summary)[("gpt-5.5", MA)]
    n = c["n_criteria"]
    k = max(x for x in c["criteria_passed"] if x < n)
    assert k == n - 1
    return f'<span class="cuadros grande" style="--n:{n}" aria-hidden="true">{squares(n, k)}</span>'


def main() -> None:
    summary = json.loads(SUMMARY.read_text())
    blocks = {
        "corridas-ma": runs_block(summary, MA),
        "corridas-laboral": runs_block(summary, LAB),
        "todo-o-nada": allornothing_block(summary),
        "jueces": judges_block(summary),
        "categorias": categories_block(summary),
        "areas": areas_block(),
    }
    html = PAGE.read_text()
    for name, body in blocks.items():
        pat = re.compile(rf"(<!-- gen:{name} -->)(.*?)(<!-- /gen:{name} -->)", re.S)
        if not pat.search(html):
            raise SystemExit(f"marker gen:{name} not found in {PAGE}")
        html = pat.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(3)}", html)
    PAGE.write_text(html)
    print("charts updated:", ", ".join(blocks))


if __name__ == "__main__":
    main()
