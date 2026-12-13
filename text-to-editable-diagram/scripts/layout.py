#!/usr/bin/env python3
"""自动排版引擎：将无坐标的逻辑结构 plan.json 转换为带精确坐标的 spec.json。

用法:
  python layout.py plan.json --out spec.json --theme clean-light

支持版式 (pattern):
  - flow       : 流程/流水线（支持 TB 纵向 / LR 横向，支持并行分支阶段）
  - layered    : 分层架构（多个 group 容器按 TB 上下或 LR 左右排列，支持组内多行/多列）
  - comparison : 多栏对比（2~4 个并排 group 列等宽等高对齐，可选底部总结卡片）
  - hub        : 中心辐射 / 网格总览（中心节点 + 左右翼，或自动多列网格）
"""
import argparse
import json
import os
import sys
from collections import defaultdict, deque

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEMES_DIR = os.path.join(BASE_DIR, "themes")
ICONS_DIR = os.path.join(BASE_DIR, "icons")

DENSITY = {"compact": 0.9, "standard": 1.0, "loose": 1.1}
ROLES = (
    "container", "group", "card", "input", "default",
    "accent", "process", "check", "output", "human", "plain", "solid",
)
TONES = ("neutral", "blue", "green", "purple", "orange", "red")


def load_theme(name):
    path = name if name.endswith(".json") else os.path.join(THEMES_DIR, f"{name}.json")
    if not os.path.exists(path):
        sys.exit(f"[错误] 找不到主题 {name!r} ({path})")
    return json.load(open(path, encoding="utf-8"))


def load_catalog():
    f = os.path.join(ICONS_DIR, "catalog.json")
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}


def text_w(text, size):
    return sum(size * (1.02 if ord(c) >= 0x2E80 else 0.58) for c in text)


def measure_box(node, theme, sc):
    """根据主题字号、图标与文案行数计算方框的最小合理尺寸 (w, h)。"""
    role = node.get("role", "card")
    if role not in ROLES or role == "container":
        role = "card"
    R = theme["roles"][role]
    lines = [str(x) for x in (node.get("lines") or [])]
    if not lines and node.get("title"):
        lines = [str(node["title"])]
    if not lines:
        lines = [node.get("id", "节点")]

    l1 = R.get("line1", theme["text"]["body"])
    l2 = R.get("line2", l1)
    s1 = max(10, round(l1["size"] * sc))
    s2 = max(10, round(l2["size"] * sc))
    line_gap = R.get("line_gap", 10) * sc

    has_icon = bool(node.get("icon"))
    icon_size = R.get("icon_size", 28) * sc if has_icon else 0
    icon_gap = (R.get("icon_gap", 22) * sc if (has_icon and lines) else 0)

    line_widths = [text_w(ln, s1 if i == 0 else s2) for i, ln in enumerate(lines)]
    line_heights = [(s1 if i == 0 else s2) * 1.32 for i in range(len(lines))]

    pad_x = 26 * sc
    pad_y = 20 * sc
    content_w = max(line_widths) if line_widths else 120
    content_h = icon_size + icon_gap + sum(line_heights) + line_gap * max(len(lines) - 1, 0)

    min_w = 186 * sc
    min_h = (132 if has_icon else 82) * sc

    w = max(min_w, content_w + pad_x * 2)
    h = max(min_h, content_h + pad_y * 2)

    if node.get("shape") == "diamond":
        w *= 1.42
        h *= 1.42

    return round(w), round(h)


def measure_group_header(grp, theme, sc):
    """计算 group 标题栏所需的最小宽度与标题栏高度。"""
    R = theme["roles"]["group"]
    hd = R.get("header", {"pad_x": 16, "pad_y": 14, "icon_gap": 12})
    s1 = max(12, round(R["line1"]["size"] * sc))
    title = (grp.get("lines") or [grp.get("title") or grp.get("id", "分组")])[0]
    icon_w = (R.get("icon_size", 22) * sc + hd.get("icon_gap", 12) * sc) if grp.get("icon") else 0
    min_w = hd.get("pad_x", 16) * sc * 2 + icon_w + text_w(title, s1) + 20 * sc
    header_h = hd.get("pad_y", 14) * sc * 2 + s1 * 1.3 + 8 * sc
    return round(min_w), round(max(56 * sc, header_h))


