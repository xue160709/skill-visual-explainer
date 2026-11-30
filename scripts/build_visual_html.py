#!/usr/bin/env python3
"""Deterministic HTML Canvas Compiler for skill-visual-explainer (stdlib only).

Compiles a structured `skill_model.json` (plus optional `--inventory` from
`scan_skill_repo.py` for automatic dependency & line-span enrichment) into a
100% offline, self-contained interactive studio HTML canvas adhering to
`references/design-system.md` and `references/canvas-blueprint.md`.

Why this exists:
  Decouples heavy CSS/SVG/JS UI boilerplate from the LLM's architecture analysis
  budget so the LLM spends 100% of its tokens explaining the workflow, logic 5
  questions, branch predicates, subagent contracts, prompts, and complete schemas.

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

ROLE_PALETTE: dict[str, dict[str, str]] = {
    "prep":     {"main": "#0284c7", "soft": "#e0f2fe", "edge": "#38bdf8", "lane": "#f0f9ff", "label": "确定性预处理"},
    "ai":       {"main": "#4f46e5", "soft": "#eef2ff", "edge": "#818cf8", "lane": "#f5f7ff", "label": "AI 语义推理"},
    "branch":   {"main": "#7c3aed", "soft": "#f5f3ff", "edge": "#a78bfa", "lane": "#faf5ff", "label": "条件路由决策"},
    "subagent": {"main": "#0d9488", "soft": "#ccfbf1", "edge": "#2dd4bf", "lane": "#f0fdfa", "label": "Subagent 协作"},
    "gate":     {"main": "#059669", "soft": "#d1fae5", "edge": "#34d399", "lane": "#ecfdf5", "label": "确定性门禁/修复"},
    "cat":      {"main": "#d97706", "soft": "#fef3c7", "edge": "#f59e0b", "lane": "#fffbeb", "label": "下游汇总/落库"},
    "danger":   {"main": "#e11d48", "soft": "#ffe4e6", "edge": "#fb7185", "lane": "#fff1f2", "label": "异常回退/拦截"},
}


def _esc(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


def _wrap_svg_lines(text: str, max_chars: int = 16, max_lines: int = 2) -> list[str]:
    raw = str(text or "").strip()
    if not raw:
        return []
    explicit = [seg.strip() for seg in raw.splitlines() if seg.strip()]
    out: list[str] = []
    for seg in explicit:
        while len(seg) > max_chars and len(out) < max_lines:
            out.append(seg[:max_chars])
            seg = seg[max_chars:]
        if seg and len(out) < max_lines:
            out.append(seg)
    if len(out) == max_lines and len(raw.replace("\n", "")) > max_chars * max_lines:
        out[-1] = out[-1][: max(1, max_chars - 1)] + "…"
    return out[:max_lines]


def _enrich_with_inventory(model: dict[str, Any], inv: dict[str, Any] | None) -> None:
    """Enrich code_refs and repo_files with exact line counts & library classifications from inventory."""
    inv_by_file: dict[str, dict[str, Any]] = {}
    if inv:
        for item in inv.get("markdown_files", []):
            inv_by_file[item["file"]] = item
            inv_by_file[Path(item["file"]).name] = item
        for item in inv.get("python_scripts", []):
            inv_by_file[item["file"]] = item
            inv_by_file[Path(item["file"]).name] = item
        for item in inv.get("other_scripts", []):
            inv_by_file[item["file"]] = item
            inv_by_file[Path(item["file"]).name] = item
        for item in inv.get("config_files", []):
            inv_by_file[item["file"]] = item
            inv_by_file[Path(item["file"]).name] = item

    # Map file usage across nodes + merge step_fields into global fields[]
    used_by: dict[str, list[dict[str, str]]] = {}
    existing_fields: dict[tuple[str, str], dict[str, Any]] = {}
    for f in model.get("fields", []):
        key = (str(f.get("path", "")), str(f.get("step_id", "")))
        existing_fields[key] = f

    for node in model.get("nodes", []):
        nid = node["id"]
        ntitle = node.get("title", nid)

        def register_use(ref_str: str):
            fname = ref_str.split(":")[0].strip()
            if not fname:
                return
            for k in (fname, Path(fname).name):
                lst = used_by.setdefault(k, [])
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

        for cref in node.get("code_refs") or []:
            cfile = cref.get("file", "")
            register_use(cfile)
            matched = inv_by_file.get(cfile) or inv_by_file.get(Path(cfile).name)
            if matched:
                cref.setdefault("span", matched.get("span", ""))
                cref.setdefault("lines", matched.get("lines", 0))
                for lib_key in ("third_party_libs", "std_libs", "internal_modules"):
                    if lib_key not in cref and lib_key in matched:
                        cref[lib_key] = matched[lib_key]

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

    node_title_map = {n["id"]: n.get("title", n["id"]) for n in model.get("nodes", [])}
    for f in model.get("fields", []):
        if not f.get("step_title") and f.get("step_id") in node_title_map:
            f["step_title"] = node_title_map[f["step_id"]]

    for rf in model.get("repo_files", []):
        rfile = rf.get("file", "")
        matched = inv_by_file.get(rfile) or inv_by_file.get(Path(rfile).name)
        if matched:
            rf.setdefault("span", matched.get("span", ""))
            rf.setdefault("lines", matched.get("lines", 0))
            for lib_key in ("third_party_libs", "std_libs", "internal_modules"):
                if not rf.get(lib_key) and matched.get(lib_key):
                    rf[lib_key] = matched[lib_key]
        steps = used_by.get(rfile) or used_by.get(Path(rfile).name) or []
        rf["used_by_steps"] = steps


def _compute_layout(model: dict[str, Any]) -> tuple[int, int, list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministically assign non-overlapping (x, y, w, h) coordinates to nodes, swimlanes, and isolation boxes."""
    lanes = model.get("swimlanes") or [{"id": "default", "title": "核心执行工作流", "role": "ai"}]
    nodes = model.get("nodes") or []

    # Map distinct col numbers to evenly spaced column ranks so fractional cols never collide horizontally
    raw_cols = sorted({float(n.get("col", idx)) for idx, n in enumerate(nodes)})
    col_to_rank = {c: idx for idx, c in enumerate(raw_cols)}

    COL_LEFT = 54
    COL_STRIDE = 356
    LANE_MARGIN_X = 18
    LANE_TOP_START = 16
    LANE_GAP = 26
    LANE_HEADER_H = 88
    LANE_BOTTOM_PAD = 78
    ROW_STRIDE = 158

    default_sizes = {
        "rect": (224, 102),
        "diamond": (184, 118),
        "capsule": (208, 84),
        "subagent": (228, 108),
    }

    lane_geoms: list[dict[str, Any]] = []
    cur_y = LANE_TOP_START
    max_right = 1180

    nodes_by_lane: dict[str, list[dict[str, Any]]] = {ln["id"]: [] for ln in lanes}
    fallback_lane_id = lanes[0]["id"]
    for n in nodes:
        lid = n.get("lane") if n.get("lane") in nodes_by_lane else fallback_lane_id
        n["lane"] = lid
        nodes_by_lane[lid].append(n)

    for ln in lanes:
        lid = ln["id"]
        lnodes = nodes_by_lane.get(lid, [])
        if not lnodes:
            continue

        # Assign initial positions per node inside this swimlane
        by_col_rank: dict[int, list[dict[str, Any]]] = {}
        max_row_val = 0.0
        for idx, n in enumerate(lnodes):
            shape = n.get("shape", "rect")
            def_w, def_h = default_sizes.get(shape, (224, 102))
            w = int(n.get("w") or def_w)
            h = int(n.get("h") or def_h)
            c_rank = col_to_rank[float(n.get("col", idx))]
            r_val = float(n.get("row", 0))
            max_row_val = max(max_row_val, r_val)

            x = int(n["x"]) if "x" in n else int(COL_LEFT + c_rank * COL_STRIDE + (228 - w) // 2)
            y = int(n["y"]) if "y" in n else int(cur_y + LANE_HEADER_H + r_val * ROW_STRIDE + (108 - h) // 2)
            n["_geom"] = {"x": x, "y": y, "w": w, "h": h, "col_rank": c_rank, "row_val": r_val}
            by_col_rank.setdefault(c_rank, []).append(n)

        # Guarantee zero vertical overlap within same column
        for c_rank, col_nodes in by_col_rank.items():
            col_nodes.sort(key=lambda item: (item["_geom"]["y"], item["id"]))
            for i in range(1, len(col_nodes)):
                prev_g = col_nodes[i - 1]["_geom"]
                cur_g = col_nodes[i]["_geom"]
                min_y = prev_g["y"] + prev_g["h"] + 26
                if cur_g["y"] < min_y:
                    cur_g["y"] = min_y

        # Guarantee zero horizontal/2D overlap across any pair in the swimlane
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
        lane_h = max(188, lane_bottom_content - cur_y + LANE_BOTTOM_PAD)
        for n in lnodes:
            max_right = max(max_right, n["_geom"]["x"] + n["_geom"]["w"] + 64)
            # Persist clean integer bbox onto node for verifier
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
    canvas_h = max(420, cur_y + 20)
    for lg in lane_geoms:
        lg["w"] = canvas_w - LANE_MARGIN_X * 2

    # Isolation boxes computed around member node bboxes
    node_map = {n["id"]: n for n in nodes}
    iso_geoms: list[dict[str, Any]] = []
    for iso in model.get("isolation_boxes") or []:
        members = [node_map[nid] for nid in (iso.get("node_ids") or []) if nid in node_map]
        if not members:
            continue
        min_x = min(m["bbox"]["x"] for m in members) - 16
        min_y = min(m["bbox"]["y"] for m in members) - 28
        max_x = max(m["bbox"]["x"] + m["bbox"]["w"] for m in members) + 16
        max_y = max(m["bbox"]["y"] + m["bbox"]["h"] for m in members) + 14
        iso_geoms.append({
            "id": iso.get("id", "iso"),
            "title": iso.get("title", "上下文隔离边界"),
            "x": min_x,
            "y": min_y,
            "w": max_x - min_x,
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
    top_arch_idx: int,
    bot_arch_idx: int,
    out_deg: int = 1,
    in_deg: int = 1,
) -> tuple[str, dict[str, Any] | None, str]:
    src = node_map.get(edge.get("from", ""))
    dst = node_map.get(edge.get("to", ""))
    if not src or not dst:
        return "", None, "none"

    sb = src["bbox"]
    db = dst["bbox"]
    scx, scy = sb["x"] + sb["w"] / 2, sb["y"] + sb["h"] / 2
    dcx, dcy = db["x"] + db["w"] / 2, db["y"] + db["h"] / 2

    role = edge.get("role", "ai")
    pal = ROLE_PALETTE.get(role, ROLE_PALETTE["ai"])
    style = edge.get("style", "solid")
    same_lane = src["lane"] == dst["lane"]
    is_loopback = style == "loopback" or (same_lane and db["x"] + db["w"] <= sb["x"] + 12)

    # Detect same-lane forward multi-column skip edges that would otherwise slice through intermediate nodes
    span_left = min(sb["x"], db["x"])
    span_right = max(sb["x"] + sb["w"], db["x"] + db["w"])
    gap_left = min(sb["x"] + sb["w"], db["x"] + db["w"]) + 8
    gap_right = max(sb["x"], db["x"]) - 8
    spanned_lane_nodes = [
        n for n in all_nodes
        if n["lane"] == src["lane"]
        and n["bbox"]["x"] + n["bbox"]["w"] >= span_left
        and n["bbox"]["x"] <= span_right
    ]
    has_intermediate_in_lane = same_lane and gap_right > gap_left and any(
        n["id"] not in {src["id"], dst["id"]}
        and n["bbox"]["x"] < gap_right
        and n["bbox"]["x"] + n["bbox"]["w"] > gap_left
        for n in spanned_lane_nodes
    )

    marker_id = f"arr-{role if role in ROLE_PALETTE else 'ai'}"
    arch_used = "none"

    if same_lane and is_loopback:
        # Route backward loopbacks cleanly UNDER all spanned nodes in this swimlane
        arch_used = "bottom"
        band_bottom = max(n["bbox"]["y"] + n["bbox"]["h"] for n in spanned_lane_nodes) if spanned_lane_nodes else max(sb["y"] + sb["h"], db["y"] + db["h"])
        x1, y1 = scx, sb["y"] + sb["h"]
        x2, y2 = dcx, db["y"] + db["h"]
        arc_y = band_bottom + 36 + bot_arch_idx * 22
        d_path = f"M {x1:.1f} {y1:.1f} C {x1:.1f} {arc_y:.1f}, {x2:.1f} {arc_y:.1f}, {x2:.1f} {y2:.1f}"
        lx, ly = _bezier_point((x1, y1), (x1, arc_y), (x2, arc_y), (x2, y2), 0.5)
    elif has_intermediate_in_lane and dcx > scx:
        # Route forward cross-step bypass edges cleanly OVER all spanned nodes in this swimlane
        arch_used = "top"
        band_top = min(n["bbox"]["y"] for n in spanned_lane_nodes) if spanned_lane_nodes else min(sb["y"], db["y"])
        x1, y1 = scx, sb["y"]
        x2, y2 = dcx, db["y"]
        arc_y = band_top - 34 - top_arch_idx * 22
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
        # Cross-lane connection going leftward/downward or upward
        if abs(dcy - scy) > 90:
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
        # Standard left-to-right cubic Bezier; shift t toward spread-out side on fan-out/fan-in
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
        short_lbl = label if len(label) <= 14 else label[:13] + "…"
        est_w = sum(10.4 if ord(ch) > 127 else 6.2 for ch in short_lbl) + 12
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
        # 1. Push clear of any node bounding box
        for sp in specs:
            hw, hh = sp["w"] / 2 + 3, sp["h"] / 2 + 2
            for n in nodes:
                nb = n["bbox"]
                if (sp["lx"] + hw > nb["x"] and sp["lx"] - hw < nb["x"] + nb["w"]
                        and sp["ly"] + hh > nb["y"] and sp["ly"] - hh < nb["y"] + nb["h"]):
                    dist_up = abs(sp["ly"] - (nb["y"] - hh - 3))
                    dist_dn = abs((nb["y"] + nb["h"] + hh + 3) - sp["ly"])
                    sp["ly"] = (nb["y"] - hh - 3) if dist_up <= dist_dn else (nb["y"] + nb["h"] + hh + 3)

        # 2. Push apart overlapping sibling labels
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
    sub_lines = _wrap_svg_lines(node.get("subtitle", ""), max_chars=17 if shape != "diamond" else 13, max_lines=2)
    tip_svg = f"<title>{_esc(badge)} · {_esc(title)}&#10;{_esc(node.get('subtitle', ''))}</title>"

    if shape == "diamond":
        pts = f"{cx:.1f},{y:.1f} {x + w:.1f},{cy:.1f} {cx:.1f},{y + h:.1f} {x:.1f},{cy:.1f}"
        title_short = title if len(title) <= 13 else title[:12] + "…"
        sub_txt = sub_lines[0] if sub_lines else ""
        return (
            f'<g class="flow-node shape-diamond" id="node-{nid}" data-node-id="{nid}" '
            f'data-x="{x}" data-y="{y}" data-w="{w}" data-h="{h}" data-scenarios="{scen_attr}" filter="url(#cardShadow)">'
            f"{tip_svg}"
            f'<polygon points="{pts}" fill="{pal["soft"]}" stroke="{pal["main"]}" stroke-width="2.2"/>'
            f'<text x="{cx:.1f}" y="{cy - 15:.1f}" text-anchor="middle" font-size="9.5" font-weight="800" fill="{pal["main"]}">◆ {_esc(badge[:15])}</text>'
            f'<text x="{cx:.1f}" y="{cy + 3:.1f}" text-anchor="middle" font-size="11.8" font-weight="800" fill="#0f172a">{_esc(title_short)}</text>'
            f'<text x="{cx:.1f}" y="{cy + 20:.1f}" text-anchor="middle" font-size="9.8" fill="#475569">{_esc(sub_txt)}</text>'
            f"</g>"
        )

    if shape == "capsule":
        sub_svg = "".join(
            f'<text x="{x + 14}" y="{y + 52 + idx * 14}" font-size="10.4" fill="#475569">{_esc(line)}</text>'
            for idx, line in enumerate(sub_lines[:2])
        )
        return (
            f'<g class="flow-node shape-capsule" id="node-{nid}" data-node-id="{nid}" '
            f'data-x="{x}" data-y="{y}" data-w="{w}" data-h="{h}" data-scenarios="{scen_attr}" filter="url(#cardShadow)">'
            f"{tip_svg}"
            f'<rect class="node-border" x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="#ffffff" stroke="{pal["main"]}" stroke-width="1.9"/>'
            f'<rect x="{x + 10}" y="{y + 8}" width="{min(w - 20, max(68, len(badge) * 8 + 16))}" height="18" rx="9" fill="{pal["soft"]}"/>'
            f'<text x="{x + 18}" y="{y + 20}" font-size="9.8" font-weight="800" fill="{pal["main"]}">{_esc(badge[:20])}</text>'
            f'<text x="{x + 14}" y="{y + 38}" font-size="12.2" font-weight="800" fill="#0f172a">{_esc(title[:16])}</text>'
            f"{sub_svg}"
            f"</g>"
        )

    if shape == "subagent":
        sc = (node.get("skill_logic") or {}).get("subagent_contract") or {}
        perm_tag = f'{sc.get("permissions", "agent")} · {sc.get("workspace_mode", "inherit")}'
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
            f'<text x="{x + 12}" y="{y + 19.5}" font-size="9.8" font-weight="800" fill="{pal["main"]}">🤖 {_esc(badge[:15])}</text>'
            f'<text x="{x + w - 12}" y="{y + 19.5}" text-anchor="end" font-size="9.2" font-family="ui-monospace, monospace" font-weight="700" fill="#0f766e">{_esc(perm_tag[:20])}</text>'
            f'<text x="{x + 14}" y="{y + 47}" font-size="12.5" font-weight="800" fill="#0f172a">{_esc(title[:17])}</text>'
            f"{sub_svg}"
            f"</g>"
        )

    # Standard step rect
    clip_id = f"clip-top-{nid}"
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
        f'<text x="{x + 12}" y="{y + 15.5}" font-size="9.8" font-weight="800" fill="{pal["main"]}">{_esc(badge[:24])}</text>'
        f'<text x="{x + 14}" y="{y + 44}" font-size="12.5" font-weight="800" fill="#0f172a">{_esc(title[:17])}</text>'
        f"{sub_svg}"
        f"</g>"
    )


FILE_LINE_REF_RE = re.compile(r"([A-Za-z0-9_./\-\u4e00-\u9fff]+\.[A-Za-z0-9]+):L(\d+)-L(\d+)")
BRACKET_SPAN_RE = re.compile(r"\[L(\d+)-L(\d+)\]")


def _mermaid_safe_id(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", str(raw or "node"))
    if not cleaned or cleaned[0].isdigit():
        cleaned = "n_" + cleaned
    return cleaned


def _mermaid_label(text: str) -> str:
    return str(text or "").replace('"', "'").replace("\n", " ").replace("|", "/").strip()


def _build_ai_brief_markdown(model: dict[str, Any]) -> tuple[str, str]:
    """Generate an ultra-compact Markdown + Mermaid workflow brief for feeding to other AIs."""
    meta = model.get("meta") or {}
    title = meta.get("title") or "Skill 工作流速览"
    lanes = model.get("swimlanes") or []
    nodes = model.get("nodes") or []
    edges = model.get("edges") or []

    # 1. Compact Mermaid flowchart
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
        style = e.get("style", "solid")
        arrow = "-.->" if style in {"dashed", "loopback"} else "-->"
        lbl = _mermaid_label(e.get("label", ""))
        if lbl:
            m_lines.append(f'  {s_id} {arrow}|"{lbl}"| {t_id}')
        else:
            m_lines.append(f"  {s_id} {arrow} {t_id}")

    mermaid_code = "\n".join(m_lines)

    # 2. Ultra-compact Markdown brief
    md = [
        f"# {title}",
        "",
        "```mermaid",
        mermaid_code,
        "```",
        "",
        "## 步骤速览",
        "",
        "| 步骤 | 解决的问题 | 输入 → 输出 | 规范 / 代码行号 | 异常去向 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for n in nodes:
        t = _mermaid_label(n.get("title") or n["id"])
        why = _mermaid_label(n.get("why_exists", ""))
        io = n.get("io") or {}
        io_txt = f"{_mermaid_label(io.get('input', ''))} → {_mermaid_label(io.get('output', ''))}"
        sl = n.get("skill_logic") or {}
        refs = [sl.get("entry_ref", ""), *(sl.get("reference_refs") or [])]
        for cr in (n.get("code_refs") or [])[:2]:
            syms = cr.get("symbols") or []
            if syms:
                refs.append(f"{cr.get('file', '')}: {syms[0]}")
            elif cr.get("file"):
                refs.append(f"{cr['file']}:{cr.get('span', '')}")
        ref_txt = "；".join(r for r in refs if r)
        fail_txt = _mermaid_label(n.get("failure_handling", ""))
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

    return "\n".join(md) + "\n", mermaid_code


def _resolve_source_path(rel_path: str, candidate_roots: list[Path]) -> Path | None:
    clean = rel_path.strip().lstrip("./")
    if not clean:
        return None
    p_direct = Path(clean)
    if p_direct.is_file():
        return p_direct
    for root in candidate_roots:
        for base in (root, root.parent):
            cand = base / clean
            if cand.is_file():
                return cand
    return None


def _collect_source_snippets(model: dict[str, Any], candidate_roots: list[Path]) -> dict[str, dict[str, Any]]:
    """Read real line slices from local source files for every referenced file:Lstart-Lend chip."""
    requests: set[tuple[str, int, int]] = set()

    def add_ref(ref_str: str):
        for m in FILE_LINE_REF_RE.finditer(str(ref_str or "")):
            requests.add((m.group(1), int(m.group(2)), int(m.group(3))))

    for n in model.get("nodes") or []:
        sl = n.get("skill_logic") or {}
        add_ref(sl.get("entry_ref", ""))
        for r in sl.get("reference_refs") or []:
            add_ref(r)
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

    file_cache: dict[str, list[str] | None] = {}
    snippets: dict[str, dict[str, Any]] = {}
    MAX_SLICE_LINES = 240

    for rel_file, s_ln, e_ln in sorted(requests):
        if rel_file not in file_cache:
            resolved = _resolve_source_path(rel_file, candidate_roots)
            if resolved is not None:
                try:
                    file_cache[rel_file] = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
                except OSError:
                    file_cache[rel_file] = None
            else:
                file_cache[rel_file] = None

        lines = file_cache[rel_file]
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
        key = f"{rel_file}:L{s_ln}-L{e_ln}"
        snippets[key] = {
            "file": rel_file,
            "start": start,
            "end": end,
            "total_lines": total,
            "truncated": truncated,
            "lines": sliced,
        }

    return snippets


def build_html(
    model: dict[str, Any],
    inv: dict[str, Any] | None = None,
    source_root: Path | None = None,
) -> tuple[str, str]:
    _enrich_with_inventory(model, inv)
    canvas_w, canvas_h, lane_geoms, iso_geoms = _compute_layout(model)

    meta = model.get("meta") or {}
    title = meta.get("title") or "Agent Skill 交互式架构与逻辑画布"

    candidate_roots: list[Path] = []
    for cand in (source_root, inv.get("root") if inv else None, meta.get("target_root")):
        if cand:
            p = Path(cand).resolve()
            if p.exists() and p not in candidate_roots:
                candidate_roots.append(p)
    source_snippets = _collect_source_snippets(model, candidate_roots)
    ai_brief_md, ai_brief_mermaid = _build_ai_brief_markdown(model)

    nodes = model.get("nodes") or []
    edges = model.get("edges") or []
    scenarios = model.get("scenarios") or [{"id": "all", "label": "🗺️ 全景架构", "desc": "完整工作流与全部分支拓扑"}]
    if not any(s.get("id") == "all" for s in scenarios):
        scenarios.insert(0, {"id": "all", "label": "🗺️ 全景架构", "desc": "完整工作流与全部分支拓扑"})

    node_map = {n["id"]: n for n in nodes}
    node_scenarios: dict[str, set[str]] = {n["id"]: set(n.get("scenarios") or []) for n in nodes}
    for e in edges:
        es = set(e.get("scenarios") or [])
        if e.get("from") in node_scenarios:
            node_scenarios[e["from"]].update(es)
        if e.get("to") in node_scenarios:
            node_scenarios[e["to"]].update(es)

    # Render SVG layers: swimlanes -> isolation boxes -> edges -> nodes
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
        isos_svg.append(
            f'<g class="isolation-box">'
            f'<rect x="{ig["x"]}" y="{ig["y"]}" width="{ig["w"]}" height="{ig["h"]}" rx="16" '
            f'fill="#eef2ff" fill-opacity="0.34" stroke="#7c3aed" stroke-opacity="0.55" stroke-width="1.5" stroke-dasharray="7 5"/>'
            f'<text x="{ig["x"] + 12}" y="{ig["y"] + 16}" font-size="10.2" font-weight="700" fill="#6d28d9">🔒 {_esc(ig["title"])}</text>'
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
    for e in edges:
        src = node_map.get(e.get("from", ""))
        lane_key = src["lane"] if src else "default"
        p_svg, l_spec, arch_used = _render_edge_svg(
            e,
            node_map,
            nodes,
            top_arch_idx=top_arch_by_lane.get(lane_key, 0),
            bot_arch_idx=bot_arch_by_lane.get(lane_key, 0),
            out_deg=out_deg_map.get(e.get("from", ""), 1),
            in_deg=in_deg_map.get(e.get("to", ""), 1),
        )
        edges_svg.append(p_svg)
        if l_spec is not None:
            label_specs.append(l_spec)
        if arch_used == "top":
            top_arch_by_lane[lane_key] = top_arch_by_lane.get(lane_key, 0) + 1
        elif arch_used == "bottom":
            bot_arch_by_lane[lane_key] = bot_arch_by_lane.get(lane_key, 0) + 1

    edge_labels_svg = _resolve_and_render_edge_labels(label_specs, nodes)

    nodes_svg = [_render_node_svg(n, node_scenarios.get(n["id"], set())) for n in nodes]

    fields_cnt = len(model.get("fields") or [])
    repo_cnt = len(model.get("repo_files") or [])

    safe_json = json.dumps(model, ensure_ascii=False, indent=2).replace("</", "<\\/")
    safe_snippets_json = json.dumps(source_snippets, ensure_ascii=False).replace("</", "<\\/")
    safe_brief_json = json.dumps({"markdown": ai_brief_md, "mermaid": ai_brief_mermaid}, ensure_ascii=False).replace("</", "<\\/")

    html_str = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{_esc(title)}</title>
<style>
:root {{
  /* 画布与表面 */
  --canvas-bg: #f8fafc;
  --dot-color: #cbd5e1;
  --surface: #ffffff;
  --surface-glass: rgba(255, 255, 255, 0.88);
  --surface-2: #f1f5f9;
  --border: #e2e8f0;
  --border-strong: #cbd5e1;

  /* 文本层级 */
  --text: #0f172a;
  --text-2: #334155;
  --text-muted: #64748b;

  /* 七大语义角色色（主色 + 浅底色，严禁混用） */
  --prep: #0284c7;        --prep-soft: #e0f2fe;
  --ai: #4f46e5;          --ai-soft: #eef2ff;
  --branch: #7c3aed;      --branch-soft: #f5f3ff;
  --subagent: #0d9488;    --subagent-soft: #ccfbf1;
  --gate: #059669;        --gate-soft: #d1fae5;
  --cat: #d97706;         --cat-soft: #fef3c7;
  --danger: #e11d48;      --danger-soft: #ffe4e6;

  /* 字体栈（100% 本地系统字体，零外部字体请求） */
  --mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
  --sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Segoe UI", sans-serif;

  /* 阴影与层级 */
  --shadow-float: 0 10px 30px -8px rgba(15, 23, 42, 0.12), 0 2px 6px rgba(15, 23, 42, 0.05);
  --shadow-drawer: -12px 0 40px rgba(15, 23, 42, 0.14);
  --z-hud: 60;
  --z-backdrop: 80;
  --z-drawer: 90;

  /* 圆角阶梯 */
  --r-sm: 6px;
  --r-md: 10px;
  --r-lg: 14px;
  --r-xl: 18px;
  --r-pill: 999px;
}}

* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{
  font-family: var(--sans);
  color: var(--text);
  background-color: var(--canvas-bg);
  background-image: radial-gradient(var(--dot-color) 1.15px, transparent 1.15px);
  background-size: 22px 22px;
  min-height: 100vh;
  overflow-x: hidden;
}}

/* 顶部合一粘性控制栏（普通文档流自适应高度，零遮挡） */
.top-bar-wrap {{
  position: sticky;
  top: 10px;
  z-index: var(--z-hud);
  max-width: 1580px;
  margin: 0 auto;
  padding: 12px 20px 0;
}}
.top-bar {{
  background: var(--surface-glass);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border: 1px solid var(--border);
  border-radius: var(--r-lg);
  padding: 7px 12px;
  box-shadow: var(--shadow-float);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px 14px;
  flex-wrap: wrap;
}}
.top-bar-left {{
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  flex: 1 1 auto;
}}
.view-tabs {{
  display: inline-flex;
  gap: 4px;
  background: var(--surface-2);
  padding: 4px;
  border-radius: var(--r-pill);
  border: 1px solid var(--border);
}}
.view-tab {{
  border: none;
  background: transparent;
  padding: 5px 12px;
  border-radius: var(--r-pill);
  font-size: 12.2px;
  font-weight: 700;
  color: var(--text-2);
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.16s ease;
}}
.view-tab:hover {{ background: rgba(255, 255, 255, 0.7); }}
.view-tab.active {{ background: var(--text); color: #ffffff; box-shadow: 0 2px 6px rgba(15, 23, 42, 0.16); }}
.bar-divider {{
  width: 1px;
  height: 20px;
  background: var(--border-strong);
  flex-shrink: 0;
}}

/* 视图容器 */
.view-pane {{ display: none; }}
.view-pane.active {{ display: block; }}
.canvas-stage {{
  max-width: 1580px;
  margin: 0 auto;
  padding: 12px 20px 44px;
}}
.secondary-stage {{
  max-width: 1440px;
  margin: 0 auto;
  padding: 16px 24px 56px;
}}

/* 路径模拟按钮与缩放控件 */
.sim-group {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
.sim-label {{ font-size: 11.5px; font-weight: 800; color: var(--text-muted); margin-right: 2px; white-space: nowrap; }}
.sim-btn {{
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-2);
  padding: 5px 12px;
  border-radius: var(--r-pill);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.15s ease;
}}
.sim-btn:hover {{ border-color: var(--ai); color: var(--ai); }}
.sim-btn.active {{ background: var(--ai); color: #fff; border-color: var(--ai); box-shadow: 0 3px 10px rgba(79,70,229,0.28); }}
.zoom-controls {{ display: flex; align-items: center; gap: 5px; }}
.zoom-btn {{
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-2);
  padding: 4px 9px;
  border-radius: var(--r-sm);
  font-size: 11.5px;
  font-weight: 700;
  cursor: pointer;
}}
.zoom-btn:hover {{ background: var(--surface-2); }}
.scenario-banner {{
  max-width: 1540px;
  margin: 0 auto 12px;
  padding: 8px 14px;
  border-radius: var(--r-md);
  background: #eef2ff;
  border: 1px solid #c7d2fe;
  color: #3730a3;
  font-size: 12.5px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}}
.legend-strip {{ display: flex; align-items: center; gap: 11px; flex-wrap: wrap; font-size: 11.2px; color: var(--text-2); }}
.legend-dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; margin-right: 4px; }}

/* SVG 白板级自由缩放与拖拽画布 */
.svg-viewport {{
  max-width: 1540px;
  margin: 0 auto;
  height: calc(100vh - 134px);
  min-height: 520px;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-float);
  overflow: hidden;
  position: relative;
  cursor: grab;
  user-select: none;
  touch-action: none;
}}
.svg-viewport.dragging {{ cursor: grabbing; }}
#svg-pan-layer {{
  position: absolute;
  top: 0;
  left: 0;
  transform-origin: 0 0;
  will-change: transform;
}}
#flow-svg {{
  display: block;
}}
.pan-hint {{
  position: absolute;
  right: 14px;
  bottom: 12px;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  background: rgba(255, 255, 255, 0.86);
  border: 1px solid var(--border);
  border-radius: var(--r-pill);
  padding: 4px 10px;
  pointer-events: none;
}}
.flow-node {{ cursor: pointer; transition: opacity 0.2s ease; }}
.flow-node:hover .node-border, .flow-node:hover polygon {{ filter: brightness(0.97); stroke-width: 2.6px; }}
.flow-node.selected .node-border, .flow-node.selected polygon {{
  stroke-width: 3.2px !important;
  filter: drop-shadow(0 0 8px rgba(79, 70, 229, 0.35));
}}
.flow-edge {{ transition: opacity 0.2s ease, stroke-width 0.2s ease; }}
.edge-label {{ transition: opacity 0.2s ease; pointer-events: none; }}
.flow-edge.active-edge {{
  stroke-width: 2.9 !important;
  stroke-dasharray: 8 6 !important;
  animation: dashFlow 1.05s linear infinite;
}}
.dimmed-node {{ opacity: 0.22 !important; }}
.dimmed-edge {{ opacity: 0.14 !important; }}
.dimmed-label {{ opacity: 0.18 !important; }}
@keyframes dashFlow {{ to {{ stroke-dashoffset: -28; }} }}

