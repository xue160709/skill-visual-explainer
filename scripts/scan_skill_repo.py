#!/usr/bin/env python3
"""Deterministic scanner for Agent Skills repositories (standard library only).

Scans one or more Skill directories / repository roots and emits a single JSON
inventory containing:
  1. Markdown files (SKILL.md, references/*.md, agents/*.md, README.md, docs/*.md)
     with total line span (L1-LN), exact heading section ranges (Lstart-Lend),
     workflow H2 sections, documented schema fields, and conditional/branch clauses.
  2. Python scripts (*.py) with total line span, AST-extracted top-level
     functions/classes + class methods with exact Lstart-Lend ranges, imports split
     into stdlib vs. internal sibling modules vs. third-party libraries, AST-extracted
     TypedDict/dataclass/BaseModel schema definitions, file/DB read-write lineage
     signals, and prioritized control-flow branch signals.
  3. Non-Python scripts (*.js, *.mjs, *.cjs, *.ts, *.tsx, *.sh, *.bash) with exact
     line counts, extracted functions [Lstart-Lend], and control-flow branch signals.
  4. Config / schema / data assets (*.json, *.tsv, *.csv, *.yaml, *.yml, *.toml)
     with exact line counts and JSON Schema / top-level key extraction.
  5. Subagent topology signals: agent definition files (agents/*.md, *.agent.md) and
     subagent/swarm/workflow invocation & messaging points across MD and code.
  6. High-priority branch scopes (high_priority_scopes[]) grouped by file::symbol
     for 100% deterministic branch accounting in skill_model.json / verify_html.py.

Usage:
  python3 scan_skill_repo.py /path/to/skill_or_repo [--out inventory.json]
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    ".pytest_cache",
    ".mypy_cache",
    "dist",
    "build",
    ".next",
    "coverage",
}
STDLIB_NAMES: set[str] = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}
NODE_STDLIB_NAMES = {
    "assert", "async_hooks", "buffer", "child_process", "cluster", "console",
    "constants", "crypto", "dgram", "diagnostics_channel", "dns", "domain",
    "events", "fs", "http", "http2", "https", "inspector", "module", "net",
    "os", "path", "perf_hooks", "process", "punycode", "querystring", "readline",
    "repl", "stream", "string_decoder", "timers", "tls", "trace_events", "tty",
    "url", "util", "v8", "vm", "wasi", "worker_threads", "zlib",
}
OTHER_SCRIPT_EXTS = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".sh", ".bash"}
CONFIG_EXTS = {".json", ".tsv", ".csv", ".yaml", ".yml", ".toml", ".sql"}

CHECK_CALL_RE = re.compile(
    r"""\b(?:check|note|gate|add_check|register_check|record_error)\s*\(\s*["'`]([A-Za-z0-9_\-:.]{3,64})["'`]"""
)
CONDITIONAL_HEADING_RE = re.compile(
    r"(何时|不做|新增|修改|批量|独立验收|回退|打回|异常|降级|可选|豁免|分流|路由|模式|when\s+to|fallback|override|batch|optional|mode)",
    re.I,
)
PARALLEL_SIBLING_RE = re.compile(
    r"^(?:模式\s*[A-Z0-9一二三四]|方案\s*[A-Z0-9一二三四]|方式\s*[A-Z0-9一二三四]|路线\s*[A-Z0-9一二三四]|阶段\s*[A-Z0-9一二三四五六七八九十]|第\s*[0-9一二三四五六七八九十]+\s*[步阶段关层]|Step\s*\d|Phase\s*\d|Stage\s*\d|Gate\s*\d|Option\s*[A-Z0-9]|Mode\s*[A-Z0-9])",
    re.I,
)
PARENT_TAXONOMY_RE = re.compile(
    r"(?:[0-9一二三四五六七八九十]+\s*[大种个]?类|品类|分类|类型|原型|模式|方案|阶段|步骤|工作流|流程|槽位|反模式|门禁|策略|选型|场景|路线|categories|category|types|archetypes|modes|steps|phases|stages|gates|workflow|anti-patterns|patterns)",
    re.I,
)

DOC_BRANCH_RE = re.compile(
    r"(如果|若[^干]|否则|当.{1,20}时|失败|报错|打回|回退|回滚|跳过|豁免|并行|并发|分支|分流|路由|降级|拦截|门禁|子代理|subagent|fallback|retry|reject|branch)",
    re.I,
)

SUBAGENT_CALL_RE = re.compile(
    r"\b(invoke_subagent|define_subagent|send_message|manage_subagents|run_workflow|subagent_type|Task\s*\(|Agent\s*\(|swarm)\b",
    re.I,
)

MD_SUBAGENT_DIRECTIVE_RE = re.compile(
    r"\b(invoke_subagent|define_subagent|run_workflow|subagent_type)\b|(?:派发|委派给?|启动|并行调用).{0,14}(?:子代理|subagent)",
    re.I,
)

SUBAGENT_NAME_PATTERNS = [
    re.compile(r"""(?:TypeName|subagent_type|type_name|agent_type|agent_name)\s*[:=]\s*["'`]([A-Za-z0-9_\-\u4e00-\u9fff]{2,40})["'`]"""),
    re.compile(r"""(?:invoke_subagent|define_subagent)\s*\([^)]*?["'`]([A-Za-z0-9_\-]{2,40})["'`]"""),
]

BUSINESS_ROUTE_RE = re.compile(
    r"\b(mode|route|routing|kind|stage|phase|role|strategy|action|subagent|workflow|archetype|paper_type|skill_type|dispatch)\b",
    re.I,
)

WORKFLOW_H2_HINT_RE = re.compile(
    r"(工作流|流程|步骤|阶段|步[:：\s]|阶段[一二三四五六七八九十\d]|step\s*\d|stage\s*\d|phase\s*\d|workflow|pipeline|walkthrough)",
    re.I,
)

NON_WORKFLOW_H2_RE = re.compile(
    r"^(?:(?:\d+|[一二三四五六七八九十]+)[\.\、\s]+)?("
    r"license|changelog|更新日志|版本历史|致谢|参考链接|附录.*"
    r"|.*(?:红线|原则|准则|禁忌|须知|防呆约束).*"
    r"|核心特性.*|功能特性.*|效果预览.*|目录结构.*|文件结构.*|项目结构.*"
    r"|安装.*|前置条件.*|环境准备.*|环境要求.*|依赖.*|配置说明.*"
    r"|常见问题.*|faq|注意事项.*|何时使用.*|适用场景.*|交付规范.*|输出规范.*"
    r"|when\s+to\s+use|overview|prerequisites|installation|setup"
    r"|.*(?:redlines?|principles?|guidelines?|heuristics?|constraints?|rules?|directory\s+structure|troubleshooting).*"
    r")$",
    re.I,
)


def _is_workflow_h2(title: str) -> bool:
    t = title.strip()
    if WORKFLOW_H2_HINT_RE.search(t):
        return True
    return not bool(NON_WORKFLOW_H2_RE.match(t))

ARTIFACT_STR_RE = re.compile(
    r"([A-Za-z0-9_./\-\*]+\.(?:json|jsonl|sqlite|db|tsv|csv|yaml|yml|md|html))",
    re.I,
)


def iter_files(root: Path):
    if root.is_file():
        yield root
        return
    for p in sorted(root.rglob("*")):
        rel_parts = p.relative_to(root).parts
        if any(
            part in SKIP_DIRS or (part.startswith(".") and part not in {".agents", ".claude", ".codex"})
            for part in rel_parts
        ):
            continue
        if p.is_file():
            yield p


def _find_section_for_line(sections: list[dict[str, Any]], lineno: int) -> str:
    best = "(top-level)"
    for sec in sections:
        if sec["start"] <= lineno <= sec["end"]:
            best = sec["title"]
    return best


def _extract_subagent_names(text: str) -> list[str]:
    names: list[str] = []
    for pat in SUBAGENT_NAME_PATTERNS:
        for m in pat.findall(text):
            val = m.strip()
            if val and val not in names:
                names.append(val)
    return names


def _parse_frontmatter_name(lines: list[str]) -> str | None:
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:35]:
        s = line.strip()
        if s == "---":
            break
        m = re.match(r"^name\s*:\s*['\"]?([^'\"#]+?)['\"]?\s*$", s)
        if m:
            return m.group(1).strip()
    return None