def normalize_plan(plan):
    """标准化输入节点、分组与连线，兼容多种简洁写法。"""
    nodes_map = {}
    node_order = []

    def reg_node(n):
        nid = n["id"]
        if nid not in nodes_map:
            node_order.append(nid)
        item = dict(n)
        if "lines" not in item or not item["lines"]:
            title = item.pop("title", nid)
            sub = item.pop("subtitle", None)
            item["lines"] = [title] + ([sub] if sub else [])
        nodes_map[nid] = item
        return nid

    for n in plan.get("nodes", []):
        reg_node(n)

    groups = []
    for g in plan.get("groups", []):
        gg = dict(g)
        if "lines" not in gg or not gg["lines"]:
            gg["lines"] = [gg.get("title") or gg["id"]]
        # 支持在 group 内直接内联节点对象，或只写 node id
        resolved_rows = []
        if gg.get("rows"):
            for r in gg["rows"]:
                row_ids = []
                for item in r:
                    row_ids.append(reg_node(item) if isinstance(item, dict) else item)
                resolved_rows.append(row_ids)
        elif gg.get("nodes"):
            raw = [reg_node(item) if isinstance(item, dict) else item for item in gg["nodes"]]
            gg["_flat_nodes"] = raw
        gg["rows"] = resolved_rows
        groups.append(gg)

    edges = []
    for idx, e in enumerate(plan.get("edges", [])):
        ee = dict(e)
        ee.setdefault("id", f"edge_{idx + 1}")
        edges.append(ee)

    return nodes_map, node_order, groups, edges


def topo_stages(node_ids, edges):
    """按依赖边进行拓扑分层，用于 flow 模式自动排阶段。"""
    id_set = set(node_ids)
    indeg = {nid: 0 for nid in node_ids}
    adj = defaultdict(list)
    for e in edges:
        u, v = e.get("from"), e.get("to")
        if u in id_set and v in id_set and u != v:
            adj[u].append(v)
            indeg[v] += 1

    q = deque([nid for nid in node_ids if indeg[nid] == 0])
    level = {nid: 0 for nid in q}
    visited = set()

    while q:
        u = q.popleft()
        visited.add(u)
        for v in adj[u]:
            level[v] = max(level.get(v, 0), level[u] + 1)
            indeg[v] -= 1
            if indeg[v] <= 0 and v not in visited:
                q.append(v)

    # 若存在环，把未访问节点按原顺序附到末尾层
    max_lvl = max(level.values(), default=-1)
    for nid in node_ids:
        if nid not in level:
            max_lvl += 1
            level[nid] = max_lvl

    by_lvl = defaultdict(list)
    for nid in node_ids:
        by_lvl[level[nid]].append(nid)
    return [by_lvl[k] for k in sorted(by_lvl)]


def max_edge_label_w(edges, from_set, to_set, theme, sc):
    cap_size = theme["text"]["caption"]["size"] * sc
    ws = [
        text_w(e["label"], cap_size)
        for e in edges
        if e.get("label") and (
            (e.get("from") in from_set and e.get("to") in to_set)
            or (e.get("from") in to_set and e.get("to") in from_set)
        )
    ]
    return max(ws, default=0)


