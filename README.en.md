# skill-visual-explainer

[简体中文](./README.md) | **English**

Deeply excavate and compile any single- or multi-Agent Skill repository (`SKILL.md`, `references/*.md`, `agents/*.md`, configs, and Python / JS / TS / Shell scripts) into an **offline, self-contained interactive HTML architecture canvas** plus an **ultra-compact Mermaid / Markdown AI troubleshooting brief**.

> **Core Philosophy: Clean Human–AI Separation & First-Pass Deep Excavation**
> Deterministic Python stdlib scripts handle full-repo line/AST/structure scanning, automatic metadata enrichment, AST line-span backfill, zero-overlap multi-swimlane corridor routing, source snippet packaging, and six-gate verification. The LLM focuses 100% on authoring the structured semantic model `skill_model.json` per [references/model-schema.md](./references/model-schema.md)—never hand-writing HTML/CSS/JS and never collapsing core taxonomies, thinking frameworks, or audit gates into opaque black boxes.

---

## Preview (Self-Hosted Demo: `skill-visual-explainer` Explaining Itself)

### 1. Multi-Swimlane Interactive SVG Canvas (Corridor Routing + Path Simulator)

Supports pan, wheel zoom, fit-to-screen, and a top Path Simulator that highlights active execution paths for concrete scenarios while dimming untouched branches.

![Interactive SVG Flowchart Canvas Preview](./assets/preview-canvas.png)

### 2. Node Inspector Drawer + Side-by-Side Real Source Code Preview

Click any node to open the right-hand inspector showing its engineering rationale, AI vs. deterministic boundary, I/O delta, rule clauses, and failure handling. Click any `file:Lxx-Lyy` or `symbol() [Lxx-Lyy]` chip to preview the real source lines side-by-side on the left.

![Inspector Drawer and Side-by-Side Source Preview](./assets/preview-drawer-source.png)

### 3. Ultra-Compact AI Flow Brief (One-Click Mermaid + Step Table Copy)

Click `📋 AI 流程摘要` in the top bar—or pass `--out-md` at compile time—to get a dense Mermaid diagram and step-by-step causal table ready to paste into other AI agents for rapid debugging.

![AI Brief Modal with Mermaid and Step Table](./assets/preview-ai-brief.png)

---

## Key Features

- **Zero Third-Party Dependencies (100% Python Stdlib + Offline Vanilla Frontend)**
  No pip or npm runtime packages required. Compiled HTML files open offline with a double-click and zero external CDN calls (local `node --check` is optionally invoked during verification to validate inline JS syntax).
- **Deterministic Scanner & Deep Structure Excavation (`scripts/scan_skill_repo.py`)**
  Extracts exact `#/##/###` Markdown line spans, Python AST functions/classes/schemas, JS/TS/Shell symbols, and config keys. Builds a `detail_excavation` manifest surfacing **parallel taxonomy groups (`parallel_groups`)**, **ordered thinking chains (`numbered_lists`)**, **structured slot/contract tables (`structured_tables`)**, **conditional/exemption sections (`conditional_sections`)**, **script audit checks (`script_audit_checks`)**, and noise-filtered high-priority business routing scopes.
- **Logic-to-UI Separation & Corridor Compiler (`scripts/build_visual_html.py` + `scripts/canvas_template.html`)**
  - Fail-fast schema preflight (`validate_model_preflight`) catches key typos and invalid enums before layout;
  - Passing `--inventory` auto-generates View 3 repo cards, backfills exact AST `[Lxx-Lyy]` spans for bare function names, and aggregates per-node `step_fields[]` into the View 2 contract dictionary;
  - Supports multi-swimlane `col: 0` reset with **automatic cross-lane horizontal corridor routing** and `"scenarios": ["*"]` trunk wildcard expansion;
  - Passing `--source-root` embeds real source line slices for clickable preview and generates the compact Mermaid/Markdown AI brief.