/* 右侧滑出检查器抽屉 */
.drawer-backdrop {{
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.22);
  z-index: var(--z-backdrop);
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.22s ease;
}}
.drawer-backdrop.open {{ opacity: 1; pointer-events: auto; }}
.inspector-drawer {{
  position: fixed;
  top: 12px;
  right: 12px;
  bottom: 12px;
  width: min(760px, calc(100vw - 24px));
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--r-xl);
  box-shadow: var(--shadow-drawer);
  z-index: var(--z-drawer);
  display: flex;
  flex-direction: column;
  transform: translateX(calc(100% + 28px));
  transition: transform 0.26s cubic-bezier(0.16, 1, 0.3, 1);
}}
.inspector-drawer.open {{ transform: translateX(0); }}
.drawer-header {{
  padding: 16px 20px;
  border-bottom: 1px solid var(--border);
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  background: var(--surface-2);
  border-radius: var(--r-xl) var(--r-xl) 0 0;
}}
.drawer-title {{ font-size: 18px; font-weight: 800; color: var(--text); margin-top: 5px; }}
.drawer-nav {{ display: flex; align-items: center; gap: 6px; flex-shrink: 0; }}
.nav-btn {{
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text-2);
  padding: 5px 10px;
  border-radius: var(--r-sm);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}}