def layout_group_box(grp, nodes_map, node_sizes, edges, theme, sc, default_dir):
    """计算单个 group 的内部相对坐标与总尺寸 (gw, gh, rel_positions)。"""
    hdr_min_w, hdr_h = measure_group_header(grp, theme, sc)
    pad_x = round(22 * sc)
    pad_top = hdr_h + round(14 * sc)
    pad_bot = round(22 * sc)

    # 决定组内行列二维结构 rows: list[list[str]]
    if grp.get("rows"):
        rows = grp["rows"]
    else:
        flat = grp.get("_flat_nodes", [])
        glay = grp.get("layout", "auto")
        if glay == "row":
            rows = [flat] if flat else []
        elif glay == "col":
            rows = [[nid] for nid in flat]
        elif glay == "grid" and len(flat) > 2:
            cols = 2 if len(flat) <= 4 else 3
            rows = [flat[i:i + cols] for i in range(0, len(flat), cols)]
        else:
            # auto: LR 架构下，<=2 个节点默认横排或竖排？若组内有直接连线则按方向排；无连线则竖排堆栈
            has_internal_edge = any(
                e.get("from") in flat and e.get("to") in flat for e in edges
            )
            if has_internal_edge and default_dir == "LR" and len(flat) <= 3:
                rows = [flat]
            elif default_dir == "TB" and len(flat) >= 2 and not has_internal_edge and len(flat) <= 3:
                rows = [flat]
            else:
                rows = [[nid] for nid in flat]

    if not rows:
        return max(hdr_min_w, round(240 * sc)), pad_top + pad_bot, {}

    # 每行计算行内水平间距（若同排节点间有带字连线则加宽间隙）
    row_widths = []
    row_heights = []
    row_item_sizes = []

    for r in rows:
        rh = max(node_sizes[nid][1] for nid in r)
        row_heights.append(rh)
        gaps = []
        for i in range(len(r) - 1):
            lw = max_edge_label_w(edges, {r[i]}, {r[i + 1]}, theme, sc)
            gaps.append(max(round(24 * sc), round(lw + 34 * sc) if lw else round(24 * sc)))
        # 同一排节点取统一宽度（若同属一排显得更齐整，除非长度差距极大）
        w_list = [node_sizes[nid][0] for nid in r]
        if len(r) > 1 and max(w_list) / max(min(w_list), 1) < 1.55:
            eq_w = max(w_list)
            w_list = [eq_w] * len(r)
        row_item_sizes.append((w_list, gaps))
        row_widths.append(sum(w_list) + sum(gaps))

    # 行间垂直间距（若上下行存在带字连线则留足文字高度）
    v_gaps = []
    for i in range(len(rows) - 1):
        s_a, s_b = set(rows[i]), set(rows[i + 1])
        has_e = any(
            (e.get("from") in s_a and e.get("to") in s_b)
            or (e.get("from") in s_b and e.get("to") in s_a)
            for e in edges
        )
        lw = max_edge_label_w(edges, s_a, s_b, theme, sc)
        if lw:
            v_gaps.append(round(62 * sc))
        elif has_e:
            v_gaps.append(round(52 * sc))
        else:
            v_gaps.append(round(22 * sc))

    body_w = max(max(row_widths), hdr_min_w - pad_x * 2)
    # 如果只有 1 列多行，把单行卡片统一拉齐到 body_w 显得非常整洁
    for idx, r in enumerate(rows):
        if len(r) == 1:
            row_item_sizes[idx] = ([body_w], [])
            row_widths[idx] = body_w

    body_h = sum(row_heights) + sum(v_gaps)
    gw = round(body_w + pad_x * 2)
    gh = round(pad_top + body_h + pad_bot)

    rel = {}
    cy = pad_top
    for r_idx, r in enumerate(rows):
        w_list, gaps = row_item_sizes[r_idx]
        rw = sum(w_list) + sum(gaps)
        cx = pad_x + (body_w - rw) / 2
        rh = row_heights[r_idx]
        for c_idx, nid in enumerate(r):
            nw = w_list[c_idx]
            rel[nid] = (round(cx), round(cy), round(nw), round(rh))
            cx += nw + (gaps[c_idx] if c_idx < len(gaps) else 0)
        cy += rh + (v_gaps[r_idx] if r_idx < len(v_gaps) else 0)

    return gw, gh, rel


def boxes_intersect(a, b, margin=6):
    return not (
        a["x"] + a["w"] - margin <= b["x"]
        or b["x"] + b["w"] - margin <= a["x"]
        or a["y"] + a["h"] - margin <= b["y"]
        or b["y"] + b["h"] - margin <= a["y"]
    )


def segment_intersects_box(p1, p2, box, pad=4):
    """检查线段 p1->p2 是否穿过矩形 box 内部。"""
    x0, y0, x1, y1 = box["x"] - pad, box["y"] - pad, box["x"] + box["w"] + pad, box["y"] + box["h"] + pad
    # 快速包围盒排除
    if max(p1[0], p2[0]) <= x0 or min(p1[0], p2[0]) >= x1:
        return False
    if max(p1[1], p2[1]) <= y0 or min(p1[1], p2[1]) >= y1:
        return False
    # 采样检测中点及四分位点是否落入 box
    for t in (0.15, 0.3, 0.5, 0.7, 0.85):
        px = p1[0] + (p2[0] - p1[0]) * t
        py = p1[1] + (p2[1] - p1[1]) * t
        if x0 < px < x1 and y0 < py < y1:
            return True
    return False


