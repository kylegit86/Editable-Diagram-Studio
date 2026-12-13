# text-to-editable-diagram

<p>
  <a href="./README.md"><img src="https://img.shields.io/badge/语言-简体中文-64748b?style=flat-square" alt="简体中文" /></a>
  <img src="https://img.shields.io/badge/Language-English-2563eb?style=flat-square" alt="English" />
  <a href="../README_EN.md"><img src="https://img.shields.io/badge/⬅_Studio_Home-Editable--Diagram--Studio-0f172a?style=flat-square" alt="Back" /></a>
</p>

Automatically distills complex AI text explanations, codebase architectures, or technical trade-offs into **theme-unified visual diagrams**, exporting them simultaneously into multiple locally editable formats.

This is the second standalone subproject of **Editable-Diagram-Studio**. It is 100% self-contained for independent `.zip` distribution while sharing the exact same visual component library (`themes/*.json`, `role/tone` semantics, and MDI `icons/`) as `image-to-editable-diagram`.

---

## Four Export Formats & Their Roles

A single render command outputs all four deliverables simultaneously (the first three require only the Python standard library; `.pptx` is generated automatically when `python-pptx` is installed):

| Output File | Best For | How to Edit / Interact |
|---|---|---|
| **`diagram.html`** | **Interactive reading + lightweight browser editing** | Open directly in any browser (100% offline):<br>1. **Read Mode**: Click any card, group, or arrow to read its full `detail` explanation;<br>2. **Edit Mode**: Drag to move/resize (connectors follow automatically), double-click to edit text, add/delete cards & arrows, undo (`Ctrl+Z`), and switch across all 3 themes live;<br>3. Export `.svg`, re-import an exported `.svg` to resume editing, or save a new standalone `.html` copy. |
| **`diagram.svg`** | **Crisp vector graphics for docs & web** | Embeds lossless diagram state inside `<metadata id="editable-diagram-state">`; **re-import it into any `diagram.html` later to restore full drag-and-drop editing**. |
| **`diagram.drawio`** | **Deep topology refactoring & architecture maintenance** | Open in Draw.io Desktop, `app.diagrams.net`, or IDE extensions. **MDI vector icons are embedded offline as Data URIs**, with orthogonal connector routing and sticky child icons. |
| **`diagram.pptx`** | **Slide decks & formal presentations** | Open in PowerPoint / WPS / Keynote. Every box, sticky connector, and `a:custGeom` vector icon is a native editable shape. |

---

## Directory Layout

- `SKILL.md` — Workflow instructions for AI coding agents (including two-tier copy distillation rules and layout selection)
- `references/dsl.md` — Coordinate-free logical input specification (`plan.json`)
- `references/icons.md` — Catalog of the 67 built-in MDI icons + **guide for finding & adding custom icons**
- `themes/` — Shared visual themes (`clean-light` / `corporate-blue` / `dark-tech`)
- `icons/` — 67 curated Material Design Icons vector files (Apache 2.0 License; see `icons/NOTICE.md`)
- `examples/` — Runnable examples covering all 4 layout patterns:
  - `fullstack-arch.json` (`layered` architecture)
  - `ai-review-flow.json` (`flow` pipeline with parallel branches)
  - `uvm-vs-python.json` (`comparison` side-by-side columns + summary card)
  - `soc-debug-hub.json` (`hub` central orchestrator)
- `scripts/layout.py` — Deterministic auto-layout engine (`plan.json` → coordinate-complete `spec.json`)
- `scripts/render.py` — Unified multi-format renderer (`.html` / `.svg` / `.drawio` / `.pptx`)
- `scripts/editor_template.html` — Offline interactive reader & whiteboard editor template

---

## Quick Start

### 1. Prerequisites
* For `diagram.html`, `diagram.svg`, and `diagram.drawio`: **Python 3.8+ standard library only** (zero third-party packages required).
* To also generate `diagram.pptx`:
  ```bash
  pip install python-pptx
  ```
  *(If `python-pptx` is not installed, `render.py` prints a notice and skips `.pptx` gracefully while generating the other three formats.)*

### 2. Auto-Layout & Render in One Command

```bash
# Auto-layout plan.json and export all formats in the clean-light theme
python scripts/render.py --plan examples/fullstack-arch.json --out out/fullstack --theme clean-light

# Render across all 3 built-in themes at once
python scripts/render.py --plan examples/fullstack-arch.json --out out/fullstack-all --theme all

# Export specific formats only
python scripts/render.py --plan examples/fullstack-arch.json --out out/fullstack --formats html,svg
```

### 3. Browse Themes & Search Icons

```bash
python scripts/render.py --list-themes
python scripts/render.py --list-icons
python scripts/render.py --find-icon database
```

---

## Icon Library Source & How to Extend It

The 67 built-in icons focus on chip design, embedded systems, and system engineering, sourced from **Material Design Icons (MDI)** (maintained by the Pictogrammers community under the Apache 2.0 License).

If you distribute this Skill to users in other domains, they can find style-compatible icons (as well as the exact MDI set used here) via any of these three sources:

1. **Official MDI Library (Original Source, 7,000+ Icons)**
   * Website: `https://pictogrammers.com/library/mdi/` (GitHub: `Templarian/MaterialDesign-SVG`)
   * Download any `.svg` directly for 100% visual consistency with the built-in set.
2. **Iconify Open-Source Icon Aggregator**
   * Website: `https://icon-sets.iconify.design/`
   * Filter by prefix **`mdi:` (Material Design Icons)** to browse the exact same icon family, or explore 150+ other open-source sets (`carbon`, `lucide`, `tabler`, etc.).
3. **Yesicon (Multi-Language Keyword Search)**
   * Website: `https://yesicon.app/`
   * Supports searching in Chinese or English; filter by **Material Design Icons** to download matching SVGs.

### Adding a New Icon (2 Steps)
> **Technical compatibility note**: `render.py` extracts `<path d="...">` attributes and applies a solid `fill`. Always choose **single-color filled `<path>` SVGs** (all official MDI icons qualify) rather than stroke-only or unmerged `<circle>/<rect>` shapes.

1. Place the downloaded `.svg` into `icons/svg/` (e.g., `my-queue.svg`);
2. Add an entry in `icons/catalog.json`:
   ```json
   "queue": {
     "mdi": "my-queue",
     "zh": "消息队列",
     "tags": "消息队列 queue kafka rabbitmq async"
   }
   ```
   You can then reference `"icon": "queue"` in `plan.json` across HTML, SVG, Draw.io, and PPTX.
