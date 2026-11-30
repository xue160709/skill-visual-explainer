#!/usr/bin/env python3
"""Deterministic verifier for self-contained Skill Visualization HTML files (stdlib only).

Validates completeness and logic clarity across 6 deterministic checks:
  1. Offline self-containment: zero external CDN <script>/<link>/@import URLs.
  2. Design System & JS/JSON syntax: required 7-role CSS tokens, <svg> canvas,
     embedded `#skill-visual-model` JSON validity, and `node --check` on inline JS.
  3. Completeness & Logic-5-Questions check:
     - Rejects truncation/placeholder phrases ("其余略", "同上", "省略", "TODO", etc.).
     - Requires every canvas node to answer all 5 Logic Questions (`why_exists`,
       `executor_boundary`, `io` + `data_delta`, `skill_logic` with exact `Lxx-Lyy`
       + `prompt_or_cmd`, and `failure_handling` / diamond `predicate`).
  4. Topology, Path Simulator & SVG Non-Overlap check:
     - Valid edge endpoints, zero orphan nodes, diamond `out_degree >= 2` with edge
       labels, every edge covered by at least 1 named simulation scenario, and
       0 pixel bounding-box overlap between nodes.
  5. Exact Line-Range Truthfulness check (with --inventory):
     - Cross-checks every `file:Lstart-Lend`, `repo_files.span`, and symbol
       `[Lstart-Lend]` against real file line counts in `skill_inventory.json`.
  6. Deep Inventory Coverage & Branch Reconciliation check (with --inventory):
     - 100% of core Skill MDs, references, agent defs, configs, and scripts in View 3;
     - Every SKILL.md, agent def, and workflow script bound to >= 1 canvas node;
     - SKILL.md workflow H2 section line-span coverage;
     - 100% detected subagents & 100% high-priority branch scopes accounted for.

Usage:
  python3 verify_html.py /path/to/visual.html --inventory /tmp/skill_inventory.json
"""
from __future__ import annotations

import argparse
import html as html_mod
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

TRUNCATION_PROSE_RE = re.compile(
    r"(其余.{0,8}略|以下省略|此处省略|字段省略|内容省略|同上略|以此类推|\bTODO\b|\bTBD\b|待补充|^\s*\.{3,}\s*$|^\s*…+\s*$|^\s*略\s*$)",
    re.I,
)

SPAN_RE = re.compile(r"\bL(\d+)-L(\d+)\b")
FILE_SPAN_RE = re.compile(r"([A-Za-z0-9_./\-\u4e00-\u9fff]+\.[A-Za-z0-9]+):L(\d+)-L(\d+)")
VALID_ROLES = {"prep", "ai", "branch", "subagent", "gate", "cat", "danger"}
VALID_WRITERS = {"AI", "脚本", "派生"}


def _check_no_truncation(text: Any, label: str, errors: list[str]) -> None:
    s = str(text or "").strip()
    if not s:
        return
    # Catch standalone placeholder strings immediately ("...", "…", "略")
    if re.match(r"^(\.{3,}|…+|略|同上|待补充|TODO|TBD)$", s, re.I):
        errors.append(f"Completeness violation in {label}: standalone placeholder '{s}'")
        return
    # Strip quoted/backticked meta-examples (e.g. 严禁写 `TODO` 或 "其余略") and prohibition meta-clauses
    if re.search(r"(严禁|禁止|不得|杜绝|拦截|拒收).{0,24}(省略|其余|同上|TODO|TBD)", s, re.I):
        return
    cleaned = re.sub(r"(`[^`]+`|\"[^\"]+\"|'[^']+'|“[^”]+”|「[^」]+」)", "", s)
    m = TRUNCATION_PROSE_RE.search(cleaned)
    if m:
        errors.append(f"Completeness violation in {label}: found banned truncation phrase '{m.group(0)}' in '{s[:80]}'")


def _parse_span(span_str: str) -> tuple[int, int] | None:
    m = SPAN_RE.search(str(span_str or ""))
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def _spans_overlap(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] <= b[1] and b[0] <= a[1]