.nav-btn:hover {{ background: var(--ai-soft); border-color: var(--ai); color: var(--ai); }}
.drawer-body {{
  padding: 18px 20px 28px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 18px;
}}
.sec-block {{ display: flex; flex-direction: column; gap: 9px; }}
.sec-title {{
  font-size: 12px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--text-muted);
  display: flex;
  align-items: center;
  gap: 6px;
}}
.problem-box {{
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: var(--r-md);
  padding: 12px 14px;
  font-size: 13.2px;
  line-height: 1.65;
  color: var(--text);
}}
.exec-note {{
  margin-top: 8px;
  padding-top: 7px;
  border-top: 1px dashed #fcd34d;
  font-size: 11.8px;
  color: #92400e;
  line-height: 1.5;
}}
.io-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
.io-card {{
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  padding: 10px 12px;
  font-size: 12.5px;
  line-height: 1.55;
}}
.io-card strong {{ display: block; font-size: 11.2px; color: var(--text-muted); margin-bottom: 4px; }}
.io-delta {{
  margin-top: 6px;
  padding-top: 6px;
  border-top: 1px dashed var(--border-strong);
  font-size: 12px;
  color: #166534;
}}
.flow-links-box {{
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  padding: 10px 12px;
  font-size: 12.4px;
  line-height: 1.55;
  display: flex;
  flex-direction: column;
  gap: 8px;
}}
.branch-box {{
  background: #faf5ff;
  border: 1px solid #e9d5ff;
  border-radius: var(--r-md);
  padding: 11px 13px;
  font-size: 12.6px;
  line-height: 1.55;
  display: flex;
  flex-direction: column;
  gap: 8px;
}}
.clickable-ref {{
  cursor: pointer;
  transition: all 0.14s ease;
}}
.clickable-ref:hover {{
  border-color: var(--ai) !important;
  background: var(--ai-soft) !important;
  color: var(--ai) !important;
  transform: translateY(-1px);
}}
.clickable-ref.active-src {{
  background: var(--ai) !important;
  border-color: var(--ai) !important;
  color: #ffffff !important;
}}