- **One-Shot `--verify` Six-Gate Verifier (`scripts/verify_html.py`)**
  Runs six deterministic gates in-process right after compiling: (1) zero external CDN assets; (2) 7-role Design System tokens + `node --check` JS syntax; (3) shape-graded logic completeness & anti-truncation checks; (4) scenario subgraph connectivity from entry nodes & 0-pixel SVG bbox overlap; (5) exact line-range and AST symbol-span truthfulness; (6) 100% coverage of `SKILL.md`, all `references/*.md`, agents, and scripts, **anti-blanket `L1-LN` rejection**, routing scope reconciliation, and `deep_excavation_warnings_count`.

---

## Standard 4-Step Workflow

| Stage | Executor | Responsibility | Output |
| --- | --- | --- | --- |
| **Step 1** | `scan_skill_repo.py` (Deterministic) | Scan repo line spans, AST symbols, deps, routing scopes & 5 `detail_excavation` signals | `/tmp/skill_inventory.json` |
| **Step 2** | Main Agent (AI Understanding) | Read `SKILL.md`, all `references/*.md`, `agents/*.md`, and scripts; align excavation clues & archetype | Swimlane, taxonomy, slot & gate design |
| **Step 3** | Main Agent (Modeling + Self-Check) | Author `skill_model.json` per `references/model-schema.md` and run the 5-question anti-folding check | `/tmp/skill_model.json` |
| **Step 4** | `build_visual_html.py --verify` (Deterministic) | Preflight, enrich, corridor layout, pack source snippets, compile HTML/MD & run all 6 gates | Offline `.html` + optional `.md` brief |

---

## Directory Structure

```text
skill-visual-explainer/
├── SKILL.md                       # Skill entry: 5 deep-excavation principles, 5-question check & 4-step workflow
├── README.md                      # Chinese documentation
├── README.en.md                   # English documentation
├── assets/                        # Preview screenshots (generated by self-explaining this repo)
│   ├── preview-canvas.png
│   ├── preview-drawer-source.png
│   └── preview-ai-brief.png
├── references/
│   └── model-schema.md            # Single source of truth for skill_model.json schema, layout & hard gates
└── scripts/
    ├── scan_skill_repo.py         # Deterministic repo scanner & detail_excavation extractor (stdlib only)
    ├── build_visual_html.py       # Preflight, enrichment, corridor layout, snippet packer & --verify compiler
    ├── canvas_template.html       # 7-role Design System & interactive canvas / drawer / source-preview template
    └── verify_html.py             # 6-gate completeness, connectivity, line-truthfulness & anti-folding verifier
```

---

## Installation

### Option 1: Install via Vercel `skills` CLI (Recommended)

Works with Claude Code, Cursor, Codex, Antigravity, and other Agent Skills–compatible tools:

```bash
npx skills add xue160709/skill-visual-explainer
```

### Option 2: Local Symlink

```bash
git clone https://github.com/xue160709/skill-visual-explainer.git
ln -s "$(pwd)/skill-visual-explainer" ~/.gemini/config/skills/skill-visual-explainer
```

Once installed, simply ask your Agent:
> "Use `skill-visual-explainer` to visually explain `<target-skill-dir>` with its full workflow, branches, contracts, and exact source line ranges."

---

## Quick CLI Usage

```bash
# 1. Deterministically scan target Skill repo & excavation signals
python3 scripts/scan_skill_repo.py <target-skill-dir> --out /tmp/skill_inventory.json

# 2. Compile skill_model.json into offline interactive HTML + compact AI brief and run 6-gate --verify
python3 scripts/build_visual_html.py /tmp/skill_model.json \
  --out docs/skill-visual.html \
  --out-md docs/skill-flow.md \
  --inventory /tmp/skill_inventory.json \
  --source-root <target-skill-dir> \
  --verify

# 3. (Optional) Standalone re-verification of any compiled HTML
python3 scripts/verify_html.py docs/skill-visual.html --inventory /tmp/skill_inventory.json
```