def _verify_model_structure_and_logic(model: dict[str, Any], errors: list[str], warnings: list[str]) -> dict[str, Any]:
    nodes = model.get("nodes") or []
    edges = model.get("edges") or []
    fields = model.get("fields") or []
    repo_files = model.get("repo_files") or []
    scenarios = model.get("scenarios") or []

    if not nodes:
        errors.append("SKILL_MODEL has 0 nodes.")
        return {}

    node_ids: set[str] = set()
    for n in nodes:
        nid = str(n.get("id", "")).strip()
        if not nid:
            errors.append("Found node without 'id'.")
            continue
        if nid in node_ids:
            errors.append(f"Duplicate node id: '{nid}'.")
        node_ids.add(nid)

        # Logic 5 Questions check
        why = str(n.get("why_exists", "")).strip()
        if len(why) < 18:
            errors.append(f"Node '{nid}' failed Q1 (why_exists): must explain why step exists & counterfactual (>=18 chars).")
        _check_no_truncation(why, f"node[{nid}].why_exists", errors)

        role = str(n.get("role", "")).strip()
        if role not in VALID_ROLES:
            errors.append(f"Node '{nid}' failed Q2 (role): '{role}' not in {sorted(VALID_ROLES)}.")
        exec_b = str(n.get("executor_boundary", "")).strip()
        if len(exec_b) < 10:
            errors.append(f"Node '{nid}' failed Q2 (executor_boundary): must explain AI vs deterministic script boundary (>=10 chars).")
        _check_no_truncation(exec_b, f"node[{nid}].executor_boundary", errors)

        io = n.get("io") or {}
        inp = str(io.get("input", "")).strip()
        outp = str(io.get("output", "")).strip()
        delta = str(io.get("data_delta", "")).strip()
        if not inp or not outp or len(delta) < 12:
            errors.append(f"Node '{nid}' failed Q3 (io + data_delta): must provide input, output, and substantive data_delta (>=12 chars).")
        _check_no_truncation(inp, f"node[{nid}].io.input", errors)
        _check_no_truncation(outp, f"node[{nid}].io.output", errors)
        _check_no_truncation(delta, f"node[{nid}].io.data_delta", errors)

        sl = n.get("skill_logic") or {}
        entry_ref = str(sl.get("entry_ref", "")).strip()
        if not FILE_SPAN_RE.search(entry_ref):
            errors.append(f"Node '{nid}' failed Q4 (skill_logic.entry_ref): must cite exact 'file:Lstart-Lend' (got '{entry_ref}').")
        clauses = sl.get("clauses") or []
        if not isinstance(clauses, list) or len(clauses) < 1:
            errors.append(f"Node '{nid}' failed Q4 (skill_logic.clauses): must list >= 1 rule clause.")
        for idx, cl in enumerate(clauses):
            _check_no_truncation(cl, f"node[{nid}].clauses[{idx}]", errors)
        if not str(sl.get("prompt_or_cmd", "")).strip():
            errors.append(f"Node '{nid}' failed Q4 (skill_logic.prompt_or_cmd): must provide real Prompt skeleton or CLI command.")

        if n.get("shape") == "subagent" or role == "subagent":
            sc = sl.get("subagent_contract")
            req_sc_keys = ("agent_name", "definition_ref", "dispatch_via", "permissions", "workspace_mode", "context_passed", "return_contract")
            if not isinstance(sc, dict) or any(not str(sc.get(k, "")).strip() for k in req_sc_keys):
                errors.append(f"Subagent node '{nid}' missing complete skill_logic.subagent_contract ({req_sc_keys}).")

        fail_h = str(n.get("failure_handling", "")).strip()
        if len(fail_h) < 10:
            errors.append(f"Node '{nid}' failed Q5 (failure_handling): must explain failure/rejection behavior (>=10 chars).")
        _check_no_truncation(fail_h, f"node[{nid}].failure_handling", errors)

        if n.get("shape") == "diamond" and len(str(n.get("predicate", "")).strip()) < 8:
            errors.append(f"Diamond node '{nid}' failed Q5 (predicate): must specify exact branching condition & line ref.")

        for sf in n.get("step_fields") or []:
            _check_no_truncation(sf.get("path"), f"node[{nid}].step_fields.path", errors)
            _check_no_truncation(sf.get("desc"), f"node[{nid}].step_fields.desc", errors)

    # Topology & edge checks
    in_deg = {nid: 0 for nid in node_ids}
    out_edges_by_node: dict[str, list[dict[str, Any]]] = {nid: [] for nid in node_ids}
    named_scen_ids = {str(s.get("id")) for s in scenarios if s.get("id") and s.get("id") != "all"}

    for idx, e in enumerate(edges):
        eid = e.get("id", f"edge#{idx}")
        src = e.get("from", "")
        dst = e.get("to", "")
        if src not in node_ids or dst not in node_ids:
            errors.append(f"Edge '{eid}' has invalid endpoint(s): from='{src}', to='{dst}'.")
            continue
        if src == dst and e.get("style") != "loopback":
            errors.append(f"Edge '{eid}' is a self-loop on '{src}' without style='loopback'.")
        in_deg[dst] += 1
        out_edges_by_node[src].append(e)

        escen = [s for s in (e.get("scenarios") or []) if s != "all"]
        if not escen:
            errors.append(f"Edge '{eid}' ({src} -> {dst}) is not bound to any specific simulation scenario (scenarios[] cannot be empty).")
        else:
            unknown = [s for s in escen if s not in named_scen_ids]
            if unknown:
                errors.append(f"Edge '{eid}' references undefined scenario ID(s): {unknown}.")

    if len(nodes) > 1:
        orphans = [nid for nid in node_ids if in_deg[nid] == 0 and len(out_edges_by_node[nid]) == 0]
        if orphans:
            errors.append(f"Disconnected orphan node(s) on canvas: {orphans}.")

    diamond_nodes = [n for n in nodes if n.get("shape") == "diamond"]
    for dn in diamond_nodes:
        dnid = dn["id"]
        outs = out_edges_by_node.get(dnid, [])
        if len(outs) < 2:
            errors.append(f"Diamond decision node '{dnid}' has only {len(outs)} outgoing edge(s); must have >= 2 branches.")
        unlabeled = [e.get("id", f"{dnid}->{e.get('to')}") for e in outs if not str(e.get("label", "")).strip()]
        if unlabeled:
            errors.append(f"Diamond decision node '{dnid}' has outgoing branch edge(s) without condition label: {unlabeled}.")

    has_branching = len(diamond_nodes) > 0 or any(e.get("style") == "loopback" for e in edges)
    if has_branching and len(named_scen_ids) < 3:
        errors.append(
            f"Workflow has branches/loopbacks, but Path Simulator only defines {len(named_scen_ids)} specific scenario(s); must define >= 3 (e.g., happy path, branch variant, gate rejection)."
        )
    elif not has_branching and len(named_scen_ids) < 1:
        errors.append("Path Simulator must define at least 1 named execution scenario in addition to 'all'.")

    # SVG bounding-box collision check
    bboxes = [(n["id"], n.get("bbox")) for n in nodes if isinstance(n.get("bbox"), dict)]
    for i in range(len(bboxes)):
        id_a, ba = bboxes[i]
        for j in range(i + 1, len(bboxes)):
            id_b, bb = bboxes[j]
            overlap_x = ba["x"] < bb["x"] + bb["w"] and bb["x"] < ba["x"] + ba["w"]
            overlap_y = ba["y"] < bb["y"] + bb["h"] and bb["y"] < ba["y"] + ba["h"]
            if overlap_x and overlap_y:
                errors.append(f"SVG node overlap detected between '{id_a}' ({ba}) and '{id_b}' ({bb}).")

    # Fields & Repo views completeness
    if not fields:
        errors.append("View 2 (fields[]) is empty; must document produced schema fields or state/artifact contracts.")
    for idx, f in enumerate(fields):
        fpath = str(f.get("path", "")).strip()
        fdesc = str(f.get("desc", "")).strip()
        fwriter = str(f.get("writer", "AI")).strip()
        if not fpath or len(fdesc) < 6:
            errors.append(f"Field #{idx} ('{fpath}') missing path or substantive desc (>=6 chars).")
        if fwriter not in VALID_WRITERS:
            errors.append(f"Field '{fpath}' has invalid writer '{fwriter}'; must be one of {sorted(VALID_WRITERS)}.")
        _check_no_truncation(fpath, f"fields[{idx}].path", errors)
        _check_no_truncation(fdesc, f"fields[{idx}].desc", errors)

    if not repo_files:
        errors.append("View 3 (repo_files[]) is empty.")
    for rf in repo_files:
        rfile = str(rf.get("file", "")).strip()
        rpurp = str(rf.get("purpose", "")).strip()
        rspan = str(rf.get("span", "")).strip()
        if not rfile or not re.match(r"^L1-L\d+$", rspan) or len(rpurp) < 8:
            errors.append(f"repo_files entry '{rfile}' must have exact 'L1-LN' span and purpose (>=8 chars).")
        if not (rf.get("highlights") or []):
            errors.append(f"repo_files entry '{rfile}' must list >= 1 section/symbol line-range highlight in highlights[].")
        _check_no_truncation(rpurp, f"repo_files[{rfile}].purpose", errors)

    return {
        "nodes_count": len(nodes),
        "diamond_nodes_count": len(diamond_nodes),
        "edges_count": len(edges),
        "scenarios_count": len(scenarios),
        "fields_count": len(fields),
        "repo_files_count": len(repo_files),
    }


