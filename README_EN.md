# Editable-Diagram-Studio

<p>
  <a href="./README.md"><img src="https://img.shields.io/badge/语言-简体中文-64748b?style=flat-square" alt="简体中文" /></a>
  <img src="https://img.shields.io/badge/Language-English-2563eb?style=flat-square" alt="English" />
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-16a34a?style=flat-square" alt="MIT License" /></a>
</p>

> **Bridging AI-generated visual explanations with native, re-editable engineering deliverables.**

---

## Why This Project?

Conversational AI tools (such as ChatGPT) excel at generating intuitive visual explanations that make complex systems easy to grasp at a glance. However, in real-world engineering and reporting workflows, inline AI graphics suffer from two recurring pain points:

1. **Easy to view, hard to edit**: Often an AI-generated diagram is 90% right, needing only a few wording tweaks or an extra branch—yet static images force you to re-prompt from scratch or settle for screenshots;
2. **Walls of text are hard to digest**: When asking an AI to explain a large codebase or technical architecture, long prose is exhausting to read, while ad-hoc diagramming scripts often produce inconsistent styles across machines and tools.

**Editable-Diagram-Studio** solves both problems by driving **two complementary, self-contained AI Skills** from a **single shared Design System** (curated themes + semantic `role`s + semantic `tone`s + unified vector icons)—delivering clean, ChatGPT-grade visual aesthetics that remain 100% offline-renderable and natively editable.

---

## Two Independent Subprojects Compared

Both subprojects are **completely self-contained** (each bundling its own `themes/`, `icons/`, `scripts/`, and documentation) so they can be zipped and distributed independently across teams and AI coding agents (Antigravity, Claude Code, Codex, Cursor, etc.).

| Subproject | One-Line Positioning | Input | Core Outputs | Typical Use Case |
|---|---|---|---|---|
| **[image-to-editable-diagram](./image-to-editable-diagram/README_EN.md)** | **Image → Editable Diagram** (Reverse Reconstruction) | Screenshot / image of an existing flowchart or block diagram | `.pptx` (native shapes + sticky connectors + vector freeform icons) + `preview.svg/png` | Reconstruct screenshots of AI-generated diagrams into presentation-ready, editable PowerPoint slides |
| **[text-to-editable-diagram](./text-to-editable-diagram/README_EN.md)** | **Text → Editable Diagram** (Forward Synthesis) | Complex prose explanations, codebase architectures, or trade-off comparisons | `diagram.html` (interactive reader + browser whiteboard editor) + `diagram.svg` (with lossless state metadata) + `.drawio` + `.pptx` | Have AI distill complex explanations into structured diagrams automatically, with multi-format export for secondary editing |

---

## Shared Design System (Visual Component Library)

Both Skills enforce the exact same visual specification so every generated diagram shares a cohesive look and feel:

* **Three Built-in Themes** (`themes/*.json`):
  * `clean-light` (clean white canvas with soft group tints—ideal for docs and printing)
  * `corporate-blue` (cool slate canvas with solid accent blocks for clear hierarchy—ideal for formal slide decks)
  * `dark-tech` (deep navy canvas with cyan/emerald/violet highlights—ideal for dashboards and big-screen demos)
* **Semantic Roles (`role`)**: `container` / `group` / `card` / `accent` / `solid` / `plain` / `process` / `output` / `human`
* **Semantic Tones (`tone`)**: `neutral` / `blue` / `green` / `purple` / `orange` / `red`
* **Unified Vector Icon Catalog (`icons/`)**: 67 curated single-color vector icons from **Material Design Icons (MDI)** (Apache 2.0 License), tailored for chip design, embedded systems, and software/system engineering (see each subproject's `icons/NOTICE.md` and `references/icons.md`).

---

## Repository Structure

```text
Editable-Diagram-Studio/
├── README.md                          # Project overview (Simplified Chinese)
├── README_EN.md                       # Project overview (English)
├── LICENSE                            # MIT License
├── AGENTS.md                          # Workspace routing rules for AI coding agents
├── image-to-editable-diagram/         # Subproject 1: Reference image -> Editable PPTX (standalone)
├── text-to-editable-diagram/          # Subproject 2: Text/code explanation -> Auto-layout & multi-format editable diagram (standalone)
└── release/                           # Standalone .zip packages for independent distribution
    ├── image-to-editable-diagram.zip
    └── text-to-editable-diagram.zip
```

---

## Maintenance Notes (TODO / Known Notes)

* **Graceful fallback when `python-pptx` is absent in `image-to-editable-diagram` (noted by Gemini 4)**:
  * Currently `image-to-editable-diagram/scripts/render.py` runs `build_pptx()` unconditionally before `build_svg()`. If `python-pptx` is not installed in the active Python environment, the script exits with an error before generating the zero-dependency `preview.svg`.
  * Per current maintenance policy, `image-to-editable-diagram` is kept untouched for stability; this graceful fallback is already implemented in `text-to-editable-diagram` and can be backported later if needed.
* **Independent Packaging**:
  * Compress `image-to-editable-diagram/` or `text-to-editable-diagram/` individually into `release/` to distribute either Skill without cross-directory dependencies.
