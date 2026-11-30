#!/usr/bin/env python3
"""Deterministic HTML Canvas Compiler for skill-visual-explainer (stdlib only).

Compiles a structured `skill_model.json` (plus optional `--inventory` from
`scan_skill_repo.py` for automatic metadata, line-span, and repo card generation)
into a 100% offline, self-contained interactive studio HTML canvas using
`scripts/canvas_template.html`.

Usage:
  python3 build_visual_html.py skill_model.json --out docs/skill-visual.html [--inventory /tmp/skill_inventory.json]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from typing import Any

TEMPLATE_PATH = Path(__file__).with_name("canvas_template.html")

ROLE_PALETTE: dict[str, dict[str, str]] = {
    "prep":     {"main": "#0284c7", "soft": "#e0f2fe", "edge": "#38bdf8", "lane": "#f0f9ff", "label": "确定性预处理"},
    "ai":       {"main": "#4f46e5", "soft": "#eef2ff", "edge": "#818cf8", "lane": "#f5f7ff", "label": "AI 语义推理"},
    "branch":   {"main": "#7c3aed", "soft": "#f5f3ff", "edge": "#a78bfa", "lane": "#faf5ff", "label": "条件路由决策"},
    "subagent": {"main": "#0d9488", "soft": "#ccfbf1", "edge": "#2dd4bf", "lane": "#f0fdfa", "label": "Subagent 协作"},
    "gate":     {"main": "#059669", "soft": "#d1fae5", "edge": "#34d399", "lane": "#ecfdf5", "label": "确定性门禁/修复"},
    "cat":      {"main": "#d97706", "soft": "#fef3c7", "edge": "#f59e0b", "lane": "#fffbeb", "label": "下游汇总/落盘"},
    "sink":     {"main": "#d97706", "soft": "#fef3c7", "edge": "#f59e0b", "lane": "#fffbeb", "label": "下游汇总/落盘"},
    "danger":   {"main": "#e11d48", "soft": "#ffe4e6", "edge": "#fb7185", "lane": "#fff1f2", "label": "异常回退/拦截"},
}

VALID_SHAPES = {"rect", "diamond", "capsule", "subagent"}
VALID_STYLES = {"solid", "dashed", "loopback"}
VALID_WRITERS = {"AI", "脚本", "派生", "用户"}

ALLOWED_TOP_KEYS = {
    "meta",
    "swimlanes",
    "isolation_boxes",
    "scenarios",
    "nodes",
    "edges",
    "fields",
    "repo_files",
    "file_annotations",
    "high_priority_branch_ledger",
}
ALLOWED_NODE_KEYS = {
    "id", "lane", "col", "row", "x", "y", "w", "h", "bbox",
    "shape", "role", "badge", "title", "subtitle",
    "why_exists", "executor_boundary", "predicate",
    "io", "failure_handling", "skill_logic",
    "step_fields", "code_refs", "redlines", "scenarios",
}
ALLOWED_IO_KEYS = {"input", "output", "data_delta"}
ALLOWED_SKILL_LOGIC_KEYS = {"entry_ref", "reference_refs", "subagent_contract", "clauses", "prompt_or_cmd"}
ALLOWED_SUBAGENT_KEYS = {
    "agent_name", "definition_ref", "dispatch_via",
    "permissions", "workspace_mode", "context_passed", "return_contract",
}
ALLOWED_CODE_REF_KEYS = {
    "file", "span", "lines", "purpose", "symbols",
    "third_party_libs", "std_libs", "internal_modules",
}
ALLOWED_EDGE_KEYS = {"id", "from", "to", "role", "style", "label", "scenarios"}
ALLOWED_FIELD_KEYS = {"path", "step_id", "step_title", "type", "writer", "desc"}
ALLOWED_REPO_FILE_KEYS = {
    "file", "group", "span", "lines", "purpose",
    "third_party_libs", "std_libs", "internal_modules",
    "data_assets", "highlights", "used_by_steps",
}

FILE_LINE_REF_RE = re.compile(r"([A-Za-z0-9_./\-\u4e00-\u9fff]+\.[A-Za-z0-9]+):L(\d+)-L(\d+)")
BRACKET_SPAN_RE = re.compile(r"\[L(\d+)-L(\d+)\]")


def _esc(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


def _char_units(ch: str) -> float:
    return 1.85 if ord(ch) > 127 else 1.0


def _visual_units(text: str) -> float:
    return sum(_char_units(ch) for ch in text)


def _truncate_visual(text: str, max_units: float) -> str:
    raw = str(text or "").strip()
    if _visual_units(raw) <= max_units:
        return raw
    acc = 0.0
    out: list[str] = []
    limit = max(2.0, max_units - 1.5)
    for ch in raw:
        w = _char_units(ch)
        if acc + w > limit:
            break
        out.append(ch)
        acc += w
    return "".join(out).rstrip() + "…"


def _wrap_svg_lines(text: str, max_units: float = 28.0, max_lines: int = 2) -> list[str]:
    raw = str(text or "").strip()
    if not raw:
        return []
    explicit = [seg.strip() for seg in raw.splitlines() if seg.strip()]
    out: list[str] = []
    truncated = False

    for seg_idx, seg in enumerate(explicit):
        cur: list[str] = []
        cur_u = 0.0
        for ch_idx, ch in enumerate(seg):
            u = _char_units(ch)
            if cur_u + u > max_units and cur:
                out.append("".join(cur))
                cur = [ch]
                cur_u = u
                if len(out) >= max_lines:
                    truncated = True
                    break
            else:
                cur.append(ch)
                cur_u += u
        if len(out) >= max_lines:
            if cur or seg_idx < len(explicit) - 1:
                truncated = True
            break
        if cur:
            out.append("".join(cur))
            if len(out) >= max_lines and seg_idx < len(explicit) - 1:
                truncated = True
                break

    if truncated and out:
        out[-1] = _truncate_visual(out[-1] + "……", max_units)
    return out[:max_lines]


def validate_model_preflight(model: Any) -> list[str]:
    """Fail-fast schema validation on skill_model.json to catch key typos and invalid enums upfront."""
    errors: list[str] = []
    if not isinstance(model, dict):
        return ["Root of skill_model.json must be a JSON object."]

    unknown_top = sorted(set(model.keys()) - ALLOWED_TOP_KEYS)
    if unknown_top:
        errors.append(f"Unknown top-level key(s) in skill_model.json: {unknown_top} (allowed: {sorted(ALLOWED_TOP_KEYS)})")

    for i, node in enumerate(model.get("nodes") or []):
        if not isinstance(node, dict):
            errors.append(f"nodes[{i}] must be an object.")
            continue
        nid = node.get("id", f"#{i}")
        unk_n = sorted(set(node.keys()) - ALLOWED_NODE_KEYS)
        if unk_n:
            errors.append(f"nodes[{i}] ('{nid}') has unknown key(s): {unk_n}")
        shape = node.get("shape", "rect")
        if shape not in VALID_SHAPES:
            errors.append(f"nodes[{i}] ('{nid}').shape='{shape}' invalid; expected one of {sorted(VALID_SHAPES)}")
        role = node.get("role", "ai")
        if role not in ROLE_PALETTE:
            errors.append(f"nodes[{i}] ('{nid}').role='{role}' invalid; expected one of {sorted(ROLE_PALETTE.keys())}")

        io = node.get("io")
        if io is not None:
            if not isinstance(io, dict):
                errors.append(f"nodes[{i}] ('{nid}').io must be an object.")
            else:
                unk_io = sorted(set(io.keys()) - ALLOWED_IO_KEYS)
                if unk_io:
                    errors.append(f"nodes[{i}] ('{nid}').io has unknown key(s): {unk_io}")

        sl = node.get("skill_logic")
        if sl is not None:
            if not isinstance(sl, dict):
                errors.append(f"nodes[{i}] ('{nid}').skill_logic must be an object.")
            else:
                unk_sl = sorted(set(sl.keys()) - ALLOWED_SKILL_LOGIC_KEYS)
                if unk_sl:
                    errors.append(f"nodes[{i}] ('{nid}').skill_logic has unknown key(s): {unk_sl}")
                sc = sl.get("subagent_contract")
                if sc is not None:
                    if not isinstance(sc, dict):
                        errors.append(f"nodes[{i}] ('{nid}').skill_logic.subagent_contract must be an object or null.")
                    else:
                        unk_sc = sorted(set(sc.keys()) - ALLOWED_SUBAGENT_KEYS)
                        if unk_sc:
                            errors.append(f"nodes[{i}] ('{nid}').skill_logic.subagent_contract has unknown key(s): {unk_sc}")

        for j, cr in enumerate(node.get("code_refs") or []):
            if isinstance(cr, dict):
                unk_cr = sorted(set(cr.keys()) - ALLOWED_CODE_REF_KEYS)
                if unk_cr:
                    errors.append(f"nodes[{i}] ('{nid}').code_refs[{j}] has unknown key(s): {unk_cr}")

        for j, sf in enumerate(node.get("step_fields") or []):
            if isinstance(sf, dict):
                unk_sf = sorted(set(sf.keys()) - ALLOWED_FIELD_KEYS)
                if unk_sf:
                    errors.append(f"nodes[{i}] ('{nid}').step_fields[{j}] has unknown key(s): {unk_sf}")
                w = sf.get("writer", "AI")
                if w not in VALID_WRITERS:
                    errors.append(f"nodes[{i}] ('{nid}').step_fields[{j}].writer='{w}' invalid; expected {sorted(VALID_WRITERS)}")

    for i, edge in enumerate(model.get("edges") or []):
        if not isinstance(edge, dict):
            errors.append(f"edges[{i}] must be an object.")
            continue
        unk_e = sorted(set(edge.keys()) - ALLOWED_EDGE_KEYS)
        if unk_e:
            errors.append(f"edges[{i}] has unknown key(s): {unk_e}")
        style = edge.get("style", "solid")
        if style not in VALID_STYLES:
            errors.append(f"edges[{i}].style='{style}' invalid; expected {sorted(VALID_STYLES)}")
        role = edge.get("role", "ai")
        if role not in ROLE_PALETTE:
            errors.append(f"edges[{i}].role='{role}' invalid; expected {sorted(ROLE_PALETTE.keys())}")

    for i, f in enumerate(model.get("fields") or []):
        if isinstance(f, dict):
            unk_f = sorted(set(f.keys()) - ALLOWED_FIELD_KEYS)
            if unk_f:
                errors.append(f"fields[{i}] has unknown key(s): {unk_f}")

    for i, rf in enumerate(model.get("repo_files") or []):
        if isinstance(rf, dict):
            unk_rf = sorted(set(rf.keys()) - ALLOWED_REPO_FILE_KEYS)
            if unk_rf:
                errors.append(f"repo_files[{i}] has unknown key(s): {unk_rf}")

    return errors


def _build_inventory_index(inv: dict[str, Any] | None) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    exact_map: dict[str, dict[str, Any]] = {}
    by_name: dict[str, list[dict[str, Any]]] = {}
    if not inv:
        return exact_map, by_name

    for bucket, inv_kind in (
        ("markdown_files", "md"),
        ("python_scripts", "py"),
        ("other_scripts", "script"),
        ("config_files", "cfg"),
    ):
        for item in inv.get(bucket) or []:
            enriched = {**item, "_inv_bucket": inv_kind}
            exact_map[item["file"]] = enriched
            by_name.setdefault(Path(item["file"]).name, []).append(enriched)
    return exact_map, by_name


def _lookup_inv_item(
    ref_path: str,
    exact_map: dict[str, dict[str, Any]],
    by_name: dict[str, list[dict[str, Any]]],
) -> dict[str, Any] | None:
    """Resolve `ref_path` unambiguously against inventory (never colliding duplicate basenames)."""
    clean = ref_path.strip().lstrip("./")
    if not clean:
        return None
    if clean in exact_map:
        return exact_map[clean]
    suffix_hits = [v for k, v in exact_map.items() if k.endswith("/" + clean)]
    if len(suffix_hits) == 1:
        return suffix_hits[0]
    cands = by_name.get(Path(clean).name, [])
    if len(cands) == 1:
        return cands[0]
    return None


def _default_group_for_inv_item(item: dict[str, Any]) -> str:
    b = item.get("_inv_bucket")
    if b == "md":
        return "subagents_md" if item.get("kind") == "agent_definition" else "skills_md"
    if b == "cfg":
        return "configs"
    rel_parts = Path(item["file"]).parts
    return rel_parts[0] if len(rel_parts) > 1 else "scripts"


def _default_highlights_for_inv_item(item: dict[str, Any]) -> list[str]:
    b = item.get("_inv_bucket")
    if b == "md":
        secs = [s for s in (item.get("sections") or []) if s.get("level") in (1, 2)]
        if not secs:
            secs = list(item.get("sections") or [])
        out = [f"{s['title']} [{s['span']}]" for s in secs[:4] if s.get("span")]
        return out or [f"{Path(item['file']).name} [{item.get('span', 'L1-L1')}]"]
    if b in {"py", "script"}:
        syms = item.get("symbols") or {}
        out = [f"{name}() [{sp}]" if not name.startswith("<") else f"{name} [{sp}]" for name, sp in list(syms.items())[:5]]
        return out or [f"{Path(item['file']).name} [{item.get('span', 'L1-L1')}]"]
    top_keys = item.get("top_keys") or []
    if top_keys:
        return [f"keys: {', '.join(top_keys[:4])} [{item.get('span', 'L1-L1')}]"]
    return [f"{Path(item['file']).name} [{item.get('span', 'L1-L1')}]"]


def _default_purpose_for_inv_item(item: dict[str, Any]) -> str:
    if item.get("doc"):
        return str(item["doc"])
    secs = item.get("sections") or []
    if secs:
        return f"规范与说明文档：{secs[0].get('title', item['file'])}"
    if item.get("_inv_bucket") == "cfg":
        keys = ", ".join((item.get("top_keys") or [])[:5])
        return f"配置/数据资产文件（{keys}）" if keys else f"配置/数据资产文件：{item['file']}"
    return f"脚本模块：{item['file']}"


def _enrich_with_inventory(model: dict[str, Any], inv: dict[str, Any] | None) -> None:
    """Enrich code_refs, auto-backfill symbol spans, merge step_fields, and auto-build repo_files."""
    exact_map, by_name = _build_inventory_index(inv)

    used_by: dict[str, list[dict[str, str]]] = {}
    existing_fields: dict[tuple[str, str], dict[str, Any]] = {}
    for f in model.get("fields") or []:
        if f.get("writer") == "sink":
            f["writer"] = "脚本"
        key = (str(f.get("path", "")), str(f.get("step_id", "")))
        existing_fields[key] = f

    for node in model.get("nodes") or []:
        nid = node["id"]
        ntitle = node.get("title", nid)
        if node.get("role") == "sink":
            node["role"] = "cat"

        def register_use(ref_str: str) -> None:
            fname = str(ref_str or "").split(":")[0].strip().lstrip("./")
            if not fname:
                return
            matched = _lookup_inv_item(fname, exact_map, by_name)
            canon = matched["file"] if matched else fname
            lst = used_by.setdefault(canon, [])
            if not any(x["id"] == nid for x in lst):
                lst.append({"id": nid, "title": ntitle})

        sl = node.get("skill_logic") or {}
        if sl.get("entry_ref"):
            register_use(sl["entry_ref"])
        for r in sl.get("reference_refs") or []:
            register_use(r)
        sc = sl.get("subagent_contract")
        if isinstance(sc, dict) and sc.get("definition_ref"):
            register_use(sc["definition_ref"])
        for cl in sl.get("clauses") or []:
            for m in FILE_LINE_REF_RE.finditer(str(cl or "")):
                register_use(m.group(1))

        for cref in node.get("code_refs") or []:
            cfile = str(cref.get("file", "")).strip()
            matched = _lookup_inv_item(cfile, exact_map, by_name)
            if matched:
                cref["file"] = matched["file"]
                cref["span"] = matched.get("span", cref.get("span", ""))
                cref["lines"] = matched.get("lines", cref.get("lines", 0))
                for lib_key in ("third_party_libs", "std_libs", "internal_modules"):
                    if lib_key not in cref and lib_key in matched:
                        cref[lib_key] = matched[lib_key]
                # Auto-backfill [Lstart-Lend] when LLM writes bare symbol names
                inv_syms: dict[str, str] = matched.get("symbols") or {}
                enriched_syms: list[str] = []
                for sym_raw in cref.get("symbols") or []:
                    sym_s = str(sym_raw).strip()
                    if not BRACKET_SPAN_RE.search(sym_s) and inv_syms:
                        clean_name = sym_s.rstrip("()").strip()
                        sp = inv_syms.get(clean_name)
                        if not sp:
                            suffix_matches = [v for k, v in inv_syms.items() if k.endswith("." + clean_name)]
                            if len(suffix_matches) == 1:
                                sp = suffix_matches[0]
                        if sp:
                            label = sym_s if sym_s.endswith("()") or clean_name.startswith("<") else f"{clean_name}()"
                            sym_s = f"{label} [{sp}]"
                    enriched_syms.append(sym_s)
                if enriched_syms:
                    cref["symbols"] = enriched_syms
            register_use(cref.get("file", cfile))

        for sf in node.get("step_fields") or []:
            key = (str(sf.get("path", "")), nid)
            if key not in existing_fields and sf.get("path"):
                merged = {
                    "path": sf["path"],
                    "step_id": nid,
                    "step_title": ntitle,
                    "type": sf.get("type", "string"),
                    "writer": sf.get("writer", "AI"),
                    "desc": sf.get("desc", ""),
                }
                model.setdefault("fields", []).append(merged)
                existing_fields[key] = merged

    node_title_map = {n["id"]: n.get("title", n["id"]) for n in model.get("nodes") or []}
    for f in model.get("fields") or []:
        if not f.get("step_title") and f.get("step_id") in node_title_map:
            f["step_title"] = node_title_map[f["step_id"]]

    # Normalize & merge file_annotations + repo_files + inventory auto-discovery
    annotations: dict[str, dict[str, Any]] = {}
    raw_ann = model.get("file_annotations") or {}
    if isinstance(raw_ann, dict):
        for k, val in raw_ann.items():
            matched = _lookup_inv_item(k, exact_map, by_name)
            canon = matched["file"] if matched else k.strip().lstrip("./")
            if isinstance(val, str):
                annotations[canon] = {"purpose": val}
            elif isinstance(val, dict):
                annotations[canon] = dict(val)

    repo_by_canon: dict[str, dict[str, Any]] = {}
    repo_order: list[str] = []
    for rf in model.get("repo_files") or []:
        rfile = str(rf.get("file", "")).strip()
        matched = _lookup_inv_item(rfile, exact_map, by_name)
        canon = matched["file"] if matched else rfile.lstrip("./")
        entry = dict(rf)
        entry["file"] = canon
        repo_by_canon[canon] = entry
        if canon not in repo_order:
            repo_order.append(canon)

    if inv:
        for canon_path, item in exact_map.items():
            is_core = (
                item["_inv_bucket"] in {"py", "script", "cfg"}
                or item.get("kind") in {"skill_entry", "reference", "agent_definition"}
            )
            if not is_core and canon_path not in repo_by_canon and canon_path not in annotations and canon_path not in used_by:
                continue
            entry = repo_by_canon.setdefault(canon_path, {"file": canon_path})
            if canon_path not in repo_order:
                repo_order.append(canon_path)
            ann = annotations.get(canon_path) or {}
            # Ground-truth line count & span always come from inventory when available
            entry["span"] = entry.get("span") or item.get("span", "")
            entry["lines"] = item.get("lines", entry.get("lines", 0))
            entry["group"] = entry.get("group") or ann.get("group") or _default_group_for_inv_item(item)
            entry["purpose"] = entry.get("purpose") or ann.get("purpose") or _default_purpose_for_inv_item(item)
            if ann.get("data_assets") and not entry.get("data_assets"):
                entry["data_assets"] = ann["data_assets"]
            if ann.get("highlights") and not entry.get("highlights"):
                entry["highlights"] = ann["highlights"]
            if not entry.get("highlights"):
                entry["highlights"] = _default_highlights_for_inv_item(item)
            for lib_key in ("third_party_libs", "std_libs", "internal_modules"):
                if not entry.get(lib_key) and item.get(lib_key):
                    entry[lib_key] = item[lib_key]
    else:
        for canon_path, ann in annotations.items():
            if canon_path not in repo_by_canon:
                repo_by_canon[canon_path] = {"file": canon_path, **ann}
                repo_order.append(canon_path)

    final_repo: list[dict[str, Any]] = []
    for canon_path in repo_order:
        entry = repo_by_canon[canon_path]
        entry["used_by_steps"] = used_by.get(canon_path, [])
        final_repo.append(entry)
    model["repo_files"] = final_repo


def _expand_wildcard_scenarios(model: dict[str, Any]) -> None:
    """Expand `"scenarios": ["*"]` on trunk edges to all named scenarios whose valid paths traverse them."""
    scenarios = model.get("scenarios") or []
    named_ids = [str(s["id"]) for s in scenarios if s.get("id") and s.get("id") != "all"]
    edges = model.get("edges") or []
    nodes = model.get("nodes") or []
    if not named_ids or not edges or not any("*" in (e.get("scenarios") or []) for e in edges):
        return

    node_ids = {n["id"] for n in nodes if n.get("id")}
    in_deg_non_loop = {nid: 0 for nid in node_ids}
    out_deg_non_loop = {nid: 0 for nid in node_ids}
    out_edges_by_node: dict[str, list[dict[str, Any]]] = {nid: [] for nid in node_ids}
    for e in edges:
        u, v = e.get("from", ""), e.get("to", "")
        if u in node_ids and v in node_ids:
            out_edges_by_node[u].append(e)
            if e.get("style") != "loopback" and u != v:
                in_deg_non_loop[v] += 1
                out_deg_non_loop[u] += 1

    entry_nodes = {nid for nid, d in in_deg_non_loop.items() if d == 0} or ({nodes[0]["id"]} if nodes else set())
    terminal_nodes = {nid for nid, d in out_deg_non_loop.items() if d == 0}

    expanded_by_idx: list[list[str]] = [
        [s for s in (e.get("scenarios") or []) if s != "*"]
        for e in edges
    ]

    for sid in named_ids:
        explicit_idxs = {
            idx for idx, e in enumerate(edges)
            if sid in (e.get("scenarios") or []) and "*" not in (e.get("scenarios") or [])
        }
        if not explicit_idxs:
            for idx, e in enumerate(edges):
                if "*" in (e.get("scenarios") or []) and sid not in expanded_by_idx[idx]:
                    expanded_by_idx[idx].append(sid)
            continue

        # Block wildcard sibling branches at decision nodes that already explicitly chose branch(es) for `sid`
        nodes_with_explicit_out = {edges[idx]["from"] for idx in explicit_idxs if edges[idx].get("from") in node_ids}
        allowed_idxs: set[int] = set()
        for idx, e in enumerate(edges):
            u, v = e.get("from", ""), e.get("to", "")
            if u not in node_ids or v not in node_ids:
                continue
            sc_list = e.get("scenarios") or []
            if sid in sc_list:
                allowed_idxs.add(idx)
            elif "*" in sc_list and u not in nodes_with_explicit_out:
                allowed_idxs.add(idx)

        fwd_adj: dict[str, list[tuple[str, int]]] = {nid: [] for nid in node_ids}
        rev_adj: dict[str, list[tuple[str, int]]] = {nid: [] for nid in node_ids}
        for idx in allowed_idxs:
            u, v = edges[idx]["from"], edges[idx]["to"]
            fwd_adj[u].append((v, idx))
            rev_adj[v].append((u, idx))

        fwd_vis: set[str] = set()
        stack = list(entry_nodes)
        while stack:
            cur = stack.pop()
            if cur in fwd_vis:
                continue
            fwd_vis.add(cur)
            for nxt, _ in fwd_adj.get(cur, []):
                if nxt not in fwd_vis:
                    stack.append(nxt)

        target_seeds = set(terminal_nodes) | {edges[idx]["to"] for idx in explicit_idxs} | {edges[idx]["from"] for idx in explicit_idxs}
        bwd_vis: set[str] = set()
        stack = list(target_seeds & node_ids)
        while stack:
            cur = stack.pop()
            if cur in bwd_vis:
                continue
            bwd_vis.add(cur)
            for prv, _ in rev_adj.get(cur, []):
                if prv not in bwd_vis:
                    stack.append(prv)

        for idx in allowed_idxs:
            if "*" in (edges[idx].get("scenarios") or []):
                u, v = edges[idx]["from"], edges[idx]["to"]
                if u in fwd_vis and v in bwd_vis and sid not in expanded_by_idx[idx]:
                    expanded_by_idx[idx].append(sid)

    for idx, e in enumerate(edges):
        if "*" in (e.get("scenarios") or []):
            e["scenarios"] = expanded_by_idx[idx] or list(named_ids[:1])


def _estimate_lane_arch_counts(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    col_to_rank: dict[float, int],
) -> tuple[dict[str, int], dict[str, int]]:
    """Pre-count same-lane top bypass arcs and bottom loopback arcs so swimlanes never clip them."""
    node_lane: dict[str, str] = {}
    node_rank: dict[str, int] = {}
    ranks_in_lane: dict[str, set[int]] = {}
    for idx, n in enumerate(nodes):
        lid = n["lane"]
        rk = col_to_rank[float(n.get("col", idx))]
        node_lane[n["id"]] = lid
        node_rank[n["id"]] = rk
        ranks_in_lane.setdefault(lid, set()).add(rk)

    top_counts: dict[str, int] = {}
    bot_counts: dict[str, int] = {}
    for e in edges:
        s_id = e.get("from", "")
        t_id = e.get("to", "")
        if s_id not in node_lane or t_id not in node_lane:
            continue
        if node_lane[s_id] != node_lane[t_id]:
            continue
        lid = node_lane[s_id]
        sr, tr = node_rank[s_id], node_rank[t_id]
        if e.get("style") == "loopback" or tr <= sr:
            bot_counts[lid] = bot_counts.get(lid, 0) + 1
        elif tr - sr >= 2:
            if any(sr < mid < tr for mid in ranks_in_lane.get(lid, set())):
                top_counts[lid] = top_counts.get(lid, 0) + 1
    return top_counts, bot_counts


def _compute_layout(model: dict[str, Any]) -> tuple[int, int, list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministically assign non-overlapping (x, y, w, h) coordinates to nodes, swimlanes, and isolation boxes."""
    lanes = model.get("swimlanes") or [{"id": "default", "title": "核心执行工作流", "role": "ai"}]
    nodes = model.get("nodes") or []
    edges = model.get("edges") or []

    raw_cols = sorted({float(n.get("col", idx)) for idx, n in enumerate(nodes)})
    col_to_rank = {c: idx for idx, c in enumerate(raw_cols)}

    COL_LEFT = 54
    COL_STRIDE = 356
    LANE_MARGIN_X = 18
    LANE_TOP_START = 18
    LANE_GAP = 26
    BASE_LANE_HEADER_H = 84
    BASE_LANE_BOTTOM_PAD = 72
    ROW_STRIDE = 158

    default_sizes = {
        "rect": (228, 102),
        "diamond": (188, 118),
        "capsule": (212, 84),
        "subagent": (232, 108),
    }

    nodes_by_lane: dict[str, list[dict[str, Any]]] = {ln["id"]: [] for ln in lanes}
    fallback_lane_id = lanes[0]["id"]
    for n in nodes:
        lid = n.get("lane") if n.get("lane") in nodes_by_lane else fallback_lane_id
        n["lane"] = lid
        nodes_by_lane[lid].append(n)

    top_arch_est, bot_arch_est = _estimate_lane_arch_counts(nodes, edges, col_to_rank)

    lane_geoms: list[dict[str, Any]] = []
    cur_y = LANE_TOP_START
    max_right = 1180

    for ln in lanes:
        lid = ln["id"]
        lnodes = nodes_by_lane.get(lid, [])
        if not lnodes:
            continue

        lane_header_h = BASE_LANE_HEADER_H + top_arch_est.get(lid, 0) * 24
        lane_bottom_pad = BASE_LANE_BOTTOM_PAD + bot_arch_est.get(lid, 0) * 24

        by_col_rank: dict[int, list[dict[str, Any]]] = {}
        for idx, n in enumerate(lnodes):
            shape = n.get("shape", "rect")
            def_w, def_h = default_sizes.get(shape, (228, 102))
            w = int(n.get("w") or def_w)
            h = int(n.get("h") or def_h)
            c_rank = col_to_rank[float(n.get("col", idx))]
            r_val = float(n.get("row", 0))

            x = int(n["x"]) if "x" in n else int(COL_LEFT + c_rank * COL_STRIDE + (232 - w) // 2)
            y = int(n["y"]) if "y" in n else int(cur_y + lane_header_h + r_val * ROW_STRIDE + (108 - h) // 2)
            n["_geom"] = {"x": x, "y": y, "w": w, "h": h, "col_rank": c_rank, "row_val": r_val}
            by_col_rank.setdefault(c_rank, []).append(n)

        for col_nodes in by_col_rank.values():
            col_nodes.sort(key=lambda item: (item["_geom"]["y"], item["id"]))
            for i in range(1, len(col_nodes)):
                prev_g = col_nodes[i - 1]["_geom"]
                cur_g = col_nodes[i]["_geom"]
                min_y = prev_g["y"] + prev_g["h"] + 26
                if cur_g["y"] < min_y:
                    cur_g["y"] = min_y

        sorted_all = sorted(lnodes, key=lambda item: (item["_geom"]["x"], item["_geom"]["y"]))
        for i in range(len(sorted_all)):
            for j in range(i + 1, len(sorted_all)):
                ga = sorted_all[i]["_geom"]
                gb = sorted_all[j]["_geom"]
                overlap_x = ga["x"] < gb["x"] + gb["w"] + 16 and gb["x"] < ga["x"] + ga["w"] + 16
                overlap_y = ga["y"] < gb["y"] + gb["h"] + 16 and gb["y"] < ga["y"] + ga["h"] + 16
                if overlap_x and overlap_y:
                    gb["y"] = ga["y"] + ga["h"] + 24

        lane_bottom_content = max(n["_geom"]["y"] + n["_geom"]["h"] for n in lnodes)
        lane_h = max(188, lane_bottom_content - cur_y + lane_bottom_pad)
        for n in lnodes:
            max_right = max(max_right, n["_geom"]["x"] + n["_geom"]["w"] + 64)
            n["_col_rank"] = n["_geom"]["col_rank"]
            n["bbox"] = {
                "x": n["_geom"]["x"],
                "y": n["_geom"]["y"],
                "w": n["_geom"]["w"],
                "h": n["_geom"]["h"],
            }

        lane_geoms.append({
            "id": lid,
            "title": ln.get("title", lid),
            "role": ln.get("role", "ai"),
            "x": LANE_MARGIN_X,
            "y": cur_y,
            "h": lane_h,
        })
        cur_y += lane_h + LANE_GAP

    canvas_w = max(1220, max_right + LANE_MARGIN_X)
    canvas_h = max(420, cur_y + 24)
    for lg in lane_geoms:
        lg["w"] = canvas_w - LANE_MARGIN_X * 2

    node_map = {n["id"]: n for n in nodes}
    iso_geoms: list[dict[str, Any]] = []
    for iso in model.get("isolation_boxes") or []:
        members = [node_map[nid] for nid in (iso.get("node_ids") or []) if nid in node_map]
        if not members:
            continue
        raw_title = str(iso.get("title", "上下文隔离边界")).strip()
        min_x = min(m["bbox"]["x"] for m in members) - 16
        max_x = max(m["bbox"]["x"] + m["bbox"]["w"] for m in members) + 16
        box_w = max_x - min_x
        title_lines = _wrap_svg_lines(f"🔒 {raw_title}", max_units=max(18.0, (box_w - 24) / 5.8), max_lines=2)
        top_pad = 42 if len(title_lines) >= 2 else 28
        min_y = min(m["bbox"]["y"] for m in members) - top_pad
        max_y = max(m["bbox"]["y"] + m["bbox"]["h"] for m in members) + 14
        iso_geoms.append({
            "id": iso.get("id", "iso"),
            "title": raw_title,
            "title_lines": title_lines,
            "x": min_x,
            "y": min_y,
            "w": box_w,
            "h": max_y - min_y,
        })

    for n in nodes:
        n.pop("_geom", None)

    return canvas_w, canvas_h, lane_geoms, iso_geoms


def _bezier_point(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    t: float,
) -> tuple[float, float]:
    mt = 1.0 - t
    x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
    y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
    return x, y


def _render_edge_svg(
    edge: dict[str, Any],
    node_map: dict[str, dict[str, Any]],
    all_nodes: list[dict[str, Any]],
    lane_map: dict[str, dict[str, Any]],
    top_arch_idx: int,
    bot_arch_idx: int,
    out_deg: int = 1,
    in_deg: int = 1,
    corridor_idx: int = 0,
) -> tuple[str, dict[str, Any] | None, str]:
    src = node_map.get(edge.get("from", ""))
    dst = node_map.get(edge.get("to", ""))
    if not src or not dst:
        return "", None, "none"

    sb = src["bbox"]
    db = dst["bbox"]
    scx, scy = sb["x"] + sb["w"] / 2, sb["y"] + sb["h"] / 2
    dcx, dcy = db["x"] + db["w"] / 2, db["y"] + db["h"] / 2
    src_rank = int(src.get("_col_rank", 0))
    dst_rank = int(dst.get("_col_rank", 0))

    role = edge.get("role", "ai")
    if role == "sink":
        role = "cat"
    pal = ROLE_PALETTE.get(role, ROLE_PALETTE["ai"])
    style = edge.get("style", "solid")
    same_lane = src["lane"] == dst["lane"]
    is_loopback = style == "loopback" or (same_lane and (dst_rank < src_rank or (dst_rank == src_rank and src["id"] == dst["id"])))

    min_rk, max_rk = min(src_rank, dst_rank), max(src_rank, dst_rank)
    spanned_lane_nodes = [
        n for n in all_nodes
        if n["lane"] == src["lane"]
        and min_rk <= int(n.get("_col_rank", 0)) <= max_rk
    ]
    band_y_lo = min(scy, dcy) - 36
    band_y_hi = max(scy, dcy) + 36
    has_intermediate_in_lane = same_lane and (dst_rank - src_rank >= 2) and any(
        n["id"] not in {src["id"], dst["id"]}
        and src_rank < int(n.get("_col_rank", -1)) < dst_rank
        and n["bbox"]["y"] <= band_y_hi
        and (n["bbox"]["y"] + n["bbox"]["h"]) >= band_y_lo
        for n in spanned_lane_nodes
    )

    marker_id = f"arr-{role if role in ROLE_PALETTE else 'ai'}"
    arch_used = "none"

    if same_lane and is_loopback:
        arch_used = "bottom"
        band_bottom = max(n["bbox"]["y"] + n["bbox"]["h"] for n in spanned_lane_nodes) if spanned_lane_nodes else max(sb["y"] + sb["h"], db["y"] + db["h"])
        x1, y1 = scx, sb["y"] + sb["h"]
        x2, y2 = dcx, db["y"] + db["h"]
        if src["id"] == dst["id"]:
            x1 = scx + 28
            x2 = dcx - 28
        arc_y = band_bottom + 36 + bot_arch_idx * 22
        d_path = f"M {x1:.1f} {y1:.1f} C {x1:.1f} {arc_y:.1f}, {x2:.1f} {arc_y:.1f}, {x2:.1f} {y2:.1f}"
        lx, ly = _bezier_point((x1, y1), (x1, arc_y), (x2, arc_y), (x2, y2), 0.5)
    elif has_intermediate_in_lane and dcx > scx:
        arch_used = "top"
        band_top = min(n["bbox"]["y"] for n in spanned_lane_nodes) if spanned_lane_nodes else min(sb["y"], db["y"])
        x1, y1 = scx, sb["y"]
        x2, y2 = dcx, db["y"]
        arc_y = max(14.0, band_top - 34 - top_arch_idx * 22)
        d_path = f"M {x1:.1f} {y1:.1f} C {x1:.1f} {arc_y:.1f}, {x2:.1f} {arc_y:.1f}, {x2:.1f} {y2:.1f}"
        lx, ly = _bezier_point((x1, y1), (x1, arc_y), (x2, arc_y), (x2, y2), 0.5)
    elif abs(scx - dcx) < 40 and dcy > scy:
        x1, y1 = scx, sb["y"] + sb["h"]
        x2, y2 = dcx, db["y"]
        mid_y = (y1 + y2) / 2
        d_path = f"M {x1:.1f} {y1:.1f} C {x1:.1f} {mid_y:.1f}, {x2:.1f} {mid_y:.1f}, {x2:.1f} {y2:.1f}"
        lx, ly = (x1 + x2) / 2, mid_y
    elif abs(scx - dcx) < 40 and dcy < scy:
        x1, y1 = scx, sb["y"]
        x2, y2 = dcx, db["y"] + db["h"]
        mid_y = (y1 + y2) / 2
        d_path = f"M {x1:.1f} {y1:.1f} C {x1:.1f} {mid_y:.1f}, {x2:.1f} {mid_y:.1f}, {x2:.1f} {y2:.1f}"
        lx, ly = (x1 + x2) / 2, mid_y
    elif dcx < scx:
        src_lg = lane_map.get(src["lane"])
        dst_lg = lane_map.get(dst["lane"])
        if not same_lane and dcy > scy and src_lg and dst_lg:
            # Route cleanly along inter-lane corridor so resetting next swimlane to col=0 never slices across nodes
            src_bot = src_lg["y"] + src_lg["h"]
            dst_top = dst_lg["y"]
            x1, y1 = scx, sb["y"] + sb["h"]
            if abs(dst_top - src_bot) <= 44:
                gy = (src_bot + dst_top) / 2.0 + ((corridor_idx % 3) - 1) * 4.0
                x2, y2 = dcx, db["y"]
                r = min(14.0, abs(x1 - x2) / 3.0, max(4.0, gy - y1 - 2.0), max(4.0, y2 - gy - 2.0))
                d_path = (
                    f"M {x1:.1f} {y1:.1f} L {x1:.1f} {gy - r:.1f} "
                    f"Q {x1:.1f} {gy:.1f} {x1 - r:.1f} {gy:.1f} "
                    f"L {x2 + r:.1f} {gy:.1f} "
                    f"Q {x2:.1f} {gy:.1f} {x2:.1f} {gy + r:.1f} "
                    f"L {x2:.1f} {y2:.1f}"
                )
                lx, ly = (x1 + x2) / 2.0, gy
            else:
                gy = src_bot + 13.0
                mx = 30.0 + (corridor_idx % 3) * 5.0
                x2, y2 = db["x"], dcy
                r = 11.0
                d_path = (
                    f"M {x1:.1f} {y1:.1f} L {x1:.1f} {gy - r:.1f} "
                    f"Q {x1:.1f} {gy:.1f} {x1 - r:.1f} {gy:.1f} "
                    f"L {mx + r:.1f} {gy:.1f} "
                    f"Q {mx:.1f} {gy:.1f} {mx:.1f} {gy + r:.1f} "
                    f"L {mx:.1f} {y2 - r:.1f} "
                    f"Q {mx:.1f} {y2:.1f} {mx + r:.1f} {y2:.1f} "
                    f"L {x2:.1f} {y2:.1f}"
                )
                lx, ly = (x1 + mx) / 2.0, gy
        elif abs(dcy - scy) > 90:
            x1, y1 = scx, (sb["y"] + sb["h"] if dcy > scy else sb["y"])
            x2, y2 = dcx, (db["y"] if dcy > scy else db["y"] + db["h"])
            mid_y = (y1 + y2) / 2
            d_path = f"M {x1:.1f} {y1:.1f} C {x1:.1f} {mid_y:.1f}, {x2:.1f} {mid_y:.1f}, {x2:.1f} {y2:.1f}"
            lx, ly = _bezier_point((x1, y1), (x1, mid_y), (x2, mid_y), (x2, y2), 0.5)
        else:
            x1, y1 = sb["x"], scy
            x2, y2 = db["x"] + db["w"], dcy
            dx = max(48.0, abs(x2 - x1) * 0.45)
            d_path = f"M {x1:.1f} {y1:.1f} C {x1 - dx:.1f} {y1:.1f}, {x2 + dx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}"
            lx, ly = _bezier_point((x1, y1), (x1 - dx, y1), (x2 + dx, y2), (x2, y2), 0.5)
    else:
        x1, y1 = sb["x"] + sb["w"], scy
        x2, y2 = db["x"], dcy
        dx = max(44.0, (x2 - x1) * 0.5)
        d_path = f"M {x1:.1f} {y1:.1f} C {x1 + dx:.1f} {y1:.1f}, {x2 - dx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}"
        t_lbl = 0.5
        if abs(y2 - y1) > 24:
            if out_deg > 1 and in_deg <= 1:
                t_lbl = 0.64
            elif in_deg > 1 and out_deg <= 1:
                t_lbl = 0.36
        lx, ly = _bezier_point((x1, y1), (x1 + dx, y1), (x2 - dx, y2), (x2, y2), t_lbl)
        ly -= 4.0

    dash_attr = ' stroke-dasharray="6 5"' if (style in {"dashed", "loopback"} or is_loopback or arch_used != "none") else ""
    scen_list = edge.get("scenarios") or []
    scen_attr = _esc(",".join(scen_list))
    eid = _esc(edge.get("id", f"{edge.get('from')}->{edge.get('to')}"))
    label = str(edge.get("label", "")).strip()

    label_spec: dict[str, Any] | None = None
    if label:
        short_lbl = _truncate_visual(label, 24.0)
        est_w = sum(10.4 if ord(ch) > 127 else 6.0 for ch in short_lbl) + 12
        label_spec = {
            "eid": eid,
            "scen_attr": scen_attr,
            "label": label,
            "short_lbl": short_lbl,
            "lx": lx,
            "ly": ly,
            "w": est_w,
            "h": 17.0,
            "color": pal["main"],
        }

    path_svg = (
        f'<path id="edge-{eid}" class="flow-edge role-{_esc(role)}" data-edge-id="{eid}" '
        f'data-from="{_esc(edge.get("from"))}" data-to="{_esc(edge.get("to"))}" data-scenarios="{scen_attr}" '
        f'd="{d_path}" fill="none" stroke="{pal["edge"]}" data-active-stroke="{pal["main"]}" '
        f'stroke-width="2"{dash_attr} marker-end="url(#{marker_id})"/>'
    )
    return path_svg, label_spec, arch_used


def _resolve_and_render_edge_labels(
    specs: list[dict[str, Any]],
    nodes: list[dict[str, Any]],
) -> list[str]:
    """Deterministically nudge edge label pills so none overlap node cards or sibling labels."""
    for _pass in range(3):
        for sp in specs:
            hw, hh = sp["w"] / 2 + 3, sp["h"] / 2 + 2
            for n in nodes:
                nb = n["bbox"]
                if (sp["lx"] + hw > nb["x"] and sp["lx"] - hw < nb["x"] + nb["w"]
                        and sp["ly"] + hh > nb["y"] and sp["ly"] - hh < nb["y"] + nb["h"]):
                    dist_up = abs(sp["ly"] - (nb["y"] - hh - 3))
                    dist_dn = abs((nb["y"] + nb["h"] + hh + 3) - sp["ly"])
                    sp["ly"] = max(12.0, (nb["y"] - hh - 3)) if dist_up <= dist_dn else (nb["y"] + nb["h"] + hh + 3)

        specs_sorted = sorted(specs, key=lambda item: (item["ly"], item["lx"]))
        for i in range(len(specs_sorted)):
            a = specs_sorted[i]
            for j in range(i + 1, len(specs_sorted)):
                b = specs_sorted[j]
                if abs(a["lx"] - b["lx"]) < (a["w"] + b["w"]) / 2 + 6 and abs(a["ly"] - b["ly"]) < 19.5:
                    b["ly"] = a["ly"] + 20.0

    out_svg: list[str] = []
    for sp in specs:
        lx, ly, est_w, color = sp["lx"], sp["ly"], sp["w"], sp["color"]
        out_svg.append(
            f'<g class="edge-label" data-edge-id="{sp["eid"]}" data-scenarios="{sp["scen_attr"]}">'
            f'<title>{_esc(sp["label"])}</title>'
            f'<rect x="{lx - est_w / 2:.1f}" y="{ly - 9:.1f}" width="{est_w:.1f}" height="17" rx="8.5" '
            f'fill="#ffffff" fill-opacity="0.94" stroke="{color}" stroke-opacity="0.35" stroke-width="1"/>'
            f'<text x="{lx:.1f}" y="{ly + 2.5:.1f}" text-anchor="middle" font-size="9.6" font-weight="600" fill="{color}">{_esc(sp["short_lbl"])}</text>'
            f"</g>"
        )
    return out_svg


def _render_node_svg(node: dict[str, Any], node_scenarios: set[str]) -> str:
    b = node["bbox"]
    x, y, w, h = b["x"], b["y"], b["w"], b["h"]
    cx, cy = x + w / 2, y + h / 2
    shape = node.get("shape", "rect")
    role = node.get("role", "ai")
    pal = ROLE_PALETTE.get(role, ROLE_PALETTE["ai"])
    nid = _esc(node["id"])
    scen_attr = _esc(",".join(sorted(node_scenarios)))
    badge = str(node.get("badge") or pal["label"])
    title = str(node.get("title") or node["id"])
    inner_px = max(84, w - 28)
    title_max_u = inner_px / 6.8
    sub_max_u = inner_px / 5.9 if shape != "diamond" else (w * 0.60) / 5.5
    sub_lines = _wrap_svg_lines(node.get("subtitle", ""), max_units=sub_max_u, max_lines=1 if shape == "diamond" else 2)
    tip_svg = f"<title>{_esc(badge)} · {_esc(title)}&#10;{_esc(node.get('subtitle', ''))}</title>"

    if shape == "diamond":
        pts = f"{cx:.1f},{y:.1f} {x + w:.1f},{cy:.1f} {cx:.1f},{y + h:.1f} {x:.1f},{cy:.1f}"
        badge_short = _truncate_visual(badge, (w * 0.52) / 5.5)
        title_short = _truncate_visual(title, (w * 0.64) / 6.6)
        sub_txt = sub_lines[0] if sub_lines else ""
        return (
            f'<g class="flow-node shape-diamond" id="node-{nid}" data-node-id="{nid}" '
            f'data-x="{x}" data-y="{y}" data-w="{w}" data-h="{h}" data-scenarios="{scen_attr}" filter="url(#cardShadow)">'
            f"{tip_svg}"
            f'<polygon points="{pts}" fill="{pal["soft"]}" stroke="{pal["main"]}" stroke-width="2.2"/>'
            f'<text x="{cx:.1f}" y="{cy - 15:.1f}" text-anchor="middle" font-size="9.5" font-weight="800" fill="{pal["main"]}">◆ {_esc(badge_short)}</text>'
            f'<text x="{cx:.1f}" y="{cy + 3:.1f}" text-anchor="middle" font-size="11.8" font-weight="800" fill="#0f172a">{_esc(title_short)}</text>'
            f'<text x="{cx:.1f}" y="{cy + 20:.1f}" text-anchor="middle" font-size="9.8" fill="#475569">{_esc(sub_txt)}</text>'
            f"</g>"
        )

    if shape == "capsule":
        badge_short = _truncate_visual(badge, inner_px / 5.8)
        badge_pill_w = min(w - 20, max(68.0, _visual_units(badge_short) * 5.6 + 16))
        title_short = _truncate_visual(title, title_max_u)
        sub_svg = "".join(
            f'<text x="{x + 14}" y="{y + 52 + idx * 14}" font-size="10.4" fill="#475569">{_esc(line)}</text>'
            for idx, line in enumerate(sub_lines[:2])
        )
        return (
            f'<g class="flow-node shape-capsule" id="node-{nid}" data-node-id="{nid}" '
            f'data-x="{x}" data-y="{y}" data-w="{w}" data-h="{h}" data-scenarios="{scen_attr}" filter="url(#cardShadow)">'
            f"{tip_svg}"
            f'<rect class="node-border" x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="#ffffff" stroke="{pal["main"]}" stroke-width="1.9"/>'
            f'<rect x="{x + 10}" y="{y + 8}" width="{badge_pill_w:.1f}" height="18" rx="9" fill="{pal["soft"]}"/>'
            f'<text x="{x + 18}" y="{y + 20}" font-size="9.8" font-weight="800" fill="{pal["main"]}">{_esc(badge_short)}</text>'
            f'<text x="{x + 14}" y="{y + 38}" font-size="12.2" font-weight="800" fill="#0f172a">{_esc(title_short)}</text>'
            f"{sub_svg}"
            f"</g>"
        )

    if shape == "subagent":
        sc = (node.get("skill_logic") or {}).get("subagent_contract") or {}
        perm_tag = _truncate_visual(f'{sc.get("permissions", "agent")} · {sc.get("workspace_mode", "inherit")}', 18.0)
        badge_short = _truncate_visual(badge, max(12.0, (inner_px - _visual_units(perm_tag) * 5.5) / 6.0))
        title_short = _truncate_visual(title, title_max_u)
        sub_svg = "".join(
            f'<text x="{x + 14}" y="{y + 68 + idx * 14}" font-size="10.4" fill="#334155">{_esc(line)}</text>'
            for idx, line in enumerate(sub_lines[:2])
        )
        return (
            f'<g class="flow-node shape-subagent" id="node-{nid}" data-node-id="{nid}" '
            f'data-x="{x}" data-y="{y}" data-w="{w}" data-h="{h}" data-scenarios="{scen_attr}" filter="url(#cardShadow)">'
            f"{tip_svg}"
            f'<rect class="node-border" x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#ffffff" stroke="{pal["main"]}" stroke-width="2.1"/>'
            f'<rect x="{x + 4}" y="{y + 4}" width="{w - 8}" height="{h - 8}" rx="9" fill="none" stroke="{pal["main"]}" stroke-opacity="0.45" stroke-dasharray="4 3" stroke-width="1.1"/>'
            f'<rect x="{x + 5}" y="{y + 5}" width="{w - 10}" height="22" rx="8" fill="{pal["soft"]}"/>'
            f'<text x="{x + 12}" y="{y + 19.5}" font-size="9.8" font-weight="800" fill="{pal["main"]}">🤖 {_esc(badge_short)}</text>'
            f'<text x="{x + w - 12}" y="{y + 19.5}" text-anchor="end" font-size="9.2" font-family="ui-monospace, monospace" font-weight="700" fill="#0f766e">{_esc(perm_tag)}</text>'
            f'<text x="{x + 14}" y="{y + 47}" font-size="12.5" font-weight="800" fill="#0f172a">{_esc(title_short)}</text>'
            f"{sub_svg}"
            f"</g>"
        )

    clip_id = f"clip-top-{nid}"
    badge_short = _truncate_visual(badge, inner_px / 5.5)
    title_short = _truncate_visual(title, title_max_u)
    sub_svg = "".join(
        f'<text x="{x + 14}" y="{y + 64 + idx * 14.5:.1f}" font-size="10.5" fill="#475569">{_esc(line)}</text>'
        for idx, line in enumerate(sub_lines[:2])
    )
    return (
        f'<g class="flow-node shape-rect" id="node-{nid}" data-node-id="{nid}" '
        f'data-x="{x}" data-y="{y}" data-w="{w}" data-h="{h}" data-scenarios="{scen_attr}" filter="url(#cardShadow)">'
        f"{tip_svg}"
        f'<clipPath id="{clip_id}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12"/></clipPath>'
        f'<rect class="node-border" x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#ffffff" stroke="{pal["main"]}" stroke-width="1.8"/>'
        f'<rect x="{x}" y="{y}" width="{w}" height="23" fill="{pal["soft"]}" clip-path="url(#{clip_id})"/>'
        f'<text x="{x + 12}" y="{y + 15.5}" font-size="9.8" font-weight="800" fill="{pal["main"]}">{_esc(badge_short)}</text>'
        f'<text x="{x + 14}" y="{y + 44}" font-size="12.5" font-weight="800" fill="#0f172a">{_esc(title_short)}</text>'
        f"{sub_svg}"
        f"</g>"
    )


def _mermaid_safe_id(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", str(raw or "node"))
    if not cleaned or cleaned[0].isdigit():
        cleaned = "n_" + cleaned
    return cleaned


def _mermaid_label(text: str) -> str:
    return str(text or "").replace('"', "'").replace("\n", " ").replace("|", "/").strip()


def _build_ai_brief_markdown(model: dict[str, Any]) -> str:
    """Generate an ultra-compact Markdown + Mermaid workflow brief for `--out-md` export."""
    meta = model.get("meta") or {}
    title = meta.get("title") or "Skill 工作流速览"
    lanes = model.get("swimlanes") or []
    nodes = model.get("nodes") or []
    edges = model.get("edges") or []

    m_lines = ["flowchart LR"]
    lane_nodes: dict[str, list[dict[str, Any]]] = {}
    for n in nodes:
        lane_nodes.setdefault(n.get("lane") or "default", []).append(n)

    def fmt_node(n: dict[str, Any]) -> str:
        mid = _mermaid_safe_id(n["id"])
        lbl = _mermaid_label(n.get("title") or n["id"])
        shape = n.get("shape", "rect")
        if shape == "diamond":
            return f'    {mid}{{"{lbl}"}}'
        if shape == "capsule":
            return f'    {mid}(["{lbl}"])'
        if shape == "subagent":
            return f'    {mid}[["🤖 {lbl}"]]'
        return f'    {mid}["{lbl}"]'

    if lanes:
        for ln in lanes:
            lnodes = lane_nodes.get(ln["id"]) or []
            if not lnodes:
                continue
            sid = _mermaid_safe_id(ln["id"])
            stitle = _mermaid_label(ln.get("title") or ln["id"])
            m_lines.append(f'  subgraph {sid}["{stitle}"]')
            for n in lnodes:
                m_lines.append(fmt_node(n))
            m_lines.append("  end")
    else:
        for n in nodes:
            m_lines.append(fmt_node(n))

    for e in edges:
        s_id = _mermaid_safe_id(e.get("from", ""))
        t_id = _mermaid_safe_id(e.get("to", ""))
        arrow = "-.->" if e.get("style") in {"dashed", "loopback"} else "-->"
        lbl = _mermaid_label(e.get("label", ""))
        m_lines.append(f'  {s_id} {arrow}|"{lbl}"| {t_id}' if lbl else f"  {s_id} {arrow} {t_id}")

    md = [
        f"# {title}",
        "",
        "```mermaid",
        "\n".join(m_lines),
        "```",
        "",
        "## 步骤速览",
        "",
        "| 步骤 | 解决的问题 | 输入 → 输出 | 规范 / 代码行号 | 异常去向 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for n in nodes:
        t = _mermaid_label(n.get("title") or n["id"])
        why = _mermaid_label(n.get("why_exists") or n.get("predicate") or "")
        io = n.get("io") or {}
        io_txt = f"{_mermaid_label(io.get('input', '-'))} → {_mermaid_label(io.get('output', '-'))}"
        sl = n.get("skill_logic") or {}
        refs = [sl.get("entry_ref", ""), *(sl.get("reference_refs") or [])]
        for cr in (n.get("code_refs") or [])[:2]:
            syms = cr.get("symbols") or []
            if syms:
                refs.append(f"{cr.get('file', '')}: {syms[0]}")
            elif cr.get("file"):
                refs.append(f"{cr['file']}:{cr.get('span', '')}")
        ref_txt = "；".join(r for r in refs if r)
        fail_txt = _mermaid_label(n.get("failure_handling", "-"))
        md.append(f"| **{t}** | {why} | {io_txt} | `{ref_txt}` | {fail_txt} |")

    diamonds = [n for n in nodes if n.get("predicate")]
    if diamonds:
        md.extend(["", "## 关键分支判据", ""])
        for dn in diamonds:
            md.append(f"- **{dn.get('title', dn['id'])}**：{dn.get('predicate')}")

    subagents = [n for n in nodes if isinstance((n.get("skill_logic") or {}).get("subagent_contract"), dict)]
    if subagents:
        md.extend(["", "## Subagent 协作", ""])
        for sn in subagents:
            sc = sn["skill_logic"]["subagent_contract"]
            md.append(
                f"- **{sc.get('agent_name', sn.get('title'))}** (`{sc.get('permissions')}/{sc.get('workspace_mode')}`, `{sc.get('definition_ref')}`)："
                f"经 {sc.get('dispatch_via')} 派发；传入：{sc.get('context_passed')}；回传：{sc.get('return_contract')}"
            )

    return "\n".join(md) + "\n"


def _resolve_source_path(
    rel_path: str,
    candidate_roots: list[Path],
    exact_map: dict[str, dict[str, Any]],
    by_name: dict[str, list[dict[str, Any]]],
) -> tuple[Path | None, str]:
    """Resolve `rel_path` strictly against target `candidate_roots` first (never letting CWD hijack)."""
    clean = rel_path.strip().lstrip("./")
    if not clean:
        return None, clean

    matched = _lookup_inv_item(clean, exact_map, by_name)
    canon = matched["file"] if matched else clean

    p_clean = Path(clean)
    if p_clean.is_absolute() and p_clean.is_file():
        return p_clean, canon

    for root in candidate_roots:
        for cand_rel in (canon, clean):
            cand = root / cand_rel
            if cand.is_file():
                return cand, canon
        for cand_rel in (canon, clean):
            cand_p = root.parent / cand_rel
            if cand_p.is_file():
                return cand_p, canon

    if not candidate_roots and p_clean.is_file():
        return p_clean, canon
    return None, canon


def _collect_source_snippets(
    model: dict[str, Any],
    candidate_roots: list[Path],
    inv: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Read real line slices from target repository files for every referenced file:Lstart-Lend chip."""
    exact_map, by_name = _build_inventory_index(inv)
    requests: set[tuple[str, int, int]] = set()

    def add_ref(ref_str: str) -> None:
        for m in FILE_LINE_REF_RE.finditer(str(ref_str or "")):
            requests.add((m.group(1), int(m.group(2)), int(m.group(3))))

    for n in model.get("nodes") or []:
        add_ref(n.get("predicate", ""))
        sl = n.get("skill_logic") or {}
        add_ref(sl.get("entry_ref", ""))
        for r in sl.get("reference_refs") or []:
            add_ref(r)
        for cl in sl.get("clauses") or []:
            add_ref(cl)
        sc = sl.get("subagent_contract")
        if isinstance(sc, dict) and sc.get("definition_ref"):
            add_ref(sc["definition_ref"])
        for cr in n.get("code_refs") or []:
            cfile = str(cr.get("file", "")).strip()
            if not cfile:
                continue
            for sym in cr.get("symbols") or []:
                for m in BRACKET_SPAN_RE.finditer(str(sym)):
                    requests.add((cfile, int(m.group(1)), int(m.group(2))))

    for rf in model.get("repo_files") or []:
        rfile = str(rf.get("file", "")).strip()
        if not rfile:
            continue
        for hl in rf.get("highlights") or []:
            for m in BRACKET_SPAN_RE.finditer(str(hl)):
                requests.add((rfile, int(m.group(1)), int(m.group(2))))

    file_cache: dict[Path, list[str] | None] = {}
    snippets: dict[str, dict[str, Any]] = {}
    MAX_SLICE_LINES = 240

    for raw_file, s_ln, e_ln in sorted(requests):
        resolved, canon = _resolve_source_path(raw_file, candidate_roots, exact_map, by_name)
        if resolved is None:
            continue
        if resolved not in file_cache:
            try:
                file_cache[resolved] = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                file_cache[resolved] = None

        lines = file_cache[resolved]
        if not lines:
            continue
        total = len(lines)
        start = max(1, min(s_ln, total))
        end = max(start, min(e_ln, total))
        sliced = lines[start - 1 : end]
        truncated = False
        if len(sliced) > MAX_SLICE_LINES:
            sliced = sliced[:MAX_SLICE_LINES]
            truncated = True
        payload = {
            "file": canon,
            "start": start,
            "end": end,
            "total_lines": total,
            "truncated": truncated,
            "lines": sliced,
        }
        snippets[f"{raw_file}:L{s_ln}-L{e_ln}"] = payload
        snippets[f"{canon}:L{s_ln}-L{e_ln}"] = payload

    return snippets


def build_html(
    model: dict[str, Any],
    inv: dict[str, Any] | None = None,
    source_root: Path | None = None,
) -> tuple[str, str]:
    _enrich_with_inventory(model, inv)
    _expand_wildcard_scenarios(model)
    canvas_w, canvas_h, lane_geoms, iso_geoms = _compute_layout(model)

    meta = model.get("meta") or {}
    title = meta.get("title") or "Agent Skill 交互式架构与逻辑画布"
    view2_label = meta.get("view2_label") or "字段与契约字典"

    candidate_roots: list[Path] = []
    for cand in (source_root, inv.get("root") if inv else None, meta.get("target_root")):
        if cand:
            p = Path(cand).resolve()
            if p.exists() and p not in candidate_roots:
                candidate_roots.append(p)

    source_snippets = _collect_source_snippets(model, candidate_roots, inv=inv)
    ai_brief_md = _build_ai_brief_markdown(model)

    nodes = model.get("nodes") or []
    edges = model.get("edges") or []
    scenarios = model.get("scenarios") or [{"id": "all", "label": "🗺️ 全景架构", "desc": "完整工作流与全部分支拓扑"}]
    if not any(s.get("id") == "all" for s in scenarios):
        scenarios.insert(0, {"id": "all", "label": "🗺️ 全景架构", "desc": "完整工作流与全部分支拓扑"})
        model["scenarios"] = scenarios

    node_map = {n["id"]: n for n in nodes}
    lane_map = {lg["id"]: lg for lg in lane_geoms}
    node_scenarios: dict[str, set[str]] = {n["id"]: set(n.get("scenarios") or []) for n in nodes}
    for e in edges:
        es = set(e.get("scenarios") or [])
        if e.get("from") in node_scenarios:
            node_scenarios[e["from"]].update(es)
        if e.get("to") in node_scenarios:
            node_scenarios[e["to"]].update(es)

    lanes_svg = []
    for lg in lane_geoms:
        pal = ROLE_PALETTE.get(lg["role"], ROLE_PALETTE["ai"])
        lanes_svg.append(
            f'<g class="swimlane">'
            f'<rect x="{lg["x"]}" y="{lg["y"]}" width="{lg["w"]}" height="{lg["h"]}" rx="18" '
            f'fill="{pal["lane"]}" fill-opacity="0.65" stroke="{pal["main"]}" stroke-opacity="0.22" stroke-width="1.3"/>'
            f'<text x="{lg["x"] + 18}" y="{lg["y"] + 25}" font-size="12" font-weight="800" fill="{pal["main"]}">{_esc(lg["title"])}</text>'
            f"</g>"
        )

    isos_svg = []
    for ig in iso_geoms:
        t_lines = ig.get("title_lines") or [f"🔒 {ig['title']}"]
        t_svg = "".join(
            f'<text x="{ig["x"] + 12}" y="{ig["y"] + 16 + idx * 13}" font-size="10.2" font-weight="700" fill="#6d28d9">{_esc(ln_txt)}</text>'
            for idx, ln_txt in enumerate(t_lines[:2])
        )
        isos_svg.append(
            f'<g class="isolation-box">'
            f'<title>{_esc(ig["title"])}</title>'
            f'<rect x="{ig["x"]}" y="{ig["y"]}" width="{ig["w"]}" height="{ig["h"]}" rx="16" '
            f'fill="#eef2ff" fill-opacity="0.34" stroke="#7c3aed" stroke-opacity="0.55" stroke-width="1.5" stroke-dasharray="7 5"/>'
            f"{t_svg}"
            f"</g>"
        )

    out_deg_map: dict[str, int] = {}
    in_deg_map: dict[str, int] = {}
    for e in edges:
        out_deg_map[e.get("from", "")] = out_deg_map.get(e.get("from", ""), 0) + 1
        in_deg_map[e.get("to", "")] = in_deg_map.get(e.get("to", ""), 0) + 1

    edges_svg = []
    label_specs: list[dict[str, Any]] = []
    top_arch_by_lane: dict[str, int] = {}
    bot_arch_by_lane: dict[str, int] = {}
    corridor_idx = 0
    for e in edges:
        src = node_map.get(e.get("from", ""))
        dst = node_map.get(e.get("to", ""))
        lane_key = src["lane"] if src else "default"
        is_cross_corridor = bool(src and dst and src["lane"] != dst["lane"])
        p_svg, l_spec, arch_used = _render_edge_svg(
            e,
            node_map,
            nodes,
            lane_map,
            top_arch_idx=top_arch_by_lane.get(lane_key, 0),
            bot_arch_idx=bot_arch_by_lane.get(lane_key, 0),
            out_deg=out_deg_map.get(e.get("from", ""), 1),
            in_deg=in_deg_map.get(e.get("to", ""), 1),
            corridor_idx=corridor_idx,
        )
        if is_cross_corridor:
            corridor_idx += 1
        edges_svg.append(p_svg)
        if l_spec is not None:
            label_specs.append(l_spec)
        if arch_used == "top":
            top_arch_by_lane[lane_key] = top_arch_by_lane.get(lane_key, 0) + 1
        elif arch_used == "bottom":
            bot_arch_by_lane[lane_key] = bot_arch_by_lane.get(lane_key, 0) + 1

    edge_labels_svg = _resolve_and_render_edge_labels(label_specs, nodes)
    nodes_svg = [_render_node_svg(n, node_scenarios.get(n["id"], set())) for n in nodes]
    for n in nodes:
        n.pop("_col_rank", None)

    fields_cnt = len(model.get("fields") or [])
    repo_cnt = len(model.get("repo_files") or [])
    safe_json = json.dumps(model, ensure_ascii=False, indent=2).replace("</", "<\\/")
    safe_snippets_json = json.dumps(source_snippets, ensure_ascii=False).replace("</", "<\\/")

    template_html = TEMPLATE_PATH.read_text(encoding="utf-8")
    replacements = {
        "__PAGE_TITLE__": _esc(title),
        "__VIEW2_LABEL__": _esc(view2_label),
        "__FIELDS_COUNT__": str(fields_cnt),
        "__REPO_COUNT__": str(repo_cnt),
        "__CANVAS_W__": str(canvas_w),
        "__CANVAS_H__": str(canvas_h),
        "__SVG_SWIMLANES__": "".join(lanes_svg),
        "__SVG_ISOLATIONS__": "".join(isos_svg),
        "__SVG_EDGES__": "".join(edges_svg),
        "__SVG_NODES__": "".join(nodes_svg),
        "__SVG_EDGE_LABELS__": "".join(edge_labels_svg),
        "__MODEL_JSON__": safe_json,
        "__SNIPPETS_JSON__": safe_snippets_json,
    }
    html_str = template_html
    for placeholder, val in replacements.items():
        html_str = html_str.replace(placeholder, val)

    return html_str, ai_brief_md


def main() -> int:
    ap = argparse.ArgumentParser(description="Compile skill_model.json into an interactive offline HTML visualization canvas.")
    ap.add_argument("model_json", type=Path, help="Path to skill_model.json or an existing compiled visual HTML")
    ap.add_argument("--out", type=Path, required=True, help="Output HTML file path")
    ap.add_argument("--out-md", type=Path, default=None, help="Optional output path for the ultra-compact Mermaid + Markdown AI brief")
    ap.add_argument("--inventory", type=Path, default=None, help="Optional skill_inventory.json for automatic metadata enrichment")
    ap.add_argument("--source-root", type=Path, default=None, help="Optional source root directory for embedding clickable line-range source snippets")
    ap.add_argument("--verify", action="store_true", help="Run hard-gate verification in-process right after compiling (one-shot build + verify)")
    ap.add_argument("--lenient", action="store_true", help="Skip strict unknown-key preflight validation on skill_model.json")
    args = ap.parse_args()

    if not args.model_json.is_file():
        print(f"Error: model file not found: {args.model_json}", file=sys.stderr)
        return 1

    try:
        raw_input = args.model_json.read_text(encoding="utf-8")
        if args.model_json.suffix.lower() in {".html", ".htm"}:
            m = re.search(r'<script[^>]*id=["\']skill-visual-model["\'][^>]*>(.*?)</script>', raw_input, re.S | re.I)
            if not m:
                print(f"Error: no #skill-visual-model JSON block found in {args.model_json}", file=sys.stderr)
                return 1
            model = json.loads(m.group(1).replace("<\\/", "</"))
            for n in model.get("nodes") or []:
                n.pop("bbox", None)
        else:
            model = json.loads(raw_input)
    except Exception as exc:
        print(f"Error: invalid JSON/HTML model in {args.model_json}: {exc}", file=sys.stderr)
        return 1

    if not args.lenient:
        preflight_errors = validate_model_preflight(model)
        if preflight_errors:
            print(json.dumps({"ok": False, "stage": "model_preflight", "errors": preflight_errors}, ensure_ascii=False, indent=2), file=sys.stderr)
            return 1

    inv = None
    if args.inventory is not None:
        if not args.inventory.is_file():
            print(f"Error: inventory file not found: {args.inventory}", file=sys.stderr)
            return 1
        inv = json.loads(args.inventory.read_text(encoding="utf-8"))

    html_out, brief_md = build_html(model, inv=inv, source_root=args.source_root)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html_out, encoding="utf-8")

    md_written: str | None = None
    if args.out_md is not None:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(brief_md, encoding="utf-8")
        md_written = str(args.out_md)

    summary_out: dict[str, Any] = {
        "written": str(args.out),
        "written_md": md_written,
        "bytes": len(html_out.encode("utf-8")),
        "nodes": len(model.get("nodes") or []),
        "edges": len(model.get("edges") or []),
        "fields": len(model.get("fields") or []),
        "repo_files": len(model.get("repo_files") or []),
    }

    if args.verify:
        sys.path.insert(0, str(Path(__file__).parent))
        import verify_html as verifier_mod
        vres = verifier_mod.verify(args.out, inventory_path=args.inventory)
        summary_out["verify"] = vres
        print(json.dumps(summary_out, ensure_ascii=False, indent=2))
        return 0 if vres["ok"] else 1

    print(json.dumps(summary_out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