def _resolve_inv_file(ref_path: str, exact_map: dict[str, dict[str, Any]], by_name: dict[str, list[dict[str, Any]]]) -> tuple[dict[str, Any] | None, str | None]:
    clean = ref_path.strip().lstrip("./")
    if clean in exact_map:
        return exact_map[clean], None
    suffix_matches = [v for k, v in exact_map.items() if k.endswith("/" + clean)]
    if len(suffix_matches) == 1:
        return suffix_matches[0], None
    cands = by_name.get(Path(clean).name, [])
    if len(cands) == 1:
        return cands[0], None
    if len(cands) > 1:
        return None, f"Ambiguous basename '{ref_path}' matches multiple files {[c['file'] for c in cands]}; use relative path."
    return None, None


def _check_inventory_coverage(
    html: str,
    model: dict[str, Any] | None,
    inv: dict[str, Any],
    errors: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    exact_map: dict[str, dict[str, Any]] = {}
    by_name: dict[str, list[dict[str, Any]]] = {}

    all_inv_items = (
        list(inv.get("markdown_files", []))
        + list(inv.get("python_scripts", []))
        + list(inv.get("other_scripts", []))
        + list(inv.get("config_files", []))
    )
    for item in all_inv_items:
        exact_map[item["file"]] = item
        by_name.setdefault(Path(item["file"]).name, []).append(item)

    # 1. Core asset coverage in View 3 (repo_files) AND Canvas Node Binding
    core_view3_files: list[str] = []
    must_bind_canvas_files: list[str] = []
    for md in inv.get("markdown_files", []):
        if md.get("kind") in {"skill_entry", "reference", "agent_definition"}:
            core_view3_files.append(md["file"])
        if md.get("kind") in {"skill_entry", "agent_definition"}:
            must_bind_canvas_files.append(md["file"])
    for py in inv.get("python_scripts", []):
        core_view3_files.append(py["file"])
        must_bind_canvas_files.append(py["file"])
    for osc in inv.get("other_scripts", []):
        core_view3_files.append(osc["file"])
        must_bind_canvas_files.append(osc["file"])
    for cfg in inv.get("config_files", []):
        core_view3_files.append(cfg["file"])

    repo_entries = (model or {}).get("repo_files") or []
    repo_resolved_files: set[str] = set()
    for rf in repo_entries:
        matched, amb_err = _resolve_inv_file(str(rf.get("file", "")), exact_map, by_name)
        if amb_err:
            errors.append(amb_err)
        elif matched:
            repo_resolved_files.add(matched["file"])
            # Check total line count truthfulness!
            sp = _parse_span(rf.get("span", ""))
            real_ln = matched["lines"]
            if sp and real_ln > 0 and (sp[0] != 1 or sp[1] != real_ln):
                errors.append(
                    f"Line count mismatch in repo_files for '{matched['file']}': claimed '{rf.get('span')}', real span is 'L1-L{real_ln}'."
                )
            for hl in rf.get("highlights") or []:
                hsp = _parse_span(hl)
                if hsp and (hsp[0] < 1 or hsp[1] < hsp[0] or (real_ln > 0 and hsp[1] > real_ln)):
                    errors.append(
                        f"Out-of-bounds highlight line span in repo_files['{matched['file']}']: '{hl}' exceeds real lines ({real_ln})."
                    )

    missing_in_view3 = [f for f in core_view3_files if f not in repo_resolved_files]
    if missing_in_view3:
        errors.append(f"Missing inventory files in View 3 (repo_files[]): {missing_in_view3}")

    # Check canvas node bindings + exact file:Lstart-Lend bounds across all nodes
    exempt_utils = set(((model or {}).get("meta") or {}).get("unreferenced_utility_files") or [])
    canvas_bound_files: set[str] = set()
    node_file_spans: dict[str, list[tuple[int, int]]] = {}
    referenced_scopes: set[str] = set()

    for n in (model or {}).get("nodes") or []:
        nid = n.get("id", "?")
        sl = n.get("skill_logic") or {}
        ref_strings = [sl.get("entry_ref", ""), *(sl.get("reference_refs") or [])]
        sc = sl.get("subagent_contract")
        if isinstance(sc, dict) and sc.get("definition_ref"):
            ref_strings.append(sc["definition_ref"])
        ref_strings.extend(sl.get("clauses") or [])

        for rs in ref_strings:
            for m in FILE_SPAN_RE.finditer(str(rs or "")):
                f_tok, s_ln, e_ln = m.group(1), int(m.group(2)), int(m.group(3))
                matched, amb_err = _resolve_inv_file(f_tok, exact_map, by_name)
                if amb_err:
                    errors.append(f"Node '{nid}': {amb_err}")
                elif matched:
                    real_ln = matched["lines"]
                    if s_ln < 1 or e_ln < s_ln or (real_ln > 0 and e_ln > real_ln):
                        errors.append(
                            f"Hallucinated/out-of-bounds line range in node '{nid}': '{f_tok}:L{s_ln}-L{e_ln}' (real lines: {real_ln})."
                        )
                    canvas_bound_files.add(matched["file"])
                    node_file_spans.setdefault(matched["file"], []).append((s_ln, e_ln))

        for cref in n.get("code_refs") or []:
            cfile = str(cref.get("file", ""))
            matched, amb_err = _resolve_inv_file(cfile, exact_map, by_name)
            if amb_err:
                errors.append(f"Node '{nid}' code_refs: {amb_err}")
            elif matched:
                mfile = matched["file"]
                real_ln = matched["lines"]
                canvas_bound_files.add(mfile)
                csp = _parse_span(cref.get("span", ""))
                if csp and real_ln > 0 and (csp[0] < 1 or csp[1] < csp[0] or csp[1] > real_ln):
                    errors.append(
                        f"Out-of-bounds code_ref span in node '{nid}' for '{mfile}': '{cref.get('span')}' (real lines: {real_ln})."
                    )
                inv_syms: dict[str, str] = matched.get("symbols") or {}
                for sym_str in cref.get("symbols") or []:
                    ssp = _parse_span(sym_str)
                    if ssp and real_ln > 0 and (ssp[0] < 1 or ssp[1] < ssp[0] or ssp[1] > real_ln):
                        errors.append(
                            f"Out-of-bounds symbol line span in node '{nid}' for '{mfile}': '{sym_str}' (real lines: {real_ln})."
                        )
                    # Match against high-priority scopes
                    sym_clean = sym_str.split("[")[0].strip().rstrip("()")
                    if sym_clean:
                        referenced_scopes.add(f"{mfile}::{sym_clean}")
                    if ssp:
                        for sym_name, sym_span_str in inv_syms.items():
                            isp = _parse_span(sym_span_str)
                            if isp and _spans_overlap(ssp, isp):
                                referenced_scopes.add(f"{mfile}::{sym_name}")

    unbound_core = [
        f for f in must_bind_canvas_files
        if f not in canvas_bound_files and f not in exempt_utils
    ]
    if unbound_core:
        errors.append(
            f"Core SKILL.md / agent / script files are listed only in View 3 or omitted from canvas workflow nodes: {unbound_core}"
        )

    # 2. SKILL.md workflow H2 section coverage check
    uncovered_h2: list[str] = []
    for md in inv.get("markdown_files", []):
        if md.get("kind") != "skill_entry":
            continue
        mfile = md["file"]
        covered_spans = list(node_file_spans.get(mfile, []))
        for h2 in md.get("workflow_h2_sections") or []:
            hsp = _parse_span(h2["span"])
            if hsp and not any(_spans_overlap(hsp, cs) for cs in covered_spans):
                uncovered_h2.append(f"{mfile} -> '## {h2['title']}' ({h2['span']})")
    if uncovered_h2:
        errors.append(
            f"SKILL.md workflow H2 section(s) not covered by any canvas node's skill_logic line spans: {uncovered_h2}"
        )

    # 3. Subagent coverage
    sub_block = inv.get("subagents") or {}
    detected_names: list[str] = list(sub_block.get("detected_names") or [])
    sub_defs: list[dict[str, Any]] = list(sub_block.get("definitions") or [])
    sub_invs: list[dict[str, Any]] = list(sub_block.get("invocations") or [])
    html_lower = html.lower()

    missing_subagents = [name for name in detected_names if name.lower() not in html_lower]
    if missing_subagents:
        errors.append(f"Missing detected subagents in HTML: {missing_subagents}")

    if (sub_defs or detected_names) and model is not None:
        has_sub_node = any(
            n.get("shape") == "subagent"
            or n.get("role") == "subagent"
            or bool((n.get("skill_logic") or {}).get("subagent_contract"))
            for n in (model.get("nodes") or [])
        )
        if not has_sub_node:
            errors.append("Inventory detected subagent definitions/targets, but canvas has 0 Subagent nodes or subagent_contract blocks.")

    # 4. Schema field coverage cross-check
    inv_schemas = inv.get("schema_definitions") or []
    expected_schema_fields = sorted({
        f["name"]
        for s in inv_schemas
        for f in (s.get("fields") or [])
        if f.get("name")
    })
    missing_schema_fields: list[str] = []
    if expected_schema_fields and model is not None:
        documented_paths = " ".join(str(f.get("path", "")) for f in (model.get("fields") or []))
        missing_schema_fields = [fn for fn in expected_schema_fields if fn not in documented_paths]
        cov_ratio = 1.0 - (len(missing_schema_fields) / len(expected_schema_fields))
        if cov_ratio < 0.8:
            errors.append(
                f"Schema field coverage too low ({cov_ratio:.0%} < 80%): missing extracted schema fields {missing_schema_fields[:15]}"
            )
        elif missing_schema_fields:
            warnings.append(f"Minor schema fields not matched verbatim in fields[]: {missing_schema_fields[:10]}")

    # 5. Branch visualization & 100% High-Priority Scope Reconciliation
    branch_block = inv.get("branch_signals") or {}
    code_branches = list(branch_block.get("code_branches") or [])
    doc_branches = list(branch_block.get("doc_branches") or [])
    high_scopes = list(branch_block.get("high_priority_scopes") or [])
    polygon_count = len(re.findall(r"<polygon\b", html, re.I))

    if (code_branches or doc_branches) and polygon_count == 0:
        errors.append(
            f"Inventory detected {len(code_branches) + len(doc_branches)} branch signals, but SVG has 0 <polygon> diamond decision nodes."
        )

    valid_node_ids = {n["id"] for n in ((model or {}).get("nodes") or [])}
    for entry in (model or {}).get("high_priority_branch_ledger") or []:
        sc_id = str(entry.get("scope", "")).strip()
        mapped = str(entry.get("mapped_node", "")).strip()
        note = str(entry.get("note", "")).strip()
        if sc_id and (mapped in valid_node_ids or (mapped == "internal_guard" and len(note) >= 8)):
            referenced_scopes.add(sc_id)
        elif sc_id:
            errors.append(
                f"Invalid high_priority_branch_ledger entry for '{sc_id}': mapped_node must be a valid node id or 'internal_guard' with note (>=8 chars)."
            )

    unaccounted_scopes = [s["scope"] for s in high_scopes if s["scope"] not in referenced_scopes]
    if unaccounted_scopes:
        errors.append(
            f"{len(unaccounted_scopes)}/{len(high_scopes)} high-priority branch scope(s) not bound to any canvas node code_refs or high_priority_branch_ledger: {unaccounted_scopes[:12]}"
        )

    return {
        "core_files_total": len(core_view3_files),
        "missing_in_view3": missing_in_view3,
        "unbound_canvas_files": unbound_core,
        "uncovered_skill_h2_sections": uncovered_h2,
        "detected_subagents_total": len(detected_names),
        "subagent_invocations_total": len(sub_invs),
        "diamond_nodes_count": polygon_count,
        "extracted_schema_fields_total": len(expected_schema_fields),
        "high_priority_scopes_reconciled": f"{len(high_scopes) - len(unaccounted_scopes)}/{len(high_scopes)}",
    }


def verify(html_path: Path, inventory_path: Path | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if not html_path.is_file():
        return {"ok": False, "errors": [f"File not found: {html_path}"], "warnings": []}

    html = html_path.read_text(encoding="utf-8")

    # 1. Offline CDN & external asset gate
    ext_scripts = re.findall(r'<script[^>]+src=["\'](https?://[^"\']+)["\']', html, re.I)
    ext_links = re.findall(r'<link[^>]+href=["\'](https?://[^"\']+)["\']', html, re.I)
    ext_imports = re.findall(r'@import\s+url\(["\']?(https?://[^"\')]+)', html, re.I)
    if ext_scripts or ext_links or ext_imports:
        errors.append(f"External network/CDN dependencies forbidden: {ext_scripts + ext_links + ext_imports}")

    # 2. Design System & Canvas structural hard gate
    if "<svg" not in html.lower():
        errors.append("Missing <svg> flowchart canvas on homepage.")
    required_ds_tokens = [
        "--canvas-bg",
        "--prep",
        "--ai",
        "--branch",
        "--subagent",
        "--gate",
        "--cat",
        "--danger",
        "radial-gradient",
        "inspector-drawer",
    ]
    missing_ds = [tok for tok in required_ds_tokens if tok not in html]
    if missing_ds:
        errors.append(f"Missing required Design System tokens/components: {missing_ds}")

    # 3. Parse embedded #skill-visual-model JSON + check executable inline JS syntax
    script_blocks = re.findall(r"<script([^>]*)>(.*?)</script>", html, re.S | re.I)
    node_bin = shutil.which("node")
    js_checked = 0
    model: dict[str, Any] | None = None

    for idx, (attrs, body) in enumerate(script_blocks, 1):
        attrs_lower = attrs.lower()
        if "application/json" in attrs_lower:
            if 'id="skill-visual-model"' in attrs_lower or "id='skill-visual-model'" in attrs_lower:
                try:
                    model = json.loads(html_mod.unescape(body) if "&quot;" in body and "{" not in body[:20] else body)
                except Exception as exc:
                    errors.append(f"Invalid JSON in #skill-visual-model: {exc}")
            continue

        if not body.strip():
            continue
        if not node_bin:
            warnings.append("`node` not found in PATH; skipped JS syntax check.")
        else:
            with tempfile.NamedTemporaryFile(suffix=".js", mode="w", encoding="utf-8") as tmp:
                tmp.write(body)
                tmp.flush()
                proc = subprocess.run([node_bin, "--check", tmp.name], capture_output=True, text=True)
                js_checked += 1
                if proc.returncode != 0:
                    errors.append(f"Inline <script> #{idx} JS syntax error: {proc.stderr.strip()}")

    if model is None:
        errors.append(
            "Missing `<script type=\"application/json\" id=\"skill-visual-model\">` block; generate HTML via `scripts/build_visual_html.py` so Logic-5-Questions and topology gates can be verified."
        )
    else:
        model_stats = _verify_model_structure_and_logic(model, errors, warnings)
    if model is None:
        model_stats = {}

    # 4. Inventory cross-verification
    coverage: dict[str, Any] | None = None
    if inventory_path is not None:
        if not inventory_path.is_file():
            errors.append(f"Inventory file not found: {inventory_path}")
        else:
            try:
                inv = json.loads(inventory_path.read_text(encoding="utf-8"))
                coverage = _check_inventory_coverage(html, model, inv, errors, warnings)
            except Exception as exc:
                errors.append(f"Failed to parse/verify inventory JSON ({inventory_path}): {exc}")
    else:
        warnings.append("Ran without --inventory; pass `--inventory /tmp/skill_inventory.json` for full coverage & line-truthfulness gate.")

    result: dict[str, Any] = {
        "ok": len(errors) == 0,
        "file": str(html_path),
        "bytes": len(html.encode("utf-8")),
        "js_blocks_checked": js_checked,
        "model_stats": model_stats,
        "errors": errors,
        "warnings": warnings,
    }
    if coverage is not None:
        result["coverage"] = coverage
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Hard-gate verifier for self-contained Skill visualization HTML.")
    ap.add_argument("html_file", type=Path)
    ap.add_argument(
        "--inventory",
        type=Path,
        default=None,
        help="Required for delivery: skill_inventory.json from scan_skill_repo.py",
    )
    args = ap.parse_args()
    res = verify(args.html_file, inventory_path=args.inventory)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
