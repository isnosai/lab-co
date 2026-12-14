# site/ — labco.isnosai.com

The public, non-technical landing page for LAB-CO: what it is, why it exists, the pilot numbers with visual aids, and how to take part. Engineers are pointed to this repository.

Static HTML and CSS, no build step, bilingual on one URL (`?lang=en`; Spanish by default). Everything reads without JavaScript.

## Files

| File | What it is |
|---|---|
| `index.html` | The page. Copy is in paired `<span class="es">` / `<span class="en">` |
| `charts.py` | Fills the data charts in `index.html` from the repository's own data (stdlib only) |
| `labco-open-graph-v2_1200x630.png` | Share image for WhatsApp, LinkedIn, Slack, email |
| `isnos-ai_tokens.css`, `isnos-ai_componentes.css`, `fuentes/`, `isnos*.svg`, favicons | Copied unchanged from the isnosai.com repo (`web/`). Do not edit here: change them there and copy again |

## Numbers

Every figure on the page comes from the pilot report (`docs/pilots/2026-12-13/`), the task metadata, or `docs/taxonomia.md`. The run grids, the judge-agreement dots, the failure-by-category bars and the area targets are generated:

```bash
python3 site/charts.py     # from the repository root; rewrites only the <!-- gen:NAME --> blocks
```

The confidence intervals and cost table are typed in by hand from `docs/pilots/2026-12-13/README.md`. When a new pilot or release lands, update both, and keep the "pilot, not a leaderboard" notice while tasks are drafts (methodology §10.8).

## Preview

```bash
python3 -m http.server 8811 --directory site    # http://localhost:8811/  and  /?lang=en
```

Brand check (from the isnosai.com repo): `CARPETA=../lab-co/site bash .claude/skills/isnos-ui/revisar.sh`.

## Deploy

Live at https://labco.isnosai.com/. Like every isnos ai site, it is deployed only with the vps-infra tools on the Mac mini (D-0012), never with a raw rsync:

```bash
# on the Mac mini
cd ~/Documents/personal/isnos/sitios/labco.isnosai.com && git pull
cd ~/Documents/personal/projects/vps-infra
tools/deploy-site.sh labco.isnosai.com ~/Documents/personal/isnos/sitios/labco.isnosai.com/site        # preview
tools/deploy-site.sh labco.isnosai.com ~/Documents/personal/isnos/sitios/labco.isnosai.com/site --yes  # deploy
```

`*.md` files and everything in `.deployignore` (`charts.py`) are never published.
