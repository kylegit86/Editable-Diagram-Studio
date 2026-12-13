# image-to-editable-diagram

<p>
  <a href="./README.md"><img src="https://img.shields.io/badge/语言-简体中文-64748b?style=flat-square" alt="简体中文" /></a>
  <img src="https://img.shields.io/badge/Language-English-2563eb?style=flat-square" alt="English" />
  <a href="../README_EN.md"><img src="https://img.shields.io/badge/⬅_Studio_Home-Editable--Diagram--Studio-0f172a?style=flat-square" alt="Back" /></a>
</p>

Reconstruct image-based flowcharts, architecture diagrams, and block diagrams into natively editable PowerPoint (`.pptx`) slides styled with a unified theme. Core philosophy: the AI model only inspects the image and writes `spec.json` (structure + semantic roles), leaving styling, rendering, and validation entirely to deterministic scripts.

## Directory Layout
- `SKILL.md` — Core workflow instructions for the AI model
- `references/spec.md` — `spec.json` field reference and theme schema
- `icons/` — Curated catalog of 67 Material Design Icons tailored for chip/hardware design (logic gates, waveforms, FSMs, memory, ICs, boards, etc.) with Chinese/English keywords; `icons/sheet.png` is the preview sheet; see `icons/NOTICE.md` for license details
- `themes/` — Visual themes (`clean-light` / `dark-tech` / `corporate-blue`)
- `examples/` — Reference specs for two real diagrams: `ai-static-verification.json` (vertical flow) and `i2c-test-platform.json` (groups + bus lines + bidirectional arrows, with original PNG); `examples/out/` holds rendered outputs across all three themes
- `scripts/render.py` — `spec.json` → `.pptx` / `.svg` / `.png` renderer with strict validation
- `scripts/imgtools.py` — Image dimensions / coordinate grid overlay / crop & zoom / color picker / side-by-side comparison

## Choosing a Theme
`python scripts/render.py spec.json --out out/ --theme dark-tech`
- `--list-themes` lists available themes; `--theme all` renders all themes into `out/<theme>/`.
- Switch themes by re-running with a different `--theme` without editing `spec.json`. Default theme is `clean-light`.

## Finding Icons
`python scripts/render.py --find-icon clock` (searches icon name, Chinese label, and keywords) or `--list-icons` (full Markdown table, also available in `references/icons.md`).

## Installation
`pip install python-pptx pillow`; for optional PNG raster previews, install LibreOffice + poppler, or `pip install cairosvg`.

## Using with Codex or Other Coding Agents
1. Place this folder inside your project (e.g., `tools/image-to-editable-diagram/`).
2. Add a routing rule in your project's `AGENTS.md`:
   `For tasks converting an image into an editable flowchart/PPTX, read tools/image-to-editable-diagram/SKILL.md completely and follow every step strictly.`
3. Prompt example: `Convert input/xxx.png into an editable pptx using the dark-tech theme and save to out/.`

## Evaluating Quality
Test across 5–10 diverse diagrams and track: verbatim text accuracy, element count parity, coordinate drift, role selection accuracy, and refinement rounds. Whenever a category fails repeatedly, bold the rule in `SKILL.md` or add a check in `render.py`.

## Roadmap
- Embed theme palette colors directly into the `.pptx` slide master theme so manually added shapes in PowerPoint expose the theme palette in the color picker.