def choose_sides_and_routing(src, dst, all_boxes, parent_ids, requested_routing="auto"):
    sx, sy = src["x"] + src["w"] / 2, src["y"] + src["h"] / 2
    dx, dy = dst["x"] + dst["w"] / 2, dst["y"] + dst["h"] / 2
    vx, vy = dx - sx, dy - sy

    # 基于盒边界间隙优先判断主方向
    horiz_gap = max(dst["x"] - (src["x"] + src["w"]), src["x"] - (dst["x"] + dst["w"]))
    vert_gap = max(dst["y"] - (src["y"] + src["h"]), src["y"] - (dst["y"] + dst["h"]))

    if horiz_gap >= vert_gap and horiz_gap > -10:
        from_side = "right" if vx >= 0 else "left"
        to_side = "left" if vx >= 0 else "right"
    elif vert_gap > -10:
        from_side = "bottom" if vy >= 0 else "top"
        to_side = "top" if vy >= 0 else "bottom"
    elif abs(vx) >= abs(vy):
        from_side = "right" if vx >= 0 else "left"
        to_side = "left" if vx >= 0 else "right"
    else:
        from_side = "bottom" if vy >= 0 else "top"
        to_side = "top" if vy >= 0 else "bottom"

    if requested_routing in ("straight", "elbow"):
        return from_side, to_side, requested_routing

    # 计算直线端点并检查是否穿过第三方卡片
    def anchor(b, side):
        if side == "top":
            return (b["x"] + b["w"] / 2, b["y"])
        if side == "bottom":
            return (b["x"] + b["w"] / 2, b["y"] + b["h"])
        if side == "left":
            return (b["x"], b["y"] + b["h"] / 2)
        return (b["x"] + b["w"], b["y"] + b["h"] / 2)

    p1, p2 = anchor(src, from_side), anchor(dst, to_side)
    blocked = False
    for b in all_boxes:
        if b["id"] in (src["id"], dst["id"]) or b["id"] in parent_ids or b.get("role") in ("container", "group"):
            continue
        if segment_intersects_box(p1, p2, b):
            blocked = True
            break

    # 跨层扇出（如 1 对 2）在水平方向上微斜直线很好看；当直线被中间节点遮挡时，改从上下侧绕行做 L 型正交折线
    if blocked:
        if from_side in ("left", "right"):
            from_side = "bottom" if vy >= 0 else "top"
        else:
            from_side = "right" if vx >= 0 else "left"
        return from_side, to_side, "elbow"
    return from_side, to_side, "straight"