def _extract_md_documented_fields(lines: list[str], rel: str) -> list[dict[str, Any]]:
    """Extract field-like entries from Markdown tables (`| `field_path` | type | desc |`)."""
    fields: list[dict[str, Any]] = []
    seen: set[str] = set()
    in_fence = False
    row_re = re.compile(r"^\|\s*`([A-Za-z_][A-Za-z0-9_.\[\]\-\*]*)`\s*\|\s*([^|]*)\|(?:\s*([^|]*)\|)?")
    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not stripped.startswith("|"):
            continue
        m = row_re.match(stripped)
        if not m:
            continue
        fname = m.group(1).strip()
        if fname.lower() in {"field", "name", "key", "path", "column", "param", "property"}:
            continue
        if fname in seen:
            continue
        seen.add(fname)
        fields.append({
            "field": fname,
            "col2": m.group(2).strip()[:80],
            "col3": (m.group(3) or "").strip()[:120],
            "file": rel,
            "line": idx,
        })
    return fields


def _excavate_markdown_structures(
    lines: list[str], sections: list[dict[str, Any]], rel: str
) -> dict[str, list[dict[str, Any]]]:
    """Excavate fine-grained taxonomies, sibling step/gate groups, numbered frameworks,
    structured tables, and conditional sections inside SKILL.md and references/*.md.
    """
    parallel_groups: list[dict[str, Any]] = []
    conditional_sections: list[dict[str, Any]] = []

    for idx, sec in enumerate(sections):
        lvl = sec["level"]
        if CONDITIONAL_HEADING_RE.search(sec["title"]):
            conditional_sections.append({
                "file": rel,
                "title": sec["title"],
                "level": lvl,
                "span": sec["span"],
            })
        if lvl not in (1, 2):
            continue
        children: list[dict[str, Any]] = []
        for j in range(idx + 1, len(sections)):
            cand = sections[j]
            if cand["start"] > sec["end"] or cand["level"] <= lvl:
                break
            if cand["level"] == lvl + 1:
                children.append({"title": cand["title"], "span": cand["span"]})
        explicit_parallel = len(children) >= 2 and sum(
            1 for c in children if PARALLEL_SIBLING_RE.search(c["title"])
        ) >= max(2, int(len(children) * 0.8))
        taxonomy_parent = (
            len(children) >= 3
            and bool(PARENT_TAXONOMY_RE.search(sec["title"]))
            and not bool(NON_WORKFLOW_H2_RE.match(sec["title"]))
        )
        if explicit_parallel or taxonomy_parent:
            parallel_groups.append({
                "file": rel,
                "parent_title": sec["title"],
                "span": sec["span"],
                "count": len(children),
                "items": children,
            })

    # Excavate numbered inquiry/step lists (>=3 items) and Markdown checklist/slot tables
    numbered_lists: list[dict[str, Any]] = []
    structured_tables: list[dict[str, Any]] = []
    in_fence = False
    num_item_re = re.compile(r"^(\d+)[\.\)]\s+(.+)$")

    cur_list_start = 0
    cur_list_items: list[tuple[int, str]] = []
    cur_table_start = 0
    cur_table_rows: list[tuple[int, list[str]]] = []

    def flush_list(end_ln: int) -> None:
        nonlocal cur_list_start, cur_list_items
        if len(cur_list_items) >= 3:
            numbered_lists.append({
                "file": rel,
                "section": _find_section_for_line(sections, cur_list_start),
                "span": f"L{cur_list_start}-L{end_ln}",
                "count": len(cur_list_items),
                "items_preview": [txt[:72] for _, txt in cur_list_items[:8]],
            })
        cur_list_start = 0
        cur_list_items = []

    def flush_table(end_ln: int) -> None:
        nonlocal cur_table_start, cur_table_rows
        if len(cur_table_rows) >= 3:
            headers = cur_table_rows[0][1]
            # Filter out separator row |---|---|
            data_rows = [
                cells for _, cells in cur_table_rows[1:]
                if not all(re.match(r"^:?-{2,}:?$", c) for c in cells if c)
            ]
            if len(data_rows) >= 2:
                structured_tables.append({
                    "file": rel,
                    "section": _find_section_for_line(sections, cur_table_start),
                    "span": f"L{cur_table_start}-L{end_ln}",
                    "headers": headers[:5],
                    "row_count": len(data_rows),
                    "row_keys": [r[0][:48] for r in data_rows[:10] if r],
                })
        cur_table_start = 0
        cur_table_rows = []

    for idx, raw_line in enumerate(lines, 1):
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            flush_list(idx - 1)
            flush_table(idx - 1)
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        if stripped.startswith("|") and stripped.count("|") >= 2:
            flush_list(idx - 1)
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if not cur_table_rows:
                cur_table_start = idx
            cur_table_rows.append((idx, cells))
            continue
        elif cur_table_rows:
            flush_table(idx - 1)

        m_num = num_item_re.match(stripped)
        if m_num:
            if not cur_list_items:
                cur_list_start = idx
            cur_list_items.append((idx, m_num.group(2).strip()))
        elif stripped.startswith(("#", "---")):
            flush_list(idx - 1)
        elif not stripped:
            continue
        elif cur_list_items and not raw_line.startswith((" ", "\t", "-")):
            flush_list(idx - 1)

    flush_list(len(lines))
    flush_table(len(lines))

    return {
        "parallel_groups": parallel_groups,
        "numbered_lists": numbered_lists,
        "structured_tables": structured_tables,
        "conditional_sections": conditional_sections,
    }