/* 检查器左侧并排源码预览面板 */
.source-preview-pane {{
  position: fixed;
  top: 12px;
  bottom: 12px;
  right: calc(min(740px, calc(100vw - 24px)) + 22px);
  width: min(620px, calc(100vw - min(740px, calc(100vw - 24px)) - 34px));
  min-width: 340px;
  background: #0f172a;
  color: #e2e8f0;
  border: 1px solid #334155;
  border-radius: var(--r-xl);
  box-shadow: -10px 0 36px rgba(15, 23, 42, 0.28);
  z-index: 92;
  display: none;
  flex-direction: column;
  overflow: hidden;
}}
.source-preview-pane.open {{ display: flex; }}
.source-preview-pane.standalone {{
  right: 12px;
  width: min(720px, calc(100vw - 24px));
}}
@media (max-width: 1140px) {{
  .source-preview-pane {{
    right: 12px;
    width: min(720px, calc(100vw - 24px));
    z-index: 95;
  }}
}}
.src-header {{
  padding: 12px 16px;
  background: #1e293b;
  border-bottom: 1px solid #334155;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}}
.src-file {{ font-family: var(--mono); font-size: 12.2px; font-weight: 700; color: #f8fafc; word-break: break-all; }}
.src-span {{ font-family: var(--mono); font-size: 11px; color: #93c5fd; margin-left: 6px; }}
.src-actions {{ display: flex; gap: 6px; flex-shrink: 0; }}
.src-btn {{
  border: 1px solid #475569;
  background: #0f172a;
  color: #e2e8f0;
  padding: 4px 10px;
  border-radius: var(--r-sm);
  font-size: 11.5px;
  font-weight: 700;
  cursor: pointer;
}}
.src-btn:hover {{ background: #334155; }}
.src-body {{
  flex: 1;
  overflow: auto;
  padding: 12px 0;
  font-family: var(--mono);
  font-size: 12px;
  line-height: 1.6;
}}
.src-line {{ display: flex; padding: 0 14px; }}
.src-line:hover {{ background: rgba(148, 163, 184, 0.1); }}
.src-ln {{
  width: 48px;
  flex-shrink: 0;
  text-align: right;
  padding-right: 14px;
  color: #64748b;
  user-select: none;
}}
.src-code {{ white-space: pre; color: #e2e8f0; }}

/* AI 流程摘要复制弹窗 */
.brief-modal-backdrop {{
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.35);
  z-index: 98;
  display: none;
  align-items: center;
  justify-content: center;
  padding: 20px;
}}
.brief-modal-backdrop.open {{ display: flex; }}
.brief-modal {{
  width: min(860px, 100%);
  max-height: 86vh;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--r-xl);
  box-shadow: 0 20px 50px rgba(15, 23, 42, 0.25);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}}
.brief-header {{
  padding: 14px 18px;
  background: var(--surface-2);
  border-bottom: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}}
.brief-body {{
  padding: 14px 18px;
  overflow: auto;
  background: #0f172a;
}}
.brief-pre {{
  color: #e2e8f0;
  font-family: var(--mono);
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
}}
.jump-pills {{ display: flex; gap: 6px; flex-wrap: wrap; }}
.jump-pill {{
  border: 1px solid #cbd5e1;
  background: #fff;
  padding: 4px 9px;
  border-radius: var(--r-pill);
  font-size: 11.5px;
  font-weight: 700;
  color: var(--text-2);
  cursor: pointer;
}}
.jump-pill:hover {{ border-color: var(--ai); color: var(--ai); background: var(--ai-soft); }}

/* Skill 专属紫色面板 */
.skill-box {{
  background: var(--branch-soft);
  border: 1.5px solid #ddd6fe;
  border-radius: var(--r-lg);
  padding: 13px 15px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}}
.ref-chips {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.ref-chip {{
  font-family: var(--mono);
  font-size: 11.3px;
  font-weight: 700;
  padding: 3px 8px;
  border-radius: var(--r-sm);
  background: #ede9fe;
  color: #5b21b6;
  border: 1px solid #c4b5fd;
}}
.subagent-card {{
  background: #f0fdfa;
  border: 1.5px solid #99f6e4;
  border-radius: var(--r-md);
  padding: 10px 12px;
  font-size: 12.2px;
  color: #134e4a;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px 12px;
}}
.subagent-card .full-row {{ grid-column: 1 / -1; }}
.clause-list {{ padding-left: 18px; font-size: 12.8px; line-height: 1.6; color: var(--text-2); }}
.clause-list li {{ margin-bottom: 4px; }}
.prompt-pre {{
  background: #1e1b4b;
  color: #e0e7ff;
  font-family: var(--mono);
  font-size: 11.8px;
  line-height: 1.55;
  padding: 11px 13px;
  border-radius: var(--r-md);
  white-space: pre-wrap;
  word-break: break-word;
}}

/* 表格与标签 */
.data-table {{
  width: 100%;
  border-collapse: collapse;
  font-size: 12.4px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  overflow: hidden;
}}
.data-table th {{
  background: var(--surface-2);
  text-align: left;
  padding: 8px 10px;
  font-size: 11.4px;
  color: var(--text-muted);
  border-bottom: 1px solid var(--border);
}}
.data-table td {{
  padding: 8px 10px;
  border-bottom: 1px solid var(--border);
  vertical-align: top;
  line-height: 1.5;
}}
.code-card {{
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  padding: 11px 13px;
  background: var(--surface);
  display: flex;
  flex-direction: column;
  gap: 7px;
}}
.code-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }}
.repo-path {{ font-family: var(--mono); font-size: 12.2px; font-weight: 800; color: var(--text); }}
.repo-lines {{
  font-family: var(--mono);
  font-size: 11.2px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: var(--r-pill);
  background: var(--surface-2);
  color: var(--text-2);
}}
.tag-row {{ display: flex; flex-wrap: wrap; gap: 5px; }}
.tag {{
  font-family: var(--mono);
  font-size: 11px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: var(--r-sm);
  border: 1px solid transparent;
}}
.tag.ext  {{ background: #fef2f2; border-color: #fecaca; color: #991b1b; }}
.tag.std  {{ background: #f0f9ff; border-color: #bae6fd; color: #075985; }}
.tag.mod  {{ background: #eef2ff; border-color: #c7d2fe; color: #3730a3; }}
.tag.data {{ background: #ecfdf5; border-color: #a7f3d0; color: #065f46; }}
.tag.sym  {{ background: #f8fafc; border-color: #cbd5e1; color: #1e293b; }}
.writer-badge {{
  display: inline-block;
  font-size: 10.8px;
  font-weight: 800;
  padding: 2px 7px;
  border-radius: var(--r-pill);
}}
.writer-AI {{ background: #eef2ff; color: #4338ca; }}
.writer-脚本 {{ background: #e0f2fe; color: #0369a1; }}
.writer-派生 {{ background: #fef3c7; color: #b45309; }}
.redline-list {{ list-style: none; display: flex; flex-direction: column; gap: 6px; }}
.redline-list li {{
  background: #fff1f2;
  border: 1px solid #fecdd3;
  color: #9f1239;
  padding: 7px 11px;
  border-radius: var(--r-sm);
  font-size: 12.4px;
  font-weight: 600;
}}

/* 次级视图：筛选栏与代码库网格 */
.filter-bar {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--r-lg);
  padding: 12px 16px;
  margin-bottom: 16px;
  box-shadow: var(--shadow-float);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}}
.search-input {{
  border: 1px solid var(--border-strong);
  border-radius: var(--r-pill);
  padding: 7px 14px;
  font-size: 12.8px;
  min-width: 260px;
  outline: none;
}}
.search-input:focus {{ border-color: var(--ai); box-shadow: 0 0 0 3px rgba(79,70,229,0.12); }}
.repo-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(410px, 1fr));
  gap: 14px;
}}
.repo-card {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--r-lg);
  padding: 14px 16px;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
  display: flex;
  flex-direction: column;
  gap: 9px;
}}
.repo-card.grp-skills_md {{ border-top: 3.5px solid #7c3aed; }}
.repo-card.grp-subagents_md {{ border-top: 3.5px solid #0d9488; }}
.repo-card.grp-configs {{ border-top: 3.5px solid #059669; }}
.repo-card.grp-script {{ border-top: 3.5px solid #0284c7; }}
</style>
</head>
<body>

<!-- 顶部合一控制栏（无冗余标题横幅，文档流内粘性置顶零遮挡） -->
<header class="top-bar-wrap">
  <div class="top-bar">
    <div class="top-bar-left">
      <nav class="view-tabs" aria-label="视图切换">
        <button class="view-tab active" data-view="canvas">🗺️ 流程图画布</button>
        <button class="view-tab" data-view="fields">🧬 完整字段字典 ({fields_cnt})</button>
        <button class="view-tab" data-view="repo">⚡ 代码库与行号 ({repo_cnt})</button>
      </nav>
      <span class="bar-divider" id="canvas-divider"></span>
      <div class="sim-group" id="scenario-buttons"></div>
    </div>
    <div class="zoom-controls">
      <div class="zoom-controls" id="canvas-zoom-controls">
        <button class="zoom-btn" id="zoom-out" title="缩小">−</button>
        <button class="zoom-btn" id="zoom-pct" title="点击切换 100%" style="min-width:48px;">100%</button>
        <button class="zoom-btn" id="zoom-in" title="放大">+</button>
        <button class="zoom-btn" id="zoom-fit" title="缩放并居中显示整张图">适应整屏</button>
      </div>
      <button class="zoom-btn" id="btn-open-brief" style="background:var(--ai-soft);border-color:#c7d2fe;color:var(--ai);">📋 AI 流程摘要</button>
    </div>
  </div>
</header>

<!-- 视图 1：交互式 SVG 流程图画布 -->
<main id="view-canvas" class="view-pane active canvas-stage">
  <div class="scenario-banner" id="scenario-banner">
    <span id="scenario-desc">全景架构：按住空白处拖拽平移、滚轮缩放；点击任意节点查看详情与源码原文。</span>
    <div class="legend-strip">
      <span><i class="legend-dot" style="background:var(--prep)"></i>预处理</span>
      <span><i class="legend-dot" style="background:var(--ai)"></i>AI 推理</span>
      <span><i class="legend-dot" style="background:var(--branch)"></i>◆ 路由决策</span>
      <span><i class="legend-dot" style="background:var(--subagent)"></i>Subagent</span>
      <span><i class="legend-dot" style="background:var(--gate)"></i>硬门禁/修复</span>
      <span><i class="legend-dot" style="background:var(--danger)"></i>打回/异常回环</span>
    </div>
  </div>

  <div class="svg-viewport" id="svg-viewport">
    <div id="svg-pan-layer">
      <svg id="flow-svg" width="{canvas_w}" height="{canvas_h}" viewBox="0 0 {canvas_w} {canvas_h}" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <marker id="arr-gray"     viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#94a3b8"/></marker>
          <marker id="arr-prep"     viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#0284c7"/></marker>
          <marker id="arr-ai"       viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#4f46e5"/></marker>
          <marker id="arr-branch"   viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#7c3aed"/></marker>
          <marker id="arr-subagent" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#0d9488"/></marker>
          <marker id="arr-gate"     viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#059669"/></marker>
          <marker id="arr-cat"      viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#d97706"/></marker>
          <marker id="arr-danger"   viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#e11d48"/></marker>
          <filter id="cardShadow" x="-10%" y="-10%" width="120%" height="130%">
            <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#0f172a" flood-opacity="0.07"/>
          </filter>
        </defs>
        <g id="layer-swimlanes">{"".join(lanes_svg)}</g>
        <g id="layer-isolations">{"".join(isos_svg)}</g>
        <g id="layer-edges">{"".join(edges_svg)}</g>
        <g id="layer-nodes">{"".join(nodes_svg)}</g>
        <g id="layer-edge-labels">{"".join(edge_labels_svg)}</g>
      </svg>
    </div>
    <div class="pan-hint">滚轮缩放 · 拖拽平移 · 点击节点看详情</div>
  </div>
</main>

<!-- 视图 2：完整字段全息字典 -->
<section id="view-fields" class="view-pane secondary-stage">
  <div class="filter-bar">
    <div class="sim-group" id="field-step-filters"></div>
    <div class="sim-group">
      <select id="field-writer-filter" class="sim-btn" aria-label="按填写者筛选">
        <option value="all">全部填写者</option>
        <option value="AI">AI 推理填写</option>
        <option value="脚本">确定性脚本填写</option>
        <option value="派生">计算/聚合派生</option>
      </select>
      <input type="search" id="field-search" class="search-input" placeholder="搜索字段路径、枚举值或语义说明…">
    </div>
  </div>
  <table class="data-table">
    <thead>
      <tr>
        <th style="width:26%">字段路径 (Field Path)</th>
        <th style="width:16%">产生步骤</th>
        <th style="width:18%">类型 / 枚举约束</th>
        <th style="width:10%">填写者</th>
        <th>业务语义与防呆说明</th>
      </tr>
    </thead>
    <tbody id="fields-tbody"></tbody>
  </table>
</section>

<!-- 视图 3：代码库与实测行号矩阵 -->
<section id="view-repo" class="view-pane secondary-stage">
  <div class="filter-bar">
    <div class="sim-group" id="repo-group-filters"></div>
    <input type="search" id="repo-search" class="search-input" placeholder="搜索文件名、函数名、章节或依赖库…">
  </div>
  <div class="repo-grid" id="repo-grid"></div>
</section>

<!-- 检查器左侧并排源码/原文预览面板 -->
<aside class="source-preview-pane" id="source-preview-pane" aria-label="源码与原文行段预览">
  <div class="src-header">
    <div>
      <span class="src-file" id="src-file-title">源码预览</span>
      <span class="src-span" id="src-span-badge"></span>
    </div>
    <div class="src-actions">
      <button class="src-btn" id="btn-copy-src">复制原文</button>
      <button class="src-btn" id="btn-close-src">✕</button>
    </div>
  </div>
  <div class="src-body" id="src-code-body"></div>
</aside>

<!-- AI 极简流程摘要复制弹窗 -->
<div class="brief-modal-backdrop" id="brief-modal-backdrop">
  <div class="brief-modal" role="dialog" aria-label="AI 极简流程摘要">
    <div class="brief-header">
      <div>
        <strong style="font-size:14.5px;color:var(--text);">📋 极简 AI 流程摘要（Mermaid + 步骤表）</strong>
        <div style="font-size:11.5px;color:var(--text-muted);margin-top:2px;">专为喂给其他 AI 快速看懂全流程、分支与行号排障设计</div>
      </div>
      <div class="drawer-nav">
        <button class="nav-btn" id="btn-copy-md" style="background:var(--ai);color:#fff;border-color:var(--ai);">复制全部 MD</button>
        <button class="nav-btn" id="btn-copy-mermaid">仅复制 Mermaid</button>
        <button class="nav-btn" id="btn-close-brief">✕ Esc</button>
      </div>
    </div>
    <div class="brief-body">
      <pre class="brief-pre" id="brief-pre-content"></pre>
    </div>
  </div>
</div>

<!-- 右侧检查器抽屉 -->
<div class="drawer-backdrop" id="drawer-backdrop"></div>
<aside class="inspector-drawer" id="inspector-drawer" aria-label="节点详情检查器">
  <div class="drawer-header">
    <div>
      <div id="drawer-badges" class="tag-row"></div>
      <h2 class="drawer-title" id="drawer-title">节点详情</h2>
    </div>
    <div class="drawer-nav">
      <button class="nav-btn" id="btn-prev-node">← 上一步</button>
      <button class="nav-btn" id="btn-next-node">下一步 →</button>
      <button class="nav-btn" id="btn-close-drawer">✕ Esc</button>
    </div>
  </div>
  <div class="drawer-body" id="drawer-body"></div>
</aside>

<script type="application/json" id="skill-visual-model">{safe_json}</script>
<script type="application/json" id="skill-source-snippets">{safe_snippets_json}</script>
<script type="application/json" id="skill-ai-brief">{safe_brief_json}</script>
<script>
(function () {{
  const MODEL = JSON.parse(document.getElementById('skill-visual-model').textContent);
  const SOURCE_SNIPPETS = JSON.parse(document.getElementById('skill-source-snippets').textContent || '{{}}');
  const AI_BRIEF = JSON.parse(document.getElementById('skill-ai-brief').textContent || '{{}}');
  const CANVAS_W = {canvas_w};
  const CANVAS_H = {canvas_h};
  const NODES = MODEL.nodes || [];
  const EDGES = MODEL.edges || [];
  const FIELDS = MODEL.fields || [];
  const REPO = MODEL.repo_files || [];
  const SCENARIOS = MODEL.scenarios || [];
  const NODE_MAP = Object.fromEntries(NODES.map((n, idx) => [n.id, {{ ...n, _idx: idx }}]));
  const LANE_MAP = Object.fromEntries((MODEL.swimlanes || []).map(l => [l.id, l.title]));

  const ROLE_META = {{
    prep:     {{ label: '确定性预处理', color: '#0284c7', bg: '#e0f2fe' }},
    ai:       {{ label: 'AI 语义推理',   color: '#4f46e5', bg: '#eef2ff' }},
    branch:   {{ label: '条件路由决策', color: '#7c3aed', bg: '#f5f3ff' }},
    subagent: {{ label: 'Subagent 协作', color: '#0d9488', bg: '#ccfbf1' }},
    gate:     {{ label: '确定性门禁/修复', color: '#059669', bg: '#d1fae5' }},
    cat:      {{ label: '下游汇总/落库', color: '#d97706', bg: '#fef3c7' }},
    danger:   {{ label: '异常回退/拦截', color: '#e11d48', bg: '#ffe4e6' }}
  }};

  function escapeHtml(str) {{
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }}

  function copyText(text, btn, okLabel) {{
    const orig = btn.textContent;
    const done = () => {{
      btn.textContent = okLabel || '✅ 已复制';
      setTimeout(() => {{ btn.textContent = orig; }}, 1400);
    }};
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(text).then(done).catch(() => {{
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
        done();
      }});
    }} else {{
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      done();
    }}
  }}

  // 1. 顶部三视图切换
  function switchView(viewName) {{
    document.querySelectorAll('.view-tab').forEach(btn => {{
      btn.classList.toggle('active', btn.dataset.view === viewName);
    }});
    document.querySelectorAll('.view-pane').forEach(pane => {{
      pane.classList.toggle('active', pane.id === 'view-' + viewName);
    }});
    const isCanvas = viewName === 'canvas';
    document.getElementById('scenario-buttons').style.display = isCanvas ? 'flex' : 'none';
    document.getElementById('canvas-divider').style.display = isCanvas ? 'inline-block' : 'none';
    document.getElementById('canvas-zoom-controls').style.display = isCanvas ? 'flex' : 'none';
    closeSourcePreview();
  }}
  document.querySelectorAll('.view-tab').forEach(btn => {{
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  }});

  // 2. 白板级画布平移与缩放（鼠标拖拽 + 滚轮指针缩放 + 适应整屏）
  const viewportEl = document.getElementById('svg-viewport');
  const panLayer = document.getElementById('svg-pan-layer');
  const zoomPctBtn = document.getElementById('zoom-pct');
  let scale = 1;
  let tx = 0;
  let ty = 0;
  let isPointerDown = false;
  let hasDragged = false;
  let dragStartX = 0;
  let dragStartY = 0;
  let dragOrigTx = 0;
  let dragOrigTy = 0;

  function renderTransform() {{
    panLayer.style.transform = `translate(${{tx.toFixed(1)}}px, ${{ty.toFixed(1)}}px) scale(${{scale.toFixed(4)}})`;
    zoomPctBtn.textContent = Math.round(scale * 100) + '%';
  }}

  function fitToViewport() {{
    const rect = viewportEl.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const pad = 20;
    const sx = (rect.width - pad * 2) / CANVAS_W;
    const sy = (rect.height - pad * 2) / CANVAS_H;
    scale = Math.max(0.25, Math.min(1.15, Math.min(sx, sy)));
    tx = (rect.width - CANVAS_W * scale) / 2;
    ty = Math.max(12, (rect.height - CANVAS_H * scale) / 2);
    renderTransform();
  }}

  function zoomAtPoint(nextScale, mx, my) {{
    const clamped = Math.max(0.25, Math.min(2.5, nextScale));
    const ratio = clamped / scale;
    tx = mx - (mx - tx) * ratio;
    ty = my - (my - ty) * ratio;
    scale = clamped;
    renderTransform();
  }}

  viewportEl.addEventListener('wheel', e => {{
    e.preventDefault();
    const rect = viewportEl.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    zoomAtPoint(scale * factor, mx, my);
  }}, {{ passive: false }});

  viewportEl.addEventListener('pointerdown', e => {{
    if (e.button !== 0) return;
    isPointerDown = true;
    hasDragged = false;
    dragStartX = e.clientX;
    dragStartY = e.clientY;
    dragOrigTx = tx;
    dragOrigTy = ty;
    viewportEl.classList.add('dragging');
  }});
  window.addEventListener('pointermove', e => {{
    if (!isPointerDown) return;
    const dx = e.clientX - dragStartX;
    const dy = e.clientY - dragStartY;
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) hasDragged = true;
    if (hasDragged) {{
      tx = dragOrigTx + dx;
      ty = dragOrigTy + dy;
      renderTransform();
    }}
  }});
  window.addEventListener('pointerup', () => {{
    if (!isPointerDown) return;
    isPointerDown = false;
    viewportEl.classList.remove('dragging');
    setTimeout(() => {{ hasDragged = false; }}, 30);
  }});

  document.getElementById('zoom-in').addEventListener('click', () => {{
    const rect = viewportEl.getBoundingClientRect();
    zoomAtPoint(scale * 1.2, rect.width / 2, rect.height / 2);
  }});
  document.getElementById('zoom-out').addEventListener('click', () => {{
    const rect = viewportEl.getBoundingClientRect();
    zoomAtPoint(scale * 0.82, rect.width / 2, rect.height / 2);
  }});
  document.getElementById('zoom-pct').addEventListener('click', () => {{
    const rect = viewportEl.getBoundingClientRect();
    zoomAtPoint(1, rect.width / 2, rect.height / 2);
  }});
  document.getElementById('zoom-fit').addEventListener('click', fitToViewport);
  window.addEventListener('resize', () => {{
    if (document.getElementById('view-canvas').classList.contains('active')) fitToViewport();
  }});
  requestAnimationFrame(fitToViewport);

  // 2.5 AI 流程摘要弹窗
  const briefBackdrop = document.getElementById('brief-modal-backdrop');
  const briefPre = document.getElementById('brief-pre-content');
  briefPre.textContent = AI_BRIEF.markdown || '';
  document.getElementById('btn-open-brief').addEventListener('click', () => {{
    briefBackdrop.classList.add('open');
  }});
  document.getElementById('btn-close-brief').addEventListener('click', () => {{
    briefBackdrop.classList.remove('open');
  }});
  briefBackdrop.addEventListener('click', e => {{
    if (e.target === briefBackdrop) briefBackdrop.classList.remove('open');
  }});
  document.getElementById('btn-copy-md').addEventListener('click', e => {{
    copyText(AI_BRIEF.markdown || '', e.currentTarget, '✅ 已复制全部 MD');
  }});
  document.getElementById('btn-copy-mermaid').addEventListener('click', e => {{
    copyText(AI_BRIEF.mermaid || '', e.currentTarget, '✅ 已复制 Mermaid');
  }});

  // 2.6 左侧源码/原文行段预览面板
  const srcPane = document.getElementById('source-preview-pane');
  const srcFileTitle = document.getElementById('src-file-title');
  const srcSpanBadge = document.getElementById('src-span-badge');
  const srcCodeBody = document.getElementById('src-code-body');
  let activeSrcKey = null;
  let activeSrcRawText = '';

  function closeSourcePreview() {{
    srcPane.classList.remove('open', 'standalone');
    activeSrcKey = null;
    document.querySelectorAll('.clickable-ref.active-src').forEach(el => el.classList.remove('active-src'));
  }}

  function openSourcePreview(srcKey, standalone) {{
    const snip = SOURCE_SNIPPETS[srcKey];
    if (!snip) return;
    if (activeSrcKey === srcKey && srcPane.classList.contains('open')) {{
      closeSourcePreview();
      return;
    }}
    activeSrcKey = srcKey;
    activeSrcRawText = (snip.lines || []).join('\\n');
    srcFileTitle.textContent = snip.file;
    srcSpanBadge.textContent = `L${{snip.start}}-L${{snip.end}} / 共 ${{snip.total_lines}} 行${{snip.truncated ? ' (前 240 行)' : ''}}`;
    srcCodeBody.innerHTML = (snip.lines || []).map((line, i) =>
      `<div class="src-line"><span class="src-ln">${{snip.start + i}}</span><span class="src-code">${{escapeHtml(line)}}</span></div>`
    ).join('');
    srcPane.classList.toggle('standalone', Boolean(standalone));
    srcPane.classList.add('open');
    document.querySelectorAll('.clickable-ref').forEach(el => {{
      el.classList.toggle('active-src', el.dataset.srcKey === srcKey);
    }});
  }}
  document.getElementById('btn-close-src').addEventListener('click', closeSourcePreview);
  document.getElementById('btn-copy-src').addEventListener('click', e => {{
    copyText(activeSrcRawText, e.currentTarget, '✅ 已复制');
  }});

  function resolveSnippetKeyFromRef(refStr) {{
    const m = String(refStr || '').match(/([A-Za-z0-9_./\\-\\u4e00-\\u9fff]+\\.[A-Za-z0-9]+):L(\\d+)-L(\\d+)/);
    if (!m) return null;
    const key = `${{m[1]}}:L${{m[2]}}-L${{m[3]}}`;
    return SOURCE_SNIPPETS[key] ? key : null;
  }}

  function resolveSnippetKeyFromSymbol(filePath, symStr) {{
    const m = String(symStr || '').match(/\\[L(\\d+)-L(\\d+)\\]/);
    if (!m) return null;
    const key = `${{filePath}}:L${{m[1]}}-L${{m[2]}}`;
    return SOURCE_SNIPPETS[key] ? key : null;
  }}

  // 3. 路径模拟器
  const scenWrap = document.getElementById('scenario-buttons');
  const scenDesc = document.getElementById('scenario-desc');
  function activateScenario(scenId) {{
    scenWrap.querySelectorAll('.sim-btn').forEach(b => b.classList.toggle('active', b.dataset.scen === scenId));
    const found = SCENARIOS.find(s => s.id === scenId);
    if (found && found.desc) scenDesc.textContent = found.label + '：' + found.desc;

    const isAll = scenId === 'all';
    document.querySelectorAll('.flow-edge').forEach(edgeEl => {{
      const list = (edgeEl.dataset.scenarios || '').split(',').filter(Boolean);
      const hit = isAll || list.includes(scenId);
      edgeEl.classList.toggle('active-edge', !isAll && hit);
      edgeEl.classList.toggle('dimmed-edge', !isAll && !hit);
      if (!isAll && hit && edgeEl.dataset.activeStroke) {{
        edgeEl.setAttribute('stroke', edgeEl.dataset.activeStroke);
      }}
    }});
    document.querySelectorAll('.edge-label').forEach(lblEl => {{
      const list = (lblEl.dataset.scenarios || '').split(',').filter(Boolean);
      const hit = isAll || list.includes(scenId);
      lblEl.classList.toggle('dimmed-label', !isAll && !hit);
    }});
    document.querySelectorAll('.flow-node').forEach(nodeEl => {{
      const list = (nodeEl.dataset.scenarios || '').split(',').filter(Boolean);
      const hit = isAll || list.includes(scenId);
      nodeEl.classList.toggle('dimmed-node', !isAll && !hit);
    }});
  }}
  SCENARIOS.forEach(s => {{
    const btn = document.createElement('button');
    btn.className = 'sim-btn' + (s.id === 'all' ? ' active' : '');
    btn.dataset.scen = s.id;
    btn.textContent = s.label;
    btn.addEventListener('click', () => activateScenario(s.id));
    scenWrap.appendChild(btn);
  }});

  // 4. 右侧六段式「逻辑五问」检查器抽屉
  let currentNodeIdx = 0;
  const drawer = document.getElementById('inspector-drawer');
  const backdrop = document.getElementById('drawer-backdrop');
  const drawerBody = document.getElementById('drawer-body');
  const drawerTitle = document.getElementById('drawer-title');
  const drawerBadges = document.getElementById('drawer-badges');

  function openNodeDrawer(nodeId) {{
    const node = NODE_MAP[nodeId];
    if (!node) return;
    currentNodeIdx = node._idx;
    document.querySelectorAll('.flow-node').forEach(el => {{
      el.classList.toggle('selected', el.dataset.nodeId === nodeId);
    }});

    const rm = ROLE_META[node.role] || ROLE_META.ai;
    drawerBadges.innerHTML =
      `<span class="tag" style="background:${{rm.bg}};color:${{rm.color}};border-color:${{rm.color}}40">${{escapeHtml(rm.label)}}</span>` +
      `<span class="tag sym">${{escapeHtml(node.badge || node.id)}}</span>` +
      `<span class="tag mod">${{escapeHtml(LANE_MAP[node.lane] || node.lane)}}</span>`;
    drawerTitle.textContent = node.title || node.id;

    const io = node.io || {{}};
    const sl = node.skill_logic || {{}};
    const sc = sl.subagent_contract;
    const inEdges = EDGES.filter(e => e.to === node.id);
    const outEdges = EDGES.filter(e => e.from === node.id);

    // Section 1: 这一步想解决什么问题 + 清爽 INPUT / OUTPUT 双栏
    let htmlParts = [];
    const outputDeltaHtml = (io.data_delta && io.data_delta !== io.output)
      ? `<div class="io-delta">${{escapeHtml(io.data_delta)}}</div>`
      : '';
    htmlParts.push(`
      <section class="sec-block">
        <div class="sec-title">🎯 这一步想解决什么问题</div>
        <div class="problem-box">
          <div>${{escapeHtml(node.why_exists || '')}}</div>
          ${{node.executor_boundary ? `<div class="exec-note">⚡ 执行方式：${{escapeHtml(node.executor_boundary)}}</div>` : ''}}
        </div>
        <div class="io-grid">
          <div class="io-card"><strong>输入 (INPUT)</strong>${{escapeHtml(io.input || '')}}</div>
          <div class="io-card"><strong>输出 (OUTPUT)</strong>${{escapeHtml(io.output || '')}}${{outputDeltaHtml}}</div>
        </div>
      </section>
    `);

    // Section 2: 分支判据（菱形突出展示）或轻量上下游跳转与异常去向
    const inPills = inEdges.map(e => {{
      const fromTitle = (NODE_MAP[e.from] || {{}}).title || e.from;
      return `<button class="jump-pill" data-jump="${{escapeHtml(e.from)}}">← 自「${{escapeHtml(fromTitle)}}」${{e.label ? ' · ' + escapeHtml(e.label) : ''}}</button>`;
    }}).join('');
    const outPills = outEdges.map(e => {{
      const toTitle = (NODE_MAP[e.to] || {{}}).title || e.to;
      return `<button class="jump-pill" data-jump="${{escapeHtml(e.to)}}">→ 往「${{escapeHtml(toTitle)}}」${{e.label ? ' [' + escapeHtml(e.label) + ']' : ''}}</button>`;
    }}).join('');

    if (node.predicate) {{
      htmlParts.push(`
        <section class="sec-block">
          <div class="sec-title">🔀 分支判据与流向</div>
          <div class="branch-box">
            <div><strong>◆ 判定条件：</strong><code>${{escapeHtml(node.predicate)}}</code></div>
            ${{node.failure_handling ? `<div><strong>异常处理：</strong>${{escapeHtml(node.failure_handling)}}</div>` : ''}}
            ${{(inPills || outPills) ? `<div class="jump-pills">${{inPills}}${{outPills}}</div>` : ''}}
          </div>
        </section>
      `);
    }} else if (node.failure_handling || inPills || outPills) {{
      htmlParts.push(`
        <section class="sec-block">
          <div class="sec-title">🔗 上下游流向与异常处理</div>
          <div class="flow-links-box">
            ${{node.failure_handling ? `<div><strong>异常处理：</strong>${{escapeHtml(node.failure_handling)}}</div>` : ''}}
            ${{(inPills || outPills) ? `<div class="jump-pills">${{inPills}}${{outPills}}</div>` : ''}}
          </div>
        </section>
      `);
    }}

    // Section 3: Skill / Subagent 规范与真实 Prompt / CLI（行号胶囊可点击，在左侧展示原文）
    const refChips = [sl.entry_ref, ...(sl.reference_refs || [])].filter(Boolean).map(r => {{
      const skey = resolveSnippetKeyFromRef(r);
      if (skey) {{
        return `<button type="button" class="ref-chip clickable-ref" data-src-key="${{escapeHtml(skey)}}" title="点击在左侧查看该行段原文">📖 ${{escapeHtml(r)}}</button>`;
      }}
      return `<span class="ref-chip">📄 ${{escapeHtml(r)}}</span>`;
    }}).join('');
    const subDefKey = sc ? resolveSnippetKeyFromRef(sc.definition_ref) : null;
    const subDefHtml = sc
      ? (subDefKey
          ? `<button type="button" class="ref-chip clickable-ref" data-src-key="${{escapeHtml(subDefKey)}}" title="点击在左侧查看定义原文">📖 ${{escapeHtml(sc.definition_ref)}}</button>`
          : `<code>${{escapeHtml(sc.definition_ref || '')}}</code>`)
      : '';
    const subagentHtml = sc ? `
      <div class="subagent-card">
        <div><strong>🤖 子代理角色：</strong><code>${{escapeHtml(sc.agent_name || '')}}</code></div>
        <div><strong>📄 定义位置：</strong>${{subDefHtml}}</div>
        <div><strong>🚀 派发方式：</strong>${{escapeHtml(sc.dispatch_via || '')}}</div>
        <div><strong>🔒 权限与隔离：</strong><code>${{escapeHtml(sc.permissions || '')}} / ${{escapeHtml(sc.workspace_mode || '')}}</code></div>
        <div class="full-row"><strong>📦 传入上下文：</strong>${{escapeHtml(sc.context_passed || '')}}</div>
        <div class="full-row"><strong>↩️ 回传契约：</strong>${{escapeHtml(sc.return_contract || '')}}</div>
      </div>
    ` : '';
    const clausesHtml = (sl.clauses || []).map(c => `<li>${{escapeHtml(c)}}</li>`).join('');

    htmlParts.push(`
      <section class="sec-block">
        <div class="sec-title">📜 这一步的 Skill 内容（点击行号在左侧看原文）</div>
        <div class="skill-box">
          <div class="ref-chips">${{refChips}}</div>
          ${{subagentHtml}}
          ${{clausesHtml ? `<ul class="clause-list">${{clausesHtml}}</ul>` : ''}}
          ${{sl.prompt_or_cmd ? `<pre class="prompt-pre">${{escapeHtml(sl.prompt_or_cmd)}}</pre>` : ''}}
        </div>
      </section>
    `);

    // Section 4: 本步骤产出字段表
    const sFields = node.step_fields || [];
    if (sFields.length > 0) {{
      const rows = sFields.map(f => `
        <tr>
          <td><code>${{escapeHtml(f.path)}}</code></td>
          <td><code>${{escapeHtml(f.type || 'string')}}</code></td>
          <td><span class="writer-badge writer-${{escapeHtml(f.writer || 'AI')}}">${{escapeHtml(f.writer || 'AI')}}</span></td>
          <td>${{escapeHtml(f.desc || '')}}</td>
        </tr>
      `).join('');
      htmlParts.push(`
        <section class="sec-block">
          <div class="sec-title">📦 本步骤产出的字段 / 产物 (${{sFields.length}})</div>
          <table class="data-table">
            <thead><tr><th>字段路径</th><th>类型 / 枚举</th><th>填写者</th><th>语义说明</th></tr></thead>
            <tbody>${{rows}}</tbody>
          </table>
        </section>
      `);
    }}

    // Section 5: 使用的代码文件与实测函数行号（函数行号可点击在左侧看源码）
    const cRefs = node.code_refs || [];
    if (cRefs.length > 0) {{
      const cards = cRefs.map(c => {{
        const extTags = (c.third_party_libs || []).map(x => `<span class="tag ext">第三方: ${{escapeHtml(x)}}</span>`).join('');
        const stdTags = (c.std_libs || []).map(x => `<span class="tag std">标准库: ${{escapeHtml(x)}}</span>`).join('');
        const modTags = (c.internal_modules || []).map(x => `<span class="tag mod">内部: ${{escapeHtml(x)}}</span>`).join('');
        const symTags = (c.symbols || []).map(s => {{
          const skey = resolveSnippetKeyFromSymbol(c.file, s);
          if (skey) {{
            return `<button type="button" class="tag sym clickable-ref" data-src-key="${{escapeHtml(skey)}}" title="点击在左侧查看函数源码">📖 ${{escapeHtml(s)}}</button>`;
          }}
          return `<span class="tag sym">${{escapeHtml(s)}}</span>`;
        }}).join('');
        return `
          <div class="code-card">
            <div class="code-head">
              <span class="repo-path">${{escapeHtml(c.file)}}</span>
              <span class="repo-lines">${{escapeHtml(c.span || '')}}${{c.lines ? ' (' + c.lines + ' 行)' : ''}}</span>
            </div>
            <div style="font-size:12.5px;color:var(--text-2)">${{escapeHtml(c.purpose || '')}}</div>
            ${{(extTags || stdTags || modTags) ? `<div class="tag-row">${{extTags}}${{stdTags}}${{modTags}}</div>` : ''}}
            ${{symTags ? `<div class="tag-row">${{symTags}}</div>` : ''}}
          </div>
        `;
      }}).join('');
      htmlParts.push(`
        <section class="sec-block">
          <div class="sec-title">💻 使用的代码文件与函数行号</div>
          ${{cards}}
        </section>
      `);
    }}

    // Section 6: 红线约束
    const redlines = node.redlines || [];
    if (redlines.length > 0) {{
      htmlParts.push(`
        <section class="sec-block">
          <div class="sec-title">🛡️ 关键红线与防呆约束</div>
          <ul class="redline-list">${{redlines.map(r => `<li>🚫 ${{escapeHtml(r)}}</li>`).join('')}}</ul>
        </section>
      `);
    }}

    drawerBody.innerHTML = htmlParts.join('');
    drawerBody.querySelectorAll('[data-jump]').forEach(btn => {{
      btn.addEventListener('click', () => openNodeDrawer(btn.dataset.jump));
    }});
    drawerBody.querySelectorAll('[data-src-key]').forEach(btn => {{
      btn.addEventListener('click', () => openSourcePreview(btn.dataset.srcKey, false));
    }});
    closeSourcePreview();
    drawer.classList.add('open');
    backdrop.classList.add('open');
  }}

  function closeDrawer() {{
    closeSourcePreview();
    drawer.classList.remove('open');
    backdrop.classList.remove('open');
    document.querySelectorAll('.flow-node.selected').forEach(el => el.classList.remove('selected'));
  }}

  document.querySelectorAll('.flow-node').forEach(el => {{
    el.addEventListener('click', () => {{
      if (hasDragged) return;
      openNodeDrawer(el.dataset.nodeId);
    }});
  }});
  document.getElementById('btn-close-drawer').addEventListener('click', closeDrawer);
  backdrop.addEventListener('click', closeDrawer);
  document.getElementById('btn-prev-node').addEventListener('click', () => {{
    if (!NODES.length) return;
    const prev = (currentNodeIdx - 1 + NODES.length) % NODES.length;
    openNodeDrawer(NODES[prev].id);
  }});
  document.getElementById('btn-next-node').addEventListener('click', () => {{
    if (!NODES.length) return;
    const next = (currentNodeIdx + 1) % NODES.length;
    openNodeDrawer(NODES[next].id);
  }});
  document.addEventListener('keydown', e => {{
    if (e.key !== 'Escape') return;
    if (briefBackdrop.classList.contains('open')) {{
      briefBackdrop.classList.remove('open');
    }} else if (srcPane.classList.contains('open')) {{
      closeSourcePreview();
    }} else {{
      closeDrawer();
    }}
  }});

  // 5. 视图 2：完整字段全息字典渲染与筛选
  let activeFieldStep = 'all';
  const fieldStepWrap = document.getElementById('field-step-filters');
  const fieldWriterSel = document.getElementById('field-writer-filter');
  const fieldSearch = document.getElementById('field-search');
  const fieldsTbody = document.getElementById('fields-tbody');

  const stepIdsWithFields = Array.from(new Set(FIELDS.map(f => f.step_id).filter(Boolean)));
  [{{ id: 'all', label: '全部步骤 (' + FIELDS.length + ')' }}, ...stepIdsWithFields.map(sid => ({{
    id: sid,
    label: (NODE_MAP[sid] ? NODE_MAP[sid].title : sid)
  }}))].forEach(item => {{
    const btn = document.createElement('button');
    btn.className = 'sim-btn' + (item.id === 'all' ? ' active' : '');
    btn.textContent = item.label;
    btn.addEventListener('click', () => {{
      activeFieldStep = item.id;
      fieldStepWrap.querySelectorAll('.sim-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      renderFields();
    }});
    fieldStepWrap.appendChild(btn);
  }});

  function renderFields() {{
    const writer = fieldWriterSel.value;
    const q = fieldSearch.value.trim().toLowerCase();
    const filtered = FIELDS.filter(f => {{
      if (activeFieldStep !== 'all' && f.step_id !== activeFieldStep) return false;
      if (writer !== 'all' && (f.writer || 'AI') !== writer) return false;
      if (q && !(String(f.path).toLowerCase().includes(q) || String(f.desc).toLowerCase().includes(q) || String(f.type).toLowerCase().includes(q))) return false;
      return true;
    }});
    fieldsTbody.innerHTML = filtered.map(f => `
      <tr>
        <td><code>${{escapeHtml(f.path)}}</code></td>
        <td>${{f.step_id && NODE_MAP[f.step_id]
          ? `<button class="jump-pill" data-goto-node="${{escapeHtml(f.step_id)}}">${{escapeHtml(f.step_title || NODE_MAP[f.step_id].title)}}</button>`
          : escapeHtml(f.step_title || f.step_id || '-')}}</td>
        <td><code>${{escapeHtml(f.type || 'string')}}</code></td>
        <td><span class="writer-badge writer-${{escapeHtml(f.writer || 'AI')}}">${{escapeHtml(f.writer || 'AI')}}</span></td>
        <td>${{escapeHtml(f.desc || '')}}</td>
      </tr>
    `).join('');
    fieldsTbody.querySelectorAll('[data-goto-node]').forEach(btn => {{
      btn.addEventListener('click', () => {{
        switchView('canvas');
        openNodeDrawer(btn.dataset.gotoNode);
      }});
    }});
  }}
  fieldWriterSel.addEventListener('change', renderFields);
  fieldSearch.addEventListener('input', renderFields);
  renderFields();

  // 6. 视图 3：代码库与实测行号矩阵
  let activeRepoGroup = 'all';
  const repoGroupWrap = document.getElementById('repo-group-filters');
  const repoSearch = document.getElementById('repo-search');
  const repoGrid = document.getElementById('repo-grid');

  const GROUP_LABELS = {{
    skills_md: '📜 Skills & 规范 MD',
    subagents_md: '🤖 Subagents 定义',
    configs: '📊 共享词表与配置'
  }};
  const groups = Array.from(new Set(REPO.map(r => r.group || 'scripts')));
  [{{ id: 'all', label: '全部文件 (' + REPO.length + ')' }}, ...groups.map(g => ({{
    id: g,
    label: GROUP_LABELS[g] || ('💻 ' + g)
  }}))].forEach(item => {{
    const btn = document.createElement('button');
    btn.className = 'sim-btn' + (item.id === 'all' ? ' active' : '');
    btn.textContent = item.label;
    btn.addEventListener('click', () => {{
      activeRepoGroup = item.id;
      repoGroupWrap.querySelectorAll('.sim-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      renderRepo();
    }});
    repoGroupWrap.appendChild(btn);
  }});

  function renderRepo() {{
    const q = repoSearch.value.trim().toLowerCase();
    const filtered = REPO.filter(r => {{
      const g = r.group || 'scripts';
      if (activeRepoGroup !== 'all' && g !== activeRepoGroup) return false;
      if (!q) return true;
      const hay = [r.file, r.purpose, ...(r.highlights || []), ...(r.third_party_libs || []), ...(r.std_libs || []), ...(r.internal_modules || [])].join(' ').toLowerCase();
      return hay.includes(q);
    }});

    repoGrid.innerHTML = filtered.map(r => {{
      const g = r.group || 'scripts';
      const cls = ['skills_md', 'subagents_md', 'configs'].includes(g) ? ('grp-' + g) : 'grp-script';
      const extTags = (r.third_party_libs || []).map(x => `<span class="tag ext">第三方: ${{escapeHtml(x)}}</span>`).join('');
      const stdTags = (r.std_libs || []).map(x => `<span class="tag std">标准库: ${{escapeHtml(x)}}</span>`).join('');
      const modTags = (r.internal_modules || []).map(x => `<span class="tag mod">内部: ${{escapeHtml(x)}}</span>`).join('');
      const dataTags = (r.data_assets || []).map(x => `<span class="tag data">数据: ${{escapeHtml(x)}}</span>`).join('');
      const hlTags = (r.highlights || []).map(h => {{
        const skey = resolveSnippetKeyFromSymbol(r.file, h);
        if (skey) {{
          return `<button type="button" class="tag sym clickable-ref" data-src-key="${{escapeHtml(skey)}}" title="点击预览源码行段">📖 ${{escapeHtml(h)}}</button>`;
        }}
        return `<span class="tag sym">${{escapeHtml(h)}}</span>`;
      }}).join('');
      const stepBtns = (r.used_by_steps || []).map(s =>
        `<button class="jump-pill" data-goto-node="${{escapeHtml(s.id)}}">📍 ${{escapeHtml(s.title)}}</button>`
      ).join('');

      return `
        <article class="repo-card ${{cls}}">
          <div class="code-head">
            <span class="repo-path">${{escapeHtml(r.file)}}</span>
            <span class="repo-lines">${{escapeHtml(r.span || '')}}${{r.lines ? ' · ' + r.lines + ' 行' : ''}}</span>
          </div>
          <div style="font-size:12.6px;color:var(--text-2);line-height:1.55">${{escapeHtml(r.purpose || '')}}</div>
          ${{(extTags || stdTags || modTags || dataTags) ? `<div class="tag-row">${{extTags}}${{stdTags}}${{modTags}}${{dataTags}}</div>` : ''}}
          ${{hlTags ? `<div class="tag-row">${{hlTags}}</div>` : ''}}
          ${{stepBtns ? `<div class="jump-pills">${{stepBtns}}</div>` : ''}}
        </article>
      `;
    }}).join('');

    repoGrid.querySelectorAll('[data-goto-node]').forEach(btn => {{
      btn.addEventListener('click', () => {{
        switchView('canvas');
        openNodeDrawer(btn.dataset.gotoNode);
      }});
    }});
    repoGrid.querySelectorAll('[data-src-key]').forEach(btn => {{
      btn.addEventListener('click', () => openSourcePreview(btn.dataset.srcKey, true));
    }});
  }}
  repoSearch.addEventListener('input', renderRepo);
  renderRepo();
}})();
</script>
</body>
</html>
"""
    return html_str, ai_brief_md


def main() -> int:
    ap = argparse.ArgumentParser(description="Compile skill_model.json into an interactive offline HTML visualization canvas.")
    ap.add_argument("model_json", type=Path, help="Path to skill_model.json or an existing compiled visual HTML")
    ap.add_argument("--out", type=Path, required=True, help="Output HTML file path")
    ap.add_argument("--out-md", type=Path, default=None, help="Optional output path for the ultra-compact Mermaid + Markdown AI brief")
    ap.add_argument("--inventory", type=Path, default=None, help="Optional skill_inventory.json for automatic metadata enrichment")
    ap.add_argument("--source-root", type=Path, default=None, help="Optional source root directory for embedding clickable line-range source snippets")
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

    print(
        json.dumps(
            {
                "written": str(args.out),
                "written_md": md_written,
                "bytes": len(html_out.encode("utf-8")),
                "nodes": len(model.get("nodes") or []),
                "edges": len(model.get("edges") or []),
                "fields": len(model.get("fields") or []),
                "repo_files": len(model.get("repo_files") or []),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