def build_spec(plan, theme):
    density = plan.get("density", "standard")
    if density not in DENSITY:
        density = "standard"
    sc = DENSITY[density]
    pattern = plan.get("pattern", "flow")
    direction = plan.get("direction", "TB" if pattern == "flow" else "LR")

    nodes_map, node_order, groups, edges = normalize_plan(plan)
    catalog = load_catalog()

    # 清理不存在的图标名（避免硬崩溃，并在 meta 里提示）
    warnings = []
    for nid, n in nodes_map.items():
        if n.get("icon") and n["icon"] not in catalog:
            warnings.append(f"节点 [{nid}] 的图标 {n['icon']!r} 不在图标库中，已自动省略")
            n["icon"] = None
    for g in groups:
        if g.get("icon") and g["icon"] not in catalog:
            warnings.append(f"分组 [{g['id']}] 的图标 {g['icon']!r} 不在图标库中，已自动省略")
            g["icon"] = None

    node_sizes = {nid: measure_box(n, theme, sc) for nid, n in nodes_map.items()}

    # 规划顶部标题区高度
    has_title = bool(plan.get("title"))
    has_sub = bool(plan.get("subtitle"))
    outer_pad = round(26 * sc)
    top_y = round(28 * sc)
    title_h = round(54 * sc) if has_title else 0
    sub_h = round(28 * sc) if has_sub else 0
    header_total = (title_h + (round(6 * sc) if has_sub else 0) + sub_h + round(22 * sc)) if has_title else round(12 * sc)
    content_y0 = top_y + outer_pad + header_total

    placed_boxes = []  # (id, x, y, w, h, node_dict, role_override)
    group_membership = {}  # node_id -> set of group_ids

    grouped_ids = set()
    for g in groups:
        for r in g.get("rows", []):
            for nid in r:
                grouped_ids.add(nid)
                group_membership.setdefault(nid, set()).add(g["id"])
        for nid in g.get("_flat_nodes", []):
            grouped_ids.add(nid)
            group_membership.setdefault(nid, set()).add(g["id"])

    ungrouped_ids = [nid for nid in node_order if nid not in grouped_ids]

    # ------------------------------------------------------------ 按版式计算坐标
    if pattern == "comparison" and groups:
        col_layouts = [layout_group_box(g, nodes_map, node_sizes, edges, theme, sc, "TB") for g in groups]
        col_w = max(w for w, _, _ in col_layouts)
        col_h = max(h for _, h, _ in col_layouts)
        col_gap = round(28 * sc)
        cx = outer_pad * 2
        for g, (gw, gh, rel) in zip(groups, col_layouts):
            placed_boxes.append(("box", g["id"], cx, content_y0, col_w, col_h, {
                "role": "group",
                "tone": g.get("tone", "neutral"),
                "icon": g.get("icon"),
                "lines": g["lines"],
                "detail": g.get("detail"),
            }))
            # 居中适配到等宽 col_w
            dx_off = (col_w - gw) / 2
            for nid, (rx, ry, nw, rh) in rel.items():
                n = nodes_map[nid]
                # 卡片左右同比例拉伸贴合等宽列
                scale_w = (col_w - round(44 * sc)) if len(rel) > 0 and gw == nw + round(44 * sc) else nw
                placed_boxes.append(("box", nid, round(cx + rx + dx_off) if scale_w == nw else round(cx + 22 * sc),
                                     round(content_y0 + ry), round(scale_w), rh, n))
            cx += col_w + col_gap

        content_w = len(groups) * col_w + max(0, len(groups) - 1) * col_gap
        bottom_y = content_y0 + col_h

        # 未分组节点或 summary 节点放在底部通栏
        summary_nodes = list(ungrouped_ids)
        if plan.get("summary"):
            s = dict(plan["summary"])
            s.setdefault("id", "summary_box")
            s.setdefault("role", "accent")
            if "lines" not in s or not s["lines"]:
                s["lines"] = [s.get("title", "核心结论")] + ([s["subtitle"]] if s.get("subtitle") else [])
            nodes_map[s["id"]] = s
            node_sizes[s["id"]] = measure_box(s, theme, sc)
            summary_nodes.append(s["id"])

        for snid in summary_nodes:
            bottom_y += round(28 * sc)
            _, sh = node_sizes[snid]
            placed_boxes.append(("box", snid, outer_pad * 2, bottom_y, content_w, sh, nodes_map[snid]))
            bottom_y += sh

        content_right = outer_pad * 2 + content_w
        content_bottom = bottom_y

    elif pattern == "layered" and groups:
        dir_eff = direction if direction in ("LR", "TB") else "LR"
        grp_layouts = [layout_group_box(g, nodes_map, node_sizes, edges, theme, sc, dir_eff) for g in groups]

        if dir_eff == "LR":
            max_gh = max(h for _, h, _ in grp_layouts)
            cx = outer_pad * 2
            for idx, (g, (gw, gh, rel)) in enumerate(zip(groups, grp_layouts)):
                placed_boxes.append(("box", g["id"], cx, content_y0, gw, max_gh, {
                    "role": "group",
                    "tone": g.get("tone", "neutral"),
                    "icon": g.get("icon"),
                    "lines": g["lines"],
                    "detail": g.get("detail"),
                }))
                # 组内元素在垂直方向保持居中对齐（保留标题栏）
                _, hdr_h = measure_group_header(g, theme, sc)
                extra_y = max(0, (max_gh - gh) / 2)
                for nid, (rx, ry, nw, rh) in rel.items():
                    placed_boxes.append(("box", nid, round(cx + rx), round(content_y0 + ry + extra_y), nw, rh, nodes_map[nid]))

                if idx < len(groups) - 1:
                    s_cur = set(rel.keys())
                    s_nxt = set(grp_layouts[idx + 1][2].keys())
                    lw = max_edge_label_w(edges, s_cur, s_nxt, theme, sc)
                    gap = max(round(56 * sc), round(lw + 36 * sc) if lw else round(56 * sc))
                    cx += gw + gap
                else:
                    cx += gw

            # 处理额外的独立节点（放最右侧列）
            if ungrouped_ids:
                gap = round(64 * sc)
                cx += gap
                uw = max(node_sizes[nid][0] for nid in ungrouped_ids)
                uh_list = [node_sizes[nid][1] for nid in ungrouped_ids]
                total_uh = sum(uh_list) + round(24 * sc) * (len(ungrouped_ids) - 1)
                uy = content_y0 + max(0, (max_gh - total_uh) / 2)
                for nid in ungrouped_ids:
                    _, nh = node_sizes[nid]
                    placed_boxes.append(("box", nid, round(cx), round(uy), uw, nh, nodes_map[nid]))
                    uy += nh + round(24 * sc)
                cx += uw

            content_right = cx
            content_bottom = content_y0 + max_gh

        else:  # TB 纵向分层
            max_gw = max(w for w, _, _ in grp_layouts)
            cy = content_y0
            for idx, (g, (gw, gh, rel)) in enumerate(zip(groups, grp_layouts)):
                placed_boxes.append(("box", g["id"], outer_pad * 2, cy, max_gw, gh, {
                    "role": "group",
                    "tone": g.get("tone", "neutral"),
                    "icon": g.get("icon"),
                    "lines": g["lines"],
                    "detail": g.get("detail"),
                }))
                dx_off = (max_gw - gw) / 2
                for nid, (rx, ry, nw, rh) in rel.items():
                    # 若原本是单列满宽，跟随外层拉齐
                    placed_boxes.append(("box", nid, round(outer_pad * 2 + rx + dx_off), round(cy + ry), nw, rh, nodes_map[nid]))

                if idx < len(groups) - 1:
                    s_cur = set(rel.keys())
                    s_nxt = set(grp_layouts[idx + 1][2].keys())
                    lw = max_edge_label_w(edges, s_cur, s_nxt, theme, sc)
                    gap = round(64 * sc) if lw else round(46 * sc)
                    cy += gh + gap
                else:
                    cy += gh

            if ungrouped_ids:
                cy += round(48 * sc)
                gap_x = round(24 * sc)
                uw_sum = sum(node_sizes[nid][0] for nid in ungrouped_ids) + gap_x * (len(ungrouped_ids) - 1)
                uh = max(node_sizes[nid][1] for nid in ungrouped_ids)
                ux = outer_pad * 2 + max(0, (max_gw - uw_sum) / 2)
                for nid in ungrouped_ids:
                    nw, _ = node_sizes[nid]
                    placed_boxes.append(("box", nid, round(ux), round(cy), nw, uh, nodes_map[nid]))
                    ux += nw + gap_x
                cy += uh

            content_right = outer_pad * 2 + max_gw
            content_bottom = cy

    elif pattern == "hub":
        # 中心节点 + 左右翼，或网格总览
        center_id = plan.get("center")
        if not center_id:
            for nid in node_order:
                if nodes_map[nid].get("role") in ("process", "solid", "accent"):
                    center_id = nid
                    break
        if center_id and center_id in nodes_map and len(node_order) >= 3:
            others = [nid for nid in node_order if nid != center_id]
            in_set = {e["from"] for e in edges if e.get("to") == center_id}
            out_set = {e["to"] for e in edges if e.get("from") == center_id}
            left_ids = [nid for nid in others if nid in in_set and nid not in out_set]
            right_ids = [nid for nid in others if nid in out_set and nid not in in_set]
            rem = [nid for nid in others if nid not in left_ids and nid not in right_ids]
            for i, nid in enumerate(rem):
                (left_ids if i % 2 == 0 else right_ids).append(nid)

            lw_max = max((node_sizes[nid][0] for nid in left_ids), default=0)
            rw_max = max((node_sizes[nid][0] for nid in right_ids), default=0)
            cw, ch = node_sizes[center_id]

            vgap = round(22 * sc)
            lh_total = sum(node_sizes[nid][1] for nid in left_ids) + vgap * max(len(left_ids) - 1, 0)
            rh_total = sum(node_sizes[nid][1] for nid in right_ids) + vgap * max(len(right_ids) - 1, 0)
            total_h = max(ch, lh_total, rh_total)

            lw_l = max_edge_label_w(edges, set(left_ids), {center_id}, theme, sc) if left_ids else 0
            lw_r = max_edge_label_w(edges, {center_id}, set(right_ids), theme, sc) if right_ids else 0
            gap_l = max(round(78 * sc), round(lw_l + 44 * sc)) if left_ids else 0
            gap_r = max(round(78 * sc), round(lw_r + 44 * sc)) if right_ids else 0
            x_left = outer_pad * 2
            x_center = x_left + lw_max + gap_l
            x_right = x_center + cw + gap_r

            y_l = content_y0 + (total_h - lh_total) / 2
            for nid in left_ids:
                _, nh = node_sizes[nid]
                placed_boxes.append(("box", nid, round(x_left), round(y_l), lw_max, nh, nodes_map[nid]))
                y_l += nh + vgap

            placed_boxes.append(("box", center_id, round(x_center), round(content_y0 + (total_h - ch) / 2), cw, ch, nodes_map[center_id]))

            y_r = content_y0 + (total_h - rh_total) / 2
            for nid in right_ids:
                _, nh = node_sizes[nid]
                placed_boxes.append(("box", nid, round(x_right), round(y_r), rw_max, nh, nodes_map[nid]))
                y_r += nh + vgap

            content_right = x_right + rw_max
            content_bottom = content_y0 + total_h
        else:
            # 网格总览
            cols = int(plan.get("columns", 3 if len(node_order) >= 5 else 2))
            cols = max(1, min(cols, len(node_order) or 1))
            cw = max(node_sizes[nid][0] for nid in node_order)
            ch = max(node_sizes[nid][1] for nid in node_order)
            gap_x, gap_y = round(26 * sc), round(24 * sc)
            for idx, nid in enumerate(node_order):
                r, c = divmod(idx, cols)
                placed_boxes.append(("box", nid, outer_pad * 2 + c * (cw + gap_x), content_y0 + r * (ch + gap_y), cw, ch, nodes_map[nid]))
            rows_cnt = (len(node_order) + cols - 1) // cols
            content_right = outer_pad * 2 + cols * cw + (cols - 1) * gap_x
            content_bottom = content_y0 + rows_cnt * ch + max(0, rows_cnt - 1) * gap_y

    else:  # flow 模式（支持 TB / LR 与 stages 并行分支）
        if plan.get("stages"):
            stages = []
            for st in plan["stages"]:
                if isinstance(st, list):
                    stages.append([x["id"] if isinstance(x, dict) else x for x in st])
                else:
                    stages.append([st["id"] if isinstance(st, dict) else st])
        else:
            stages = topo_stages(node_order, edges)

        dir_eff = direction if direction in ("TB", "LR") else "TB"
        if dir_eff == "TB":
            stage_dims = []
            for st in stages:
                h = max(node_sizes[nid][1] for nid in st)
                ws = [node_sizes[nid][0] for nid in st]
                if len(st) > 1 and max(ws) / max(min(ws), 1) < 1.55:
                    ws = [max(ws)] * len(st)
                gap_x = round(24 * sc)
                total_w = sum(ws) + gap_x * max(len(st) - 1, 0)
                stage_dims.append((ws, h, gap_x, total_w))

            max_stage_w = max((d[3] for d in stage_dims), default=round(300 * sc))
            # 单节点阶段如果宽度略窄，可适度居中；若全图本身单列，则统一等宽更整齐
            single_col = all(len(st) == 1 for st in stages)
            if single_col and len(stages) > 1:
                eq_w = max(d[3] for d in stage_dims)
                stage_dims = [([eq_w], h, 0, eq_w) for (_, h, _, _) in stage_dims]
                max_stage_w = eq_w

            cy = content_y0
            for idx, (st, (ws, sh, gap_x, total_w)) in enumerate(zip(stages, stage_dims)):
                cx = outer_pad * 2 + (max_stage_w - total_w) / 2
                for nid, nw in zip(st, ws):
                    placed_boxes.append(("box", nid, round(cx), round(cy), round(nw), round(sh), nodes_map[nid]))
                    cx += nw + gap_x
                if idx < len(stages) - 1:
                    lw = max_edge_label_w(edges, set(st), set(stages[idx + 1]), theme, sc)
                    v_gap = round(68 * sc) if lw else round(54 * sc)
                    cy += sh + v_gap
                else:
                    cy += sh

            content_right = outer_pad * 2 + max_stage_w
            content_bottom = cy

        else:  # LR 横向流程
            stage_dims = []
            for st in stages:
                w = max(node_sizes[nid][0] for nid in st)
                hs = [node_sizes[nid][1] for nid in st]
                gap_y = round(22 * sc)
                total_h = sum(hs) + gap_y * max(len(st) - 1, 0)
                stage_dims.append((w, hs, gap_y, total_h))

            max_stage_h = max((d[3] for d in stage_dims), default=round(180 * sc))
            cx = outer_pad * 2
            for idx, (st, (sw, hs, gap_y, total_h)) in enumerate(zip(stages, stage_dims)):
                cy = content_y0 + (max_stage_h - total_h) / 2
                for nid, nh in zip(st, hs):
                    placed_boxes.append(("box", nid, round(cx), round(cy), round(sw), round(nh), nodes_map[nid]))
                    cy += nh + gap_y
                if idx < len(stages) - 1:
                    lw = max_edge_label_w(edges, set(st), set(stages[idx + 1]), theme, sc)
                    h_gap = max(round(68 * sc), round(lw + 36 * sc) if lw else round(68 * sc))
                    cx += sw + h_gap
                else:
                    cx += sw

            content_right = cx
            content_bottom = content_y0 + max_stage_h

    # 确保画布宽度不小于标题宽度
    title_min_w = 0
    if has_title:
        title_min_w = max(title_min_w, text_w(plan["title"], theme["text"]["title"]["size"] * sc) + outer_pad * 2)
    if has_sub:
        title_min_w = max(title_min_w, text_w(plan["subtitle"], theme["text"]["caption"]["size"] * sc) + outer_pad * 2)

    raw_content_w = content_right - outer_pad * 2
    shift_x = 0
    if title_min_w > raw_content_w:
        shift_x = round((title_min_w - raw_content_w) / 2)
        content_right = outer_pad * 2 + title_min_w

    canvas_w = round(content_right + outer_pad * 2)
    canvas_h = round(content_bottom + outer_pad * 2)

    # 组装标准 spec.json elements（先外框 -> 标题 -> 盒子 -> 箭头）
    elements = []
    elements.append({
        "type": "box",
        "id": "frame",
        "role": "container",
        "x": round(16 * sc),
        "y": round(14 * sc),
        "w": canvas_w - round(32 * sc),
        "h": canvas_h - round(28 * sc),
        "lines": [],
    })

    if has_title:
        elements.append({
            "type": "text",
            "id": "page_title",
            "style": "title",
            "x": outer_pad * 2,
            "y": top_y + round(10 * sc),
            "w": canvas_w - outer_pad * 4,
            "h": title_h,
            "lines": [plan["title"]],
        })
    if has_sub:
        elements.append({
            "type": "text",
            "id": "page_subtitle",
            "style": "caption",
            "x": outer_pad * 2,
            "y": top_y + round(10 * sc) + title_h + round(4 * sc),
            "w": canvas_w - outer_pad * 4,
            "h": sub_h,
            "lines": [plan["subtitle"]],
        })

    # 先放 group，再放普通卡片，保持叠放顺序正确
    group_els = []
    card_els = []
    box_lookup = {}
    for _, bid, bx, by, bw, bh, data in placed_boxes:
        el = {
            "type": "box",
            "id": bid,
            "role": data.get("role", "card"),
            "x": bx + shift_x,
            "y": by,
            "w": bw,
            "h": bh,
            "lines": data.get("lines", []),
        }
        if data.get("tone"):
            el["tone"] = data["tone"]
        if data.get("icon"):
            el["icon"] = data["icon"]
        if data.get("shape") and data["shape"] != "round":
            el["shape"] = data["shape"]
        if data.get("align") and data["align"] != "center":
            el["align"] = data["align"]
        if data.get("detail"):
            el["detail"] = data["detail"]

        box_lookup[bid] = el
        if el["role"] == "group":
            group_els.append(el)
        else:
            card_els.append(el)

    elements.extend(group_els)
    elements.extend(card_els)

    all_placed_boxes = group_els + card_els
    for e in edges:
        frm, to = e.get("from"), e.get("to")
        if frm not in box_lookup or to not in box_lookup:
            warnings.append(f"连线 [{e.get('id')}] 引用了不存在的节点 ({frm} -> {to})，已跳过")
            continue
        p_ids = group_membership.get(frm, set()) | group_membership.get(to, set())
        fs, ts, routing = choose_sides_and_routing(
            box_lookup[frm], box_lookup[to], all_placed_boxes, p_ids, e.get("routing", "auto")
        )
        arrow_el = {
            "type": "arrow",
            "id": e["id"],
            "from": frm,
            "to": to,
            "from_side": e.get("from_side", fs),
            "to_side": e.get("to_side", ts),
            "routing": routing,
        }
        if e.get("both"):
            arrow_el["both"] = True
        if e.get("dashed"):
            arrow_el["dashed"] = True
        if e.get("label"):
            arrow_el["label"] = e["label"]
        if e.get("tone"):
            arrow_el["tone"] = e["tone"]
        if e.get("detail"):
            arrow_el["detail"] = e["detail"]
        elements.append(arrow_el)

    spec = {
        "_meta": {
            "generator": "text-to-editable-diagram/layout.py",
            "pattern": pattern,
            "direction": direction,
            "title": plan.get("title", ""),
            "subtitle": plan.get("subtitle", ""),
            "warnings": warnings,
        },
        "canvas": {
            "width": canvas_w,
            "height": canvas_h,
            "density": density,
        },
        "elements": elements,
    }
    return spec, warnings


def main():
    ap = argparse.ArgumentParser(description="无坐标逻辑结构 plan.json -> 自动排版 spec.json")
    ap.add_argument("plan", help="输入的逻辑结构 plan.json")
    ap.add_argument("--out", required=True, help="输出的 spec.json 路径")
    ap.add_argument("--theme", default="clean-light", help="参考主题（决定字号和测量尺寸）")
    a = ap.parse_args()

    theme = load_theme(a.theme)
    plan = json.load(open(a.plan, encoding="utf-8"))
    spec, warns = build_spec(plan, theme)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)

    for w in warns:
        print("[警告]", w)
    nb = sum(1 for e in spec["elements"] if e["type"] == "box" and e.get("role") != "container")
    na = sum(1 for e in spec["elements"] if e["type"] == "arrow")
    print(f"[OK] 已生成自动排版 {a.out} ({spec['canvas']['width']}x{spec['canvas']['height']}px, {nb} 个框, {na} 条连线)")


if __name__ == "__main__":
    main()