def scan_markdown(
    path: Path, rel: str
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    total = len(lines)
    heads: list[tuple[int, int, str]] = []
    in_fence = False
    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        m = re.match(r"^(#{1,3})\s+(.+)$", line)
        if not in_fence and m:
            heads.append((idx, len(m.group(1)), m.group(2).strip()))

    sections: list[dict[str, Any]] = []
    for i, (ln, level, title) in enumerate(heads):
        end = total
        for j in range(i + 1, len(heads)):
            if heads[j][1] <= level:
                end = heads[j][0] - 1
                break
        sections.append({
            "title": title,
            "level": level,
            "start": ln,
            "end": end,
            "span": f"L{ln}-L{end}",
        })

    parts_lower = {p.lower() for p in path.parts}
    is_agent_def = "agents" in parts_lower or path.name.lower().endswith(".agent.md")
    if path.name == "SKILL.md":
        kind = "skill_entry"
    elif is_agent_def:
        kind = "agent_definition"
    elif "references" in parts_lower:
        kind = "reference"
    else:
        kind = "doc"

    workflow_h2 = [
        {"title": s["title"], "span": s["span"]}
        for s in sections
        if s["level"] == 2 and _is_workflow_h2(s["title"])
    ]

    doc_branches: list[dict[str, Any]] = []
    subagent_invocations: list[dict[str, Any]] = []
    in_fence = False
    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not stripped:
            continue
        if kind in {"skill_entry", "reference", "agent_definition"} and DOC_BRANCH_RE.search(stripped):
            doc_branches.append({
                "file": rel,
                "line": idx,
                "span": f"L{idx}-L{idx}",
                "section": _find_section_for_line(sections, idx),
                "snippet": stripped[:160],
            })
        if kind in {"skill_entry", "agent_definition"} and MD_SUBAGENT_DIRECTIVE_RE.search(stripped):
            subagent_invocations.append({
                "file": rel,
                "line": idx,
                "span": f"L{idx}-L{idx}",
                "context": _find_section_for_line(sections, idx),
                "targets": _extract_subagent_names(stripped),
                "snippet": stripped[:180],
            })

    agent_def: dict[str, Any] | None = None
    if is_agent_def:
        agent_def = {
            "name": _parse_frontmatter_name(lines) or path.stem,
            "file": rel,
            "span": f"L1-L{total}",
        }

    excavated = (
        _excavate_markdown_structures(lines, sections, rel)
        if kind in {"skill_entry", "reference", "agent_definition"}
        else {"parallel_groups": [], "numbered_lists": [], "structured_tables": [], "conditional_sections": []}
    )

    md_info = {
        "file": rel,
        "kind": kind,
        "lines": total,
        "span": f"L1-L{total}",
        "sections": sections,
        "workflow_h2_sections": workflow_h2 if kind == "skill_entry" else [],
        "documented_fields": _extract_md_documented_fields(lines, rel),
        "excavated_structures": excavated,
    }
    return md_info, doc_branches, subagent_invocations, agent_def


def _safe_unparse(node: ast.AST, limit: int = 110) -> str:
    try:
        text = ast.unparse(node)
    except Exception:
        text = type(node).__name__
    text = " ".join(text.split())
    return text[:limit]


def _extract_python_schemas(tree: ast.Module, rel: str) -> list[dict[str, Any]]:
    """Extract TypedDict, @dataclass, Pydantic BaseModel, and SCHEMA/REQUIRED_* constants."""
    schemas: list[dict[str, Any]] = []
    schema_bases = {"TypedDict", "BaseModel"}

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            base_names = {_safe_unparse(b, 40).split(".")[-1] for b in node.bases}
            dec_names = {_safe_unparse(d, 40).split("(")[0].split(".")[-1] for d in node.decorator_list}
            if (base_names & schema_bases) or ("dataclass" in dec_names):
                fields: list[dict[str, str]] = []
                for stmt in node.body:
                    if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                        fields.append({
                            "name": stmt.target.id,
                            "type": _safe_unparse(stmt.annotation, 80),
                        })
                if fields:
                    end = getattr(node, "end_lineno", node.lineno)
                    schemas.append({
                        "file": rel,
                        "name": node.name,
                        "kind": "dataclass" if "dataclass" in dec_names else next(iter(base_names & schema_bases)),
                        "span": f"L{node.lineno}-L{end}",
                        "fields": fields,
                    })
        elif isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and re.search(r"(SCHEMA|REQUIRED_FIELDS|REQUIRED_KEYS|FIELD_SPEC)", tgt.id):
                    keys: list[str] = []
                    if isinstance(node.value, ast.Dict):
                        keys = [k.value for k in node.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
                    elif isinstance(node.value, (ast.Set, ast.List, ast.Tuple)):
                        keys = [e.value for e in node.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                    if keys:
                        end = getattr(node, "end_lineno", node.lineno)
                        schemas.append({
                            "file": rel,
                            "name": tgt.id,
                            "kind": "constant_keys",
                            "span": f"L{node.lineno}-L{end}",
                            "fields": [{"name": k, "type": "key"} for k in keys],
                        })
    return schemas


def _extract_python_io_signals(tree: ast.Module) -> dict[str, list[str]]:
    reads: set[str] = set()
    writes: set[str] = set()
    cli_flags: list[str] = []
    artifacts: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            for m in ARTIFACT_STR_RE.findall(node.value):
                artifacts.add(m)
        if isinstance(node, ast.Call):
            fn = _safe_unparse(node.func, 80)
            if fn.endswith(("read_text", "read_bytes", "json.load", "json.loads", "sqlite3.connect", "csv.reader", "csv.DictReader")):
                reads.add(fn.split(".")[-1])
            elif fn.endswith(("write_text", "write_bytes", "json.dump", "csv.writer", "csv.DictWriter")):
                writes.add(fn.split(".")[-1])
            elif fn == "open" and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
                mode = str(node.args[1].value)
                if any(ch in mode for ch in ("w", "a", "x")):
                    writes.add(f"open({mode})")
                else:
                    reads.add(f"open({mode})")
            elif fn.endswith("add_argument") and node.args:
                first_arg = node.args[0]
                if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                    if first_arg.value not in cli_flags:
                        cli_flags.append(first_arg.value)

    return {
        "read_ops": sorted(reads),
        "write_ops": sorted(writes),
        "cli_flags": cli_flags,
        "artifact_patterns": sorted(artifacts)[:25],
    }


def _classify_branch_priority(kind: str, cond: str) -> str:
    """Only promote genuine multi-way business/routing decisions to high priority.

    Low-level defensive guards (`except`, `raise`, `return 1`, `add_argument`) remain
    recorded as `normal` branches so `high_priority_scopes` reflects real architecture
    routing rather than forcing boilerplate accounting.
    """
    if kind == "match":
        return "high"
    if kind == "if_elif" and BUSINESS_ROUTE_RE.search(cond):
        if not cond.startswith(("isinstance(", "hasattr(")):
            return "high"
    return "normal"


def _iter_scope_nodes(stmts: list[ast.stmt]):
    """Yield AST nodes within `stmts` without descending into nested function or class defs."""
    stack: list[ast.AST] = list(reversed(stmts))
    while stack:
        cur = stack.pop()
        yield cur
        for child in reversed(list(ast.iter_child_nodes(cur))):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            stack.append(child)


def _collect_python_scopes(tree: ast.Module, total_lines: int) -> list[tuple[str, str, list[ast.stmt], bool]]:
    """Return `(scope_name, span, direct_stmts, register_symbol)` across module, classes, and functions."""
    scopes: list[tuple[str, str, list[ast.stmt], bool]] = []

    def visit_fn(fn_node: ast.FunctionDef | ast.AsyncFunctionDef, prefix: str = "") -> None:
        fq_name = f"{prefix}.{fn_node.name}" if prefix else fn_node.name
        end = getattr(fn_node, "end_lineno", fn_node.lineno)
        scopes.append((fq_name, f"L{fn_node.lineno}-L{end}", fn_node.body, True))
        for stmt in _iter_scope_nodes(fn_node.body):
            # Check direct child statements of blocks inside fn_node for nested defs
            for child in ast.iter_child_nodes(stmt):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    visit_fn(child, fq_name)
        for direct in fn_node.body:
            if isinstance(direct, (ast.FunctionDef, ast.AsyncFunctionDef)):
                visit_fn(direct, fq_name)

    top_exec_stmts: list[ast.stmt] = []
    for idx, top in enumerate(tree.body):
        if isinstance(top, (ast.FunctionDef, ast.AsyncFunctionDef)):
            visit_fn(top)
        elif isinstance(top, ast.ClassDef):
            c_end = getattr(top, "end_lineno", top.lineno)
            non_methods = [s for s in top.body if not isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
            scopes.append((top.name, f"L{top.lineno}-L{c_end}", non_methods, True))
            for item in top.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    visit_fn(item, top.name)
        elif isinstance(top, (ast.Import, ast.ImportFrom)):
            continue
        elif idx == 0 and isinstance(top, ast.Expr) and isinstance(top.value, ast.Constant) and isinstance(top.value.value, str):
            # Module docstring
            continue
        else:
            top_exec_stmts.append(top)

    if top_exec_stmts:
        s_ln = getattr(top_exec_stmts[0], "lineno", 1)
        e_ln = max(getattr(s, "end_lineno", getattr(s, "lineno", total_lines)) for s in top_exec_stmts)
        scopes.append(("<module>", f"L{s_ln}-L{e_ln}", top_exec_stmts, False))

    # Deduplicate nested function visits while preserving order
    seen_names: set[tuple[str, str]] = set()
    deduped: list[tuple[str, str, list[ast.stmt], bool]] = []
    for item in scopes:
        key = (item[0], item[1])
        if key not in seen_names:
            seen_names.add(key)
            deduped.append(item)
    return deduped


def _extract_python_branches(
    scopes: list[tuple[str, str, list[ast.stmt], bool]], rel: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    branches: list[dict[str, Any]] = []
    subagent_invocations: list[dict[str, Any]] = []

    for scope_name, scope_span, body, _ in scopes:
        if not body:
            continue
        for node in _iter_scope_nodes(body):
            lineno = getattr(node, "lineno", None)
            end_lineno = getattr(node, "end_lineno", lineno)
            if lineno is None:
                continue

            if isinstance(node, ast.If):
                cond = _safe_unparse(node.test)
                if cond in {'__name__ == "__main__"', "__name__ == '__main__'"}:
                    # Still inspect body of `if __name__ == "__main__":` for CLI/top-level branches
                    continue
                kind = "if_elif" if node.orelse else "if"
                branches.append({
                    "file": rel,
                    "symbol": scope_name,
                    "symbol_span": scope_span,
                    "kind": kind,
                    "priority": _classify_branch_priority(kind, cond),
                    "span": f"L{lineno}-L{end_lineno}",
                    "condition": cond,
                })
            elif hasattr(ast, "Match") and isinstance(node, ast.Match):
                subj = _safe_unparse(node.subject)
                cond = f"match {subj} ({len(node.cases)} cases)"
                branches.append({
                    "file": rel,
                    "symbol": scope_name,
                    "symbol_span": scope_span,
                    "kind": "match",
                    "priority": "high",
                    "span": f"L{lineno}-L{end_lineno}",
                    "condition": cond,
                })
            elif isinstance(node, ast.ExceptHandler):
                exc_type = _safe_unparse(node.type) if node.type else "Exception"
                branches.append({
                    "file": rel,
                    "symbol": scope_name,
                    "symbol_span": scope_span,
                    "kind": "except",
                    "priority": "normal",
                    "span": f"L{lineno}-L{end_lineno}",
                    "condition": f"except {exc_type}",
                })
            elif isinstance(node, ast.Raise):
                exc_expr = _safe_unparse(node.exc) if node.exc else "re-raise"
                branches.append({
                    "file": rel,
                    "symbol": scope_name,
                    "symbol_span": scope_span,
                    "kind": "raise",
                    "priority": "normal",
                    "span": f"L{lineno}-L{end_lineno}",
                    "condition": f"raise {exc_expr}",
                })
            elif isinstance(node, ast.Return) and node.value is not None:
                if isinstance(node.value, ast.Constant) and node.value.value in (False, 1, 2):
                    branches.append({
                        "file": rel,
                        "symbol": scope_name,
                        "symbol_span": scope_span,
                        "kind": "fail_return",
                        "priority": "normal",
                        "span": f"L{lineno}-L{end_lineno}",
                        "condition": f"return {node.value.value!r}",
                    })
            elif isinstance(node, ast.Call):
                call_str = _safe_unparse(node, limit=160)
                func_str = _safe_unparse(node.func, limit=80)
                if func_str.endswith("add_subparsers"):
                    branches.append({
                        "file": rel,
                        "symbol": scope_name,
                        "symbol_span": scope_span,
                        "kind": "cli_subcommand",
                        "priority": "high",
                        "span": f"L{lineno}-L{end_lineno}",
                        "condition": call_str,
                    })
                elif func_str.endswith("add_argument"):
                    branches.append({
                        "file": rel,
                        "symbol": scope_name,
                        "symbol_span": scope_span,
                        "kind": "cli_option",
                        "priority": "normal",
                        "span": f"L{lineno}-L{end_lineno}",
                        "condition": call_str,
                    })
                fn_tail = func_str.split(".")[-1]
                kw_names = {kw.arg for kw in node.keywords if kw.arg}
                if (
                    fn_tail in {"invoke_subagent", "define_subagent", "send_message", "manage_subagents", "run_workflow", "swarm", "Task", "Agent"}
                    or bool(kw_names & {"subagent_type", "agent_name", "TypeName"})
                ):
                    subagent_invocations.append({
                        "file": rel,
                        "line": lineno,
                        "span": f"L{lineno}-L{end_lineno}",
                        "context": scope_name,
                        "targets": _extract_subagent_names(call_str),
                        "snippet": call_str,
                    })

    seen: set[tuple[str, str, str]] = set()
    uniq_branches: list[dict[str, Any]] = []
    for b in sorted(branches, key=lambda x: int(x["span"].split("-")[0][1:])):
        key = (b["file"], b["span"], b["kind"])
        if key not in seen:
            seen.add(key)
            uniq_branches.append(b)
    return uniq_branches, subagent_invocations


def scan_python(
    path: Path, rel: str, local_stems: set[str]
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    src = path.read_text(encoding="utf-8", errors="replace")
    total = len(src.splitlines())
    doc = ""
    symbols: dict[str, str] = {}
    imports: set[str] = set()
    branches: list[dict[str, Any]] = []
    subagent_invocations: list[dict[str, Any]] = []
    schemas: list[dict[str, Any]] = []
    io_signals: dict[str, list[str]] = {"read_ops": [], "write_ops": [], "cli_flags": [], "artifact_patterns": []}

    try:
        tree = ast.parse(src)
        raw_doc = (ast.get_docstring(tree) or "").strip()
        doc = " ".join(raw_doc.splitlines()[:2])[:220]
        scopes = _collect_python_scopes(tree, total)
        for s_name, s_span, _, reg_sym in scopes:
            if reg_sym and "." not in s_name.split(".", 1)[-1]:
                symbols[s_name] = s_span
            elif reg_sym:
                symbols[s_name] = s_span
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.module and node.level == 0:
                    imports.add(node.module.split(".")[0])
        schemas = _extract_python_schemas(tree, rel)
        io_signals = _extract_python_io_signals(tree)
        branches, subagent_invocations = _extract_python_branches(scopes, rel)
        if any(b["symbol"] == "<module>" for b in branches) or any(inv["context"] == "<module>" for inv in subagent_invocations):
            for s_name, s_span, _, _ in scopes:
                if s_name == "<module>":
                    symbols["<module>"] = s_span
    except SyntaxError as exc:
        doc = f"[SyntaxError: {exc}]"

    audit_checks: list[dict[str, str]] = []
    for idx, line in enumerate(src.splitlines(), 1):
        for m_chk in CHECK_CALL_RE.finditer(line):
            audit_checks.append({"name": m_chk.group(1), "line": f"L{idx}"})

    std_libs = sorted(m for m in imports if m in STDLIB_NAMES)
    internal_mods = sorted(m for m in imports if m not in STDLIB_NAMES and m in local_stems)
    third_party = sorted(m for m in imports if m not in STDLIB_NAMES and m not in local_stems)
    is_test = path.name.startswith("test_") or path.name.endswith("_test.py")

    py_info = {
        "file": rel,
        "is_test": is_test,
        "lines": total,
        "span": f"L1-L{total}",
        "doc": doc,
        "third_party_libs": third_party,
        "std_libs": std_libs,
        "internal_modules": internal_mods,
        "symbols": symbols,
        "io_signals": io_signals,
        "schema_count": len(schemas),
        "audit_checks": audit_checks,
    }
    return py_info, branches, subagent_invocations, schemas


def _strip_code_literals_and_comments(line: str, is_shell: bool) -> str:
    """Replace string literal contents and trailing comments so brace counting never misfires."""
    out: list[str] = []
    quote: str | None = None
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if quote is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if is_shell and ch == "#" and (i == 0 or line[i - 1].isspace()):
            break
        if not is_shell and ch == "/" and i + 1 < n and line[i + 1] == "/":
            break
        if ch in ("'", '"', "`"):
            quote = ch
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _find_brace_block_end(lines: list[str], start_idx_0: int, is_shell: bool = False) -> int:
    """Best-effort brace block end line (1-indexed) ignoring string literals and comments."""
    depth = 0
    saw_open = False
    for i in range(start_idx_0, len(lines)):
        cleaned = _strip_code_literals_and_comments(lines[i], is_shell=is_shell)
        for ch in cleaned:
            if ch == "{":
                depth += 1
                saw_open = True
            elif ch == "}":
                depth -= 1
                if saw_open and depth <= 0:
                    return i + 1
    return min(start_idx_0 + 25, len(lines))


def _classify_js_imports(imports: list[str]) -> tuple[list[str], list[str], list[str]]:
    std_libs: list[str] = []
    internal_mods: list[str] = []
    third_party: list[str] = []
    for imp in imports:
        if imp.startswith("node:"):
            if imp not in std_libs:
                std_libs.append(imp)
        elif imp.split("/")[0] in NODE_STDLIB_NAMES:
            if imp not in std_libs:
                std_libs.append(imp)
        elif imp.startswith((".", "/")):
            if imp not in internal_mods:
                internal_mods.append(imp)
        else:
            pkg = "/".join(imp.split("/")[:2]) if imp.startswith("@") else imp.split("/")[0]
            if pkg not in third_party:
                third_party.append(pkg)
    return sorted(std_libs), sorted(internal_mods), sorted(third_party)


def scan_other_script(
    path: Path, rel: str
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan JS / TS / Shell scripts for functions, imports, audit checks, enum sets, branches, and subagents."""
    raw_text = path.read_text(encoding="utf-8", errors="replace")
    lines = raw_text.splitlines()
    total = len(lines)
    ext = path.suffix.lower()
    symbols: dict[str, str] = {}
    fn_ranges: list[tuple[str, int, int]] = []
    branches: list[dict[str, Any]] = []
    invocations: list[dict[str, Any]] = []
    imports: list[str] = []
    audit_checks: list[dict[str, str]] = []
    enum_sets: list[dict[str, Any]] = []

    is_shell = ext in {".sh", ".bash"}
    default_scope = "(script)" if is_shell else "(module)"
    js_fn_re = re.compile(
        r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\("
        r"|^(?:export\s+)?(?:const|let)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>"
    )
    sh_fn_re = re.compile(r"^(?:function\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\(\)\s*\{?")

    if not is_shell:
        # Extract top-level `const UPPER_SET = new Set(["a", "b"])` or `const UPPER_LIST = ["a", "b"]`
        for m_set in re.finditer(
            r"(?:export\s+)?const\s+([A-Z][A-Z0-9_]{2,})\s*=\s*(?:new\s+Set\s*\(\s*)?\[([^\]]{4,1200})\]",
            raw_text,
            re.S,
        ):
            vals = re.findall(r"""["'`]([A-Za-z0-9_\-:.]{2,48})["'`]""", m_set.group(2))
            if len(vals) >= 2:
                line_start = raw_text[: m_set.start()].count("\n") + 1
                line_end = raw_text[: m_set.end()].count("\n") + 1
                enum_sets.append({
                    "file": rel,
                    "name": m_set.group(1),
                    "span": f"L{line_start}-L{line_end}",
                    "count": len(vals),
                    "values": vals[:30],
                })

    # Pass 1: collect function line spans and imports
    for idx0, line in enumerate(lines):
        lineno = idx0 + 1
        stripped = line.strip()
        if not stripped or stripped.startswith(("#!", "//")) or (is_shell and stripped.startswith("#")):
            continue
        if is_shell:
            m_fn = sh_fn_re.match(stripped)
            if m_fn:
                fn_name = m_fn.group(1)
                end_ln = _find_brace_block_end(lines, idx0, is_shell=True)
                symbols[fn_name] = f"L{lineno}-L{end_ln}"
                fn_ranges.append((fn_name, lineno, end_ln))
        else:
            m_imp = re.match(r"""^import\s+.*?from\s+['"]([^'"]+)['"]""", stripped)
            if not m_imp:
                m_imp = re.search(r"""\brequire\s*\(\s*['"]([^'"]+)['"]\s*\)""", stripped)
            if m_imp and m_imp.group(1) not in imports:
                imports.append(m_imp.group(1))
            m_fn = js_fn_re.match(stripped)
            if m_fn:
                fn_name = m_fn.group(1) or m_fn.group(2)
                end_ln = _find_brace_block_end(lines, idx0, is_shell=False)
                symbols[fn_name] = f"L{lineno}-L{end_ln}"
                fn_ranges.append((fn_name, lineno, end_ln))

    def _enclosing_scope(ln: int) -> tuple[str, str]:
        best_name = default_scope
        best_span = f"L1-L{total}"
        best_len = total + 1
        for fn_name, s_ln, e_ln in fn_ranges:
            if s_ln <= ln <= e_ln and (e_ln - s_ln) < best_len:
                best_name = fn_name
                best_span = f"L{s_ln}-L{e_ln}"
                best_len = e_ln - s_ln
        return best_name, best_span

    # Pass 2: collect branches, audit checks, and subagent invocations with accurate enclosing scope
    for idx0, line in enumerate(lines):
        lineno = idx0 + 1
        stripped = line.strip()
        if not stripped or stripped.startswith(("#!", "//")) or (is_shell and stripped.startswith("#")):
            continue
        sc_name, sc_span = _enclosing_scope(lineno)

        for m_chk in CHECK_CALL_RE.finditer(stripped):
            audit_checks.append({"name": m_chk.group(1), "line": f"L{lineno}", "symbol": sc_name})

        if is_shell:
            if re.match(r"^(if|elif|case)\b", stripped) or re.search(r"\bexit\s+[1-9]\d*\b", stripped):
                kind = "fail_return" if "exit " in stripped else ("match" if stripped.startswith("case") else "if_elif")
                branches.append({
                    "file": rel,
                    "symbol": sc_name,
                    "symbol_span": sc_span,
                    "kind": kind,
                    "priority": "high" if kind == "match" else _classify_branch_priority(kind, stripped),
                    "span": f"L{lineno}-L{lineno}",
                    "condition": stripped[:110],
                })
        else:
            if re.match(r"^(if|else\s+if|switch|catch|throw)\b", stripped):
                kind = (
                    "raise" if stripped.startswith("throw")
                    else ("except" if stripped.startswith("catch")
                          else ("match" if stripped.startswith("switch") else "if_elif"))
                )
                prio = _classify_branch_priority(kind, stripped)
                if prio == "normal" and re.search(r"\.(?:expectations|flags|modes|features)\.has\s*\(", stripped):
                    prio = "high"
                branches.append({
                    "file": rel,
                    "symbol": sc_name,
                    "symbol_span": sc_span,
                    "kind": kind,
                    "priority": prio,
                    "span": f"L{lineno}-L{lineno}",
                    "condition": stripped[:110],
                })

        if SUBAGENT_CALL_RE.search(stripped):
            invocations.append({
                "file": rel,
                "line": lineno,
                "span": f"L{lineno}-L{lineno}",
                "context": sc_name,
                "targets": _extract_subagent_names(stripped),
                "snippet": stripped[:180],
            })

    std_libs, internal_mods, third_party = ([], [], []) if is_shell else _classify_js_imports(imports)
    is_test = ".test." in path.name or ".spec." in path.name or path.name.startswith("test_")
    info = {
        "file": rel,
        "ext": ext,
        "is_test": is_test,
        "lines": total,
        "span": f"L1-L{total}",
        "imports": imports,
        "std_libs": std_libs,
        "internal_modules": internal_mods,
        "third_party_libs": third_party,
        "symbols": symbols,
        "audit_checks": audit_checks,
        "enum_sets": enum_sets,
    }
    return info, branches, invocations


def scan_config(path: Path, rel: str) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    invocations: list[dict[str, Any]] = []
    schemas: list[dict[str, Any]] = []
    top_keys: list[str] = []
    ext = path.suffix.lower()
    is_workflow_cfg = any(tok in path.name.lower() for tok in ("workflow", "agent", "swarm", "plugin"))
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
        lines = raw.splitlines()
        total = len(lines)
        if is_workflow_cfg:
            for idx, line in enumerate(lines, 1):
                stripped = line.strip()
                if stripped and SUBAGENT_CALL_RE.search(stripped):
                    targets = _extract_subagent_names(stripped)
                    if targets:
                        invocations.append({
                            "file": rel,
                            "line": idx,
                            "span": f"L{idx}-L{idx}",
                            "context": path.name,
                            "targets": targets,
                            "snippet": stripped[:180],
                        })
        if ext in {".yaml", ".yml", ".toml"}:
            for line in lines[:120]:
                m_yk = re.match(r"^([A-Za-z_][A-Za-z0-9_\-]*)\s*[:=]", line)
                if m_yk and m_yk.group(1) not in top_keys:
                    top_keys.append(m_yk.group(1))
        elif ext == ".json" and len(raw) < 2_000_000:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    top_keys = list(parsed.keys())[:30]
                    props = parsed.get("properties")
                    if isinstance(props, dict) and props:
                        schemas.append({
                            "file": rel,
                            "name": parsed.get("title") or path.stem,
                            "kind": "json_schema",
                            "span": f"L1-L{total}",
                            "fields": [
                                {
                                    "name": k,
                                    "type": str(v.get("type", "any")) if isinstance(v, dict) else "any",
                                }
                                for k, v in props.items()
                            ],
                        })
            except Exception:
                pass
    except OSError:
        total = 0

    return {
        "file": rel,
        "ext": ext,
        "lines": total,
        "span": f"L1-L{total}",
        "top_keys": top_keys[:30],
    }, invocations, schemas


def _build_high_priority_scopes(code_branches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group high-priority code branches by file::symbol so models & verifiers can reconcile 100% cleanly."""
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for b in code_branches:
        if b.get("priority") != "high":
            continue
        key = (b["file"], b["symbol"])
        if key not in grouped:
            grouped[key] = {
                "scope": f"{b['file']}::{b['symbol']}",
                "file": b["file"],
                "symbol": b["symbol"],
                "span": b.get("symbol_span", b["span"]),
                "high_branch_count": 0,
                "kinds": set(),
                "samples": [],
            }
        entry = grouped[key]
        entry["high_branch_count"] += 1
        entry["kinds"].add(b["kind"])
        if len(entry["samples"]) < 4:
            entry["samples"].append(f"{b['span']} {b['kind']}: {b['condition']}")

    out = []
    for entry in grouped.values():
        entry["kinds"] = sorted(entry["kinds"])
        out.append(entry)
    return sorted(out, key=lambda x: (x["file"], x["span"]))


def scan_root(root: Path, include_tests: bool = False) -> dict[str, Any]:
    root = root.resolve()
    all_files = list(iter_files(root))
    local_stems = {p.stem for p in all_files if p.suffix == ".py"}

    markdown_files = []
    python_scripts = []
    other_scripts = []
    config_files = []
    doc_branches: list[dict[str, Any]] = []
    code_branches: list[dict[str, Any]] = []
    subagent_defs: list[dict[str, Any]] = []
    subagent_invocations: list[dict[str, Any]] = []
    schema_definitions: list[dict[str, Any]] = []

    for p in all_files:
        rel = str(p.relative_to(root)) if root.is_dir() else p.name
        ext = p.suffix.lower()
        if ext == ".md":
            md_info, d_branches, s_invs, a_def = scan_markdown(p, rel)
            markdown_files.append(md_info)
            doc_branches.extend(d_branches)
            subagent_invocations.extend(s_invs)
            if a_def:
                subagent_defs.append(a_def)
        elif ext == ".py":
            info, c_branches, s_invs, py_schemas = scan_python(p, rel, local_stems)
            if include_tests or not info["is_test"]:
                python_scripts.append(info)
                code_branches.extend(c_branches)
                subagent_invocations.extend(s_invs)
                schema_definitions.extend(py_schemas)
        elif ext in OTHER_SCRIPT_EXTS:
            s_info, o_branches, s_invs = scan_other_script(p, rel)
            if include_tests or not s_info["is_test"]:
                other_scripts.append(s_info)
                code_branches.extend(o_branches)
                subagent_invocations.extend(s_invs)
        elif ext in CONFIG_EXTS:
            cfg_info, s_invs, cfg_schemas = scan_config(p, rel)
            config_files.append(cfg_info)
            subagent_invocations.extend(s_invs)
            schema_definitions.extend(cfg_schemas)

    all_third_party = sorted(
        {lib for s in python_scripts for lib in s["third_party_libs"]}
        | {lib for s in other_scripts for lib in s.get("third_party_libs", [])}
    )
    detected_subagents = sorted(
        {d["name"] for d in subagent_defs}
        | {t for inv in subagent_invocations for t in inv.get("targets", [])}
    )
    high_priority_scopes = _build_high_priority_scopes(code_branches)

    parallel_groups: list[dict[str, Any]] = []
    numbered_lists: list[dict[str, Any]] = []
    structured_tables: list[dict[str, Any]] = []
    conditional_sections: list[dict[str, Any]] = []
    for md in markdown_files:
        ex = md.get("excavated_structures") or {}
        parallel_groups.extend(ex.get("parallel_groups") or [])
        numbered_lists.extend(ex.get("numbered_lists") or [])
        structured_tables.extend(ex.get("structured_tables") or [])
        conditional_sections.extend(ex.get("conditional_sections") or [])

    script_audit_checks: list[dict[str, Any]] = []
    script_enum_sets: list[dict[str, Any]] = []
    for sc in [*python_scripts, *other_scripts]:
        chks = sc.get("audit_checks") or []
        es_list = sc.get("enum_sets") or []
        if chks or es_list:
            script_audit_checks.append({
                "file": sc["file"],
                "check_count": len(chks),
                "checks": chks,
                "enum_sets": {es["name"]: es["values"] for es in es_list if es.get("name")},
            })
        script_enum_sets.extend(es_list)

    return {
        "root": str(root),
        "summary": {
            "markdown_count": len(markdown_files),
            "python_count": len(python_scripts),
            "other_script_count": len(other_scripts),
            "config_count": len(config_files),
            "third_party_libs": all_third_party,
            "schema_definition_count": len(schema_definitions),
            "code_branch_count": len(code_branches),
            "high_priority_scope_count": len(high_priority_scopes),
            "doc_branch_count": len(doc_branches),
            "parallel_group_count": len(parallel_groups),
            "numbered_list_count": len(numbered_lists),
            "structured_table_count": len(structured_tables),
            "script_audit_check_count": sum(x["check_count"] for x in script_audit_checks),
            "subagent_definition_count": len(subagent_defs),
            "subagent_invocation_count": len(subagent_invocations),
            "detected_subagents": detected_subagents,
        },
        "markdown_files": markdown_files,
        "python_scripts": python_scripts,
        "other_scripts": other_scripts,
        "config_files": config_files,
        "schema_definitions": schema_definitions,
        "detail_excavation": {
            "parallel_groups": parallel_groups,
            "numbered_lists": numbered_lists,
            "structured_tables": structured_tables,
            "conditional_sections": conditional_sections,
            "script_audit_checks": script_audit_checks,
            "script_enum_sets": script_enum_sets,
        },
        "branch_signals": {
            "code_branches": code_branches,
            "high_priority_scopes": high_priority_scopes,
            "doc_branches": doc_branches,
        },
        "subagents": {
            "definitions": subagent_defs,
            "invocations": subagent_invocations,
            "detected_names": detected_subagents,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Scan a Skill directory or repo for exact line ranges, schemas, branches, subagents, and dependencies."
    )
    ap.add_argument("target", type=Path, help="Path to Skill directory or repository root")
    ap.add_argument("--out", type=Path, default=None, help="Optional JSON output path")
    ap.add_argument("--include-tests", action="store_true", help="Include test_*.py / *.test.* files")
    args = ap.parse_args()

    if not args.target.exists():
        print(f"Error: target not found: {args.target}", file=sys.stderr)
        return 1

    result = scan_root(args.target, include_tests=args.include_tests)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
        print(json.dumps({"written": str(args.out), **result["summary"]}, ensure_ascii=False))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
