#!/usr/bin/env python3
"""统一多格式渲染器：将 spec.json（或直接传入 --plan plan.json）输出为：
  - diagram.html   （交互式阅读讲解 + 浏览器轻量白板编辑器，支持拖拽/改字/换主题/导入恢复）
  - diagram.svg    （高清矢量图，内嵌可恢复状态 metadata，可再导入 HTML 二次编辑）
  - diagram.drawio （Draw.io 原生 XML，离线内嵌 MDI 图标与统一主题样式）
  - diagram.pptx   （PowerPoint 原生形状，若未安装 python-pptx 则自动跳过并提示，不中断其他格式输出）

用法:
  python render.py spec.json --out out/ --theme clean-light
  python render.py --plan plan.json --out out/ --theme all
"""
import argparse
import difflib
import json
import math
import os
import re
import sys
import urllib.parse
from xml.sax.saxutils import escape

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPT_DIR)

import layout as layout_mod
import svgpath

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
PX = 9525  # 1 px = 9525 EMU (96 dpi)
KINDS = ("rect", "round", "ellipse", "diamond")
OPP = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}

ROLES = (
    "container", "group", "card", "input", "default",
    "accent", "process", "check", "output", "human", "plain", "solid",
)
TONES = ("neutral", "blue", "green", "purple", "orange", "red")
TONE_FIELDS = ("tint", "stroke", "ink", "solid", "on_solid", "on_solid_sub")
TEXT_STYLES = ("title", "heading", "label", "body", "caption")
WEIGHTS = ("thin", "normal", "thick")
DENSITY = {"compact": 0.9, "standard": 1.0, "loose": 1.1}
RAW = (
    "fill", "stroke", "stroke_width", "radius", "icon_color",
    "color", "size", "bold", "icon_size", "icon_gap", "line_gap", "font",
)

ICON_DIR = os.path.join(BASE_DIR, "icons")
THEME_DIR = os.path.join(BASE_DIR, "themes")
_CAT, _GEOM = None, {}


def icon_catalog():
    global _CAT
    if _CAT is None:
        f = os.path.join(ICON_DIR, "catalog.json")
        _CAT = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
    return _CAT


def icon_geom(name):
    if name not in _GEOM:
        svg_file = os.path.join(ICON_DIR, "svg", icon_catalog()[name]["mdi"] + ".svg")
        txt = open(svg_file, encoding="utf-8").read()
        d = " ".join(re.findall(r'\sd="([^"]+)"', txt))
        segs = svgpath.parse_path(d)
        _GEOM[name] = dict(d=d, segs=segs, bbox=svgpath.bbox(segs))
    return _GEOM[name]


def icon_xf(kind, cx, top, s):
    x0, y0, x1, y1 = icon_geom(kind)["bbox"]
    k = s / max(x1 - x0, y1 - y0)
    return k, cx - (x0 + x1) / 2 * k, top + s / 2 - (y0 + y1) / 2 * k


def suggest_icons(q, n=6):
    cat, q = icon_catalog(), q.lower().strip()
    scored = []
    for name, v in cat.items():
        hay = (name + " " + v["zh"] + " " + v["tags"]).lower()
        sc = (3 if q == name else 0) + (2 if q and q in name else 0) + sum(1 for t in q.split() if t in hay)
        if sc:
            scored.append((-sc, name))
    near = difflib.get_close_matches(q, list(cat), n=n, cutoff=0.5)
    out = [nm for _, nm in sorted(scored)][:n]
    return out + [x for x in near if x not in out][: max(0, n - len(out))]


def all_themes():
    out = {}
    if os.path.isdir(THEME_DIR):
        for f in sorted(os.listdir(THEME_DIR)):
            if f.endswith(".json"):
                out[f[:-5]] = json.load(open(os.path.join(THEME_DIR, f), encoding="utf-8"))
    return out


def load_theme(name):
    path = name if name.endswith(".json") else os.path.join(THEME_DIR, name + ".json")
    if not os.path.exists(path):
        sys.exit(f"[错误] 找不到主题 {name!r}。可用主题: {', '.join(all_themes()) or '(themes/ 为空)'}")
    return json.load(open(path, encoding="utf-8"))


def text_w(ln):
    return sum(ln["size"] * (1.0 if ord(c) >= 0x2E80 else 0.56) for c in ln["text"])


def load_spec(spec_obj, T):
    errs, warns = [], []
    cv = spec_obj.get("canvas") or {}
    W, H = cv.get("width"), cv.get("height")
    if not all(isinstance(v, (int, float)) and v > 0 for v in (W, H)):
        errs.append("canvas.width / canvas.height 必须是正数")
        W = H = 1000
    dens = cv.get("density", "standard")
    if dens not in DENSITY:
        errs.append(f"canvas.density 只能是 {tuple(DENSITY)}，当前 {dens!r}")
        dens = "standard"
    sc = DENSITY[dens]
    S = dict(W=W, H=H, bg=T["canvas_bg"], font=T["font"], els=[], rows={}, theme=T, raw=spec_obj)
    seen = set()

    def need_id(el, idx):
        i = el.get("id")
        if not i or not isinstance(i, str):
            errs.append(f"elements[{idx}] 缺少字符串类型的 id")
            return f"_bad{idx}"
        if i in seen:
            errs.append(f"id 重复: {i}")
        seen.add(i)
        return i

    def forbid(el, keys=RAW):
        bad = [k for k in keys if k in el]
        if bad:
            errs.append(f"[{el.get('id')}] 不能直接写 {', '.join(bad)}，请改用 role / tone")

    def pick_tone(el, default):
        tn = el.get("tone", default)
        if tn not in TONES:
            errs.append(f"[{el.get('id')}] tone 只能是 {TONES}，当前 {tn!r}")
            tn = default
        return T["tones"][tn]

    def lines(el, style_of):
        out = []
        for i, ln in enumerate(el.get("lines", [])):
            if isinstance(ln, str):
                ln = {"text": ln}
            if not isinstance(ln, dict) or not isinstance(ln.get("text"), str):
                errs.append(f"[{el.get('id')}] lines 每一项必须是字符串")
                continue
            st = style_of(i)
            out.append(dict(text=ln["text"], size=max(8, round(st["size"] * sc)), bold=bool(st.get("bold", False)), color=st["color"]))
        return out

    def geom(el):
        for k in ("x", "y", "w", "h"):
            if not isinstance(el.get(k), (int, float)):
                errs.append(f"[{el.get('id')}] 缺少数字字段 {k}")
                el[k] = 0

    def make_box(el):
        geom(el)
        forbid(el)
        rname = el.get("role", "default")
        if rname not in ROLES:
            errs.append(f"[{el['id']}] role 只能是 {ROLES}，当前 {rname!r}")
            rname = "default"
        R = T["roles"][rname]
        tn = pick_tone(el, R.get("tone", "neutral"))
        res = lambda v: tn[v[1:]] if isinstance(v, str) and v.startswith("@") else v
        shape = el.get("shape", "round")
        if shape not in KINDS:
            shape = "round"
        icon = el.get("icon")
        if icon is not None and icon not in icon_catalog():
            warns.append(f"[{el['id']}] 图标库中未找到 {icon!r}，已跳过图标")
            icon = None
        l1 = R.get("line1", T["text"]["body"])
        l2 = R.get("line2", l1)
        st1 = {**l1, "color": res(l1["color"])}
        st2 = {**l2, "color": res(l2["color"])}
        hd = R.get("header")
        hd = {k: v * sc for k, v in hd.items()} if hd else None
        return dict(
            type="box", id=el["id"], role=rname, x=el["x"], y=el["y"], w=el["w"], h=el["h"],
            shape=shape, radius=R.get("radius", 12), fill=res(R["fill"]),
            stroke=res(R["stroke"]), stroke_width=R.get("stroke_width", 1),
            lines=lines(el, lambda i: st1 if i == 0 else st2),
            icon=icon, icon_color=res(R.get("icon_color", "#555555")),
            icon_size=R.get("icon_size", 30) * sc,
            icon_gap=R.get("icon_gap", 24) * sc,
            line_gap=R.get("line_gap", 10) * sc,
            header=hd, align="left" if hd else el.get("align", "center"),
            detail=el.get("detail"),
        )

    for idx, el in enumerate(spec_obj.get("elements", [])):
        t = el.get("type")
        if t == "box":
            el["id"] = need_id(el, idx)
            S["els"].append(make_box(el))
        elif t == "text":
            el["id"] = need_id(el, idx)
            geom(el)
            forbid(el)
            sname = el.get("style", "body")
            st = T["text"][sname if sname in TEXT_STYLES else "body"]
            S["els"].append(dict(
                type="text", id=el["id"], x=el["x"], y=el["y"], w=el["w"], h=el["h"],
                lines=lines(el, lambda i: st), align=el.get("align", "center"),
                line_gap=st.get("line_gap", 6) * sc, icon=None, icon_size=0, icon_gap=0, header=None,
                detail=el.get("detail"),
            ))
        elif t == "row":
            el["id"] = need_id(el, idx)
            geom(el)
            items = el.get("items") or []
            if not items:
                continue
            gap = el.get("gap", 0)
            wts = [it.get("weight", 1) for it in items]
            avail = el["w"] - gap * (len(items) - 1)
            x = el["x"]
            S["rows"][el["id"]] = []
            for it, wt in zip(items, wts):
                it = {**{k: el[k] for k in ("role", "tone", "icon", "align") if k in el}, **it}
                it["id"] = need_id(it, idx)
                iw = avail * wt / sum(wts)
                it.update(x=x, y=el["y"], w=iw, h=el["h"])
                x += iw + gap
                S["els"].append(make_box(it))
                S["rows"][el["id"]].append(it["id"])
        elif t == "arrow":
            el["id"] = el.get("id") or f"arrow{idx}"
            seen.add(el["id"])
            forbid(el, ("color", "width"))
            tn_name = el.get("tone")
            acol = T["tones"][tn_name]["stroke"] if tn_name in T["tones"] else T["arrow"]["color"]
            S["els"].append(dict(
                type="arrow", id=el["id"], frm=el.get("from"), to=el.get("to"),
                color=acol, width=T["arrow"]["width"], both=bool(el.get("both", False)),
                gap=el.get("gap", 0), dashed=bool(el.get("dashed", False)),
                from_side=el.get("from_side"), to_side=el.get("to_side"),
                routing=el.get("routing", "straight"), label=el.get("label"),
                detail=el.get("detail"),
            ))
        elif t == "line":
            el["id"] = need_id(el, idx)
            pts = el.get("points") or []
            wt = el.get("weight", "normal")
            tn = pick_tone(el, "neutral")
            S["els"].append(dict(
                type="line", id=el["id"], points=pts, color=tn["stroke"],
                width=T["lines"][wt if wt in WEIGHTS else "normal"], dashed=bool(el.get("dashed", False)),
            ))
        elif t == "dot":
            el["id"] = need_id(el, idx)
            tn = pick_tone(el, "blue")
            S["els"].append(dict(type="dot", id=el["id"], x=el["x"], y=el["y"], r=T["dot_radius"], color=tn["stroke"]))

    S["by"] = {e["id"]: e for e in S["els"] if e["type"] in ("box", "text")}
    for e in S["els"]:
        if e["type"] in ("box", "text"):
            lay = box_layout(e)
            avail = e["w"] - lay["text_x"] - 6
            for ln in e["lines"]:
                if text_w(ln) > avail + 2:
                    warns.append(f"[{e['id']}] 文字「{ln['text']}」估宽 {text_w(ln):.0f}px，可用 {avail:.0f}px")
            if lay["total"] > e["h"] + 2:
                warns.append(f"[{e['id']}] 内容估高 {lay['total']:.0f}px 大于框高 {e['h']:.0f}px")
    return S, errs, warns


def box_layout(e):
    lh = [ln["size"] * 1.3 for ln in e["lines"]]
    th = sum(lh) + e["line_gap"] * max(len(lh) - 1, 0)
    hd = e.get("header")
    if hd:
        s = e["icon_size"] if e.get("icon") else 0
        l0 = lh[0] if lh else 0
        return dict(
            lh=lh, total=hd["pad_y"] + th,
            icon_y=hd["pad_y"] + (l0 - s) / 2, icon_x=hd["pad_x"] + s / 2,
            text_y=hd["pad_y"], text_x=hd["pad_x"] + ((s + hd["icon_gap"]) if s else 0),
        )
    ih = (e["icon_size"] + (e["icon_gap"] if lh else 0)) if e.get("icon") else 0
    y0 = (e["h"] - (ih + th)) / 2
    return dict(lh=lh, total=ih + th, icon_y=y0, icon_x=e["w"] / 2, text_y=y0 + ih, text_x=6)


def ref_box(S, r):
    if isinstance(r, str):
        ids = S["rows"].get(r, [r])
    elif r and isinstance(r[0], str):
        ids = r
    else:
        return (r[0], r[1], 0, 0)
    bs = [S["by"][i] for i in ids if i in S["by"]]
    if not bs:
        return (0, 0, 0, 0)
    x0, y0 = min(b["x"] for b in bs), min(b["y"] for b in bs)
    x1, y1 = max(b["x"] + b["w"] for b in bs), max(b["y"] + b["h"] for b in bs)
    return (x0, y0, x1 - x0, y1 - y0)


def site(b, side):
    x, y, w, h = b
    return {
        "top": (x + w / 2, y),
        "bottom": (x + w / 2, y + h),
        "left": (x, y + h / 2),
        "right": (x + w, y + h / 2),
    }[side]


def arrow_geom(S, a):
    fb, tb = ref_box(S, a["frm"]), ref_box(S, a["to"])
    dx = (tb[0] + tb[2] / 2) - (fb[0] + fb[2] / 2)
    dy = (tb[1] + tb[3] / 2) - (fb[1] + fb[3] / 2)
    sf = a["from_side"] or (("bottom" if dy >= 0 else "top") if abs(dy) >= abs(dx) else ("right" if dx >= 0 else "left"))
    st = a["to_side"] or OPP[sf]
    p1, p2 = site(fb, sf), site(tb, st)
    L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    g = a["gap"]
    if L > 0 and 2 * g < L:
        ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
        p1, p2 = (p1[0] + ux * g, p1[1] + uy * g), (p2[0] - ux * g, p2[1] - uy * g)

    pts = [p1, p2]
    if a.get("routing") == "elbow" and abs(p1[0] - p2[0]) > 4 and abs(p1[1] - p2[1]) > 4:
        if sf == "bottom" and st in ("left", "right"):
            if p2[1] >= p1[1] + 36:
                pts = [p1, (p1[0], p2[1]), p2]
            else:
                ry = max(p1[1], p2[1]) + 38
                rx = p2[0] - 26 if st == "left" else p2[0] + 26
                pts = [p1, (p1[0], ry), (rx, ry), (rx, p2[1]), p2]
        elif sf == "top" and st in ("left", "right"):
            if p1[1] >= p2[1] + 36:
                pts = [p1, (p1[0], p2[1]), p2]
            else:
                ry = min(p1[1], p2[1]) - 38
                rx = p2[0] - 26 if st == "left" else p2[0] + 26
                pts = [p1, (p1[0], ry), (rx, ry), (rx, p2[1]), p2]
        elif sf in ("left", "right") and st in ("top", "bottom"):
            pts = [p1, (p2[0], p1[1]), p2]
        elif sf in ("left", "right"):
            mx = (p1[0] + p2[0]) / 2
            pts = [p1, (mx, p1[1]), (mx, p2[1]), p2]
        else:
            my = (p1[1] + p2[1]) / 2
            pts = [p1, (p1[0], my), (p2[0], my), p2]

    glue = g == 0 and isinstance(a["frm"], str) and a["frm"] in S["by"] and isinstance(a["to"], str) and a["to"] in S["by"]
    return pts, sf, st, glue


def path_midpoint(pts):
    if len(pts) <= 2:
        return ((pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2)
    best_i, best_len = 0, -1.0
    for i in range(len(pts) - 1):
        seg_len = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        if seg_len > best_len:
            best_len, best_i = seg_len, i
    return ((pts[best_i][0] + pts[best_i + 1][0]) / 2, (pts[best_i][1] + pts[best_i + 1][1]) / 2)


def bg_at_point(S, x, y):
    """返回坐标 (x, y) 所在最上层可见容器（如 group）的背景色，使连线标注融入底色。"""
    bg = S["bg"]
    for e in S["els"]:
        if e["type"] == "box" and e["fill"] != "none":
            if e["x"] <= x <= e["x"] + e["w"] and e["y"] <= y <= e["y"] + e["h"]:
                bg = e["fill"]
    return bg


# ------------------------------------------------------------------ 1. SVG（含可恢复状态 metadata）
def build_svg(S, path, theme_name):
    T = S["theme"]
    F = f"'{T['font']}','PingFang SC','Noto Sans CJK SC','Noto Sans SC',sans-serif"
    sc = DENSITY[S["raw"].get("canvas", {}).get("density", "standard")]
    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{S["W"]}" height="{S["H"]}" viewBox="0 0 {S["W"]} {S["H"]}" font-family="{escape(F)}">',
    ]
    payload = json.dumps({"theme": theme_name, "spec": S["raw"]}, ensure_ascii=False).replace("]]>", "]]]]><![CDATA[>")
    o.append(f'<metadata id="editable-diagram-state"><![CDATA[{payload}]]></metadata>')
    o.append(f'<rect width="100%" height="100%" fill="{S["bg"]}"/>')

    for e in S["els"]:
        if e["type"] == "arrow":
            pts, *_ = arrow_geom(S, e)
            d_attr = ' stroke-dasharray="6 4"' if e["dashed"] else ""
            p0, p1 = pts[0], pts[1]
            pn1, pn = pts[-2], pts[-1]
            ang_end = math.atan2(pn[1] - pn1[1], pn[0] - pn1[0])
            hx, hy = pn[0] - 9 * math.cos(ang_end), pn[1] - 9 * math.sin(ang_end)
            nx, ny = -math.sin(ang_end) * 4.5, math.cos(ang_end) * 4.5
            draw_pts = [list(p) for p in pts]
            draw_pts[-1] = [hx, hy]
            if e["both"]:
                ang_start = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                sx, sy = p0[0] + 9 * math.cos(ang_start), p0[1] + 9 * math.sin(ang_start)
                snx, sny = -math.sin(ang_start) * 4.5, math.cos(ang_start) * 4.5
                draw_pts[0] = [sx, sy]
                o.append(f'<path d="M{p0[0]:.1f},{p0[1]:.1f} L{sx + snx:.1f},{sy + sny:.1f} L{sx - snx:.1f},{sy - sny:.1f} z" fill="{e["color"]}"/>')
            d_path = " ".join(f"{'M' if i == 0 else 'L'}{pt[0]:.1f},{pt[1]:.1f}" for i, pt in enumerate(draw_pts))
            o.append(f'<path d="{d_path}" fill="none" stroke="{e["color"]}" stroke-width="{e["width"]}" stroke-linejoin="round"{d_attr}/>')
            o.append(f'<path d="M{pn[0]:.1f},{pn[1]:.1f} L{hx + nx:.1f},{hy + ny:.1f} L{hx - nx:.1f},{hy - ny:.1f} z" fill="{e["color"]}"/>')
            if e.get("label"):
                mx, my = path_midpoint(pts)
                cap = T["text"]["caption"]
                fsz = max(10, round(cap["size"] * sc))
                lw = text_w({"text": e["label"], "size": fsz}) + 14
                lh = fsz * 1.35 + 4
                pill_bg = bg_at_point(S, mx, my)
                o.append(f'<rect x="{mx - lw / 2:.1f}" y="{my - lh / 2:.1f}" width="{lw:.1f}" height="{lh:.1f}" rx="6" fill="{pill_bg}" opacity="0.96"/>')
                o.append(f'<text x="{mx:.1f}" y="{my + fsz * 0.35:.1f}" font-size="{fsz}" font-weight="400" fill="{cap["color"]}" text-anchor="middle">{escape(e["label"])}</text>')
            continue

        if e["type"] == "line":
            d_attr = ' stroke-dasharray="8 6"' if e["dashed"] else ""
            pts_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in e["points"])
            o.append(f'<polyline points="{pts_str}" fill="none" stroke="{e["color"]}" stroke-width="{e["width"]}" stroke-linejoin="round"{d_attr}/>')
            continue

        if e["type"] == "dot":
            o.append(f'<circle cx="{e["x"]}" cy="{e["y"]}" r="{e["r"]}" fill="{e["color"]}"/>')
            continue

        x, y, w, h = e["x"], e["y"], e["w"], e["h"]
        lay = box_layout(e)
        if e["type"] == "box":
            st = f'stroke="{e["stroke"]}" stroke-width="{e["stroke_width"]}"' if e["stroke"] != "none" else ""
            fl = e["fill"]
            if e["shape"] in ("rect", "round"):
                rx = min(e["radius"], w / 2, h / 2) if e["shape"] == "round" else 0
                o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fl}" {st}/>')
            elif e["shape"] == "ellipse":
                o.append(f'<ellipse cx="{x + w / 2}" cy="{y + h / 2}" rx="{w / 2}" ry="{h / 2}" fill="{fl}" {st}/>')
            else:
                o.append(f'<polygon points="{x + w / 2},{y} {x + w},{y + h / 2} {x + w / 2},{y + h} {x},{y + h / 2}" fill="{fl}" {st}/>')
            if e["icon"]:
                k, ox, oy = icon_xf(e["icon"], x + lay["icon_x"], y + lay["icon_y"], e["icon_size"])
                o.append(f'<g transform="translate({ox:.2f},{oy:.2f}) scale({k:.4f})"><path d="{icon_geom(e["icon"])["d"]}" fill="{e["icon_color"]}"/></g>')

        cy = y + lay["text_y"]
        for i, ln in enumerate(e["lines"]):
            mid = cy + lay["lh"][i] / 2
            cy += lay["lh"][i] + e["line_gap"]
            anchor, tx = {
                "left": ("start", x + lay["text_x"]),
                "right": ("end", x + w - 6),
            }.get(e["align"], ("middle", x + w / 2))
            o.append(f'<text x="{tx:.1f}" y="{mid + ln["size"] * 0.35:.1f}" font-size="{ln["size"]}" font-weight="{700 if ln["bold"] else 400}" fill="{ln["color"]}" text-anchor="{anchor}">{escape(ln["text"])}</text>')

    o.append("</svg>")
    open(path, "w", encoding="utf-8").write("\n".join(o))


# ------------------------------------------------------------------ 2. HTML 交互阅读与轻量编辑器
def build_html(S, path, theme_name):
    tpl_path = os.path.join(SCRIPT_DIR, "editor_template.html")
    tpl = open(tpl_path, encoding="utf-8").read()
    icons_payload = {}
    for name, info in icon_catalog().items():
        g = icon_geom(name)
        icons_payload[name] = {
            "zh": info["zh"],
            "d": g["d"],
            "bbox": list(g["bbox"]),
        }
    boot = {
        "themeName": theme_name,
        "spec": S["raw"],
        "themes": all_themes(),
        "icons": icons_payload,
    }
    boot_json = json.dumps(boot, ensure_ascii=False).replace("</script", "<\\/script")
    title = (S["raw"].get("_meta") or {}).get("title") or "Editable Diagram"
    html = tpl.replace("__PAGE_TITLE__", escape(title)).replace("__BOOT_DATA__", boot_json)
    open(path, "w", encoding="utf-8").write(html)


# ------------------------------------------------------------------ 3. Draw.io (.drawio) 原生 XML（内嵌 MDI 图标）
def icon_data_uri(name, color):
    d = icon_geom(name)["d"]
    svg_str = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{d}" fill="{color}"/></svg>'
    return "data:image/svg+xml," + urllib.parse.quote(svg_str, safe="")


def build_drawio(S, path):
    T = S["theme"]
    esc_attr = lambda s: escape(str(s), {'"': "&quot;"})
    cells = [
        '<mxCell id="0"/>',
        '<mxCell id="1" parent="0"/>',
    ]
    cell_id_map = {}
    side_pt = {
        "top": (0.5, 0),
        "bottom": (0.5, 1),
        "left": (0, 0.5),
        "right": (1, 0.5),
    }

    for idx, e in enumerate(S["els"]):
        cid = f"el_{idx + 2}"
        if e["type"] == "box":
            cell_id_map[e["id"]] = cid
            lay = box_layout(e)
            parts = []
            for i, ln in enumerate(e["lines"]):
                txt = escape(ln["text"])
                if ln["bold"]:
                    txt = f"<b>{txt}</b>"
                parts.append(f'<font style="font-size:{ln["size"]}px;color:{ln["color"]};">{txt}</font>')
            val_html = "<br/>".join(parts)

            fill_st = f"fillColor={e['fill']};" if e["fill"] != "none" else "fillColor=none;"
            stroke_st = f"strokeColor={e['stroke']};strokeWidth={e['stroke_width']};" if e["stroke"] != "none" else "strokeColor=none;"

            if e["shape"] == "ellipse":
                shape_st = "ellipse;"
            elif e["shape"] == "diamond":
                shape_st = "rhombus;"
            elif e["shape"] == "round":
                arc = min(30, round((e["radius"] / max(min(e["w"], e["h"]), 1)) * 100))
                shape_st = f"rounded=1;absoluteArcSize=1;arcSize={round(e['radius'] * 2)};"
            else:
                shape_st = "rounded=0;"

            if e.get("header"):
                align_st = f"align=left;verticalAlign=top;spacingTop={round(lay['text_y'] - 4)};spacingLeft={round(lay['text_x'])};"
            else:
                align_st = f"align={e['align']};verticalAlign=top;spacingTop={round(lay['text_y'] - 4)};spacingLeft=6;spacingRight=6;"

            style = f"{shape_st}{fill_st}{stroke_st}html=1;whiteSpace=wrap;fontFamily={esc_attr(T['font'])};{align_st}"
            cells.append(
                f'<mxCell id="{cid}" value="{esc_attr(val_html)}" style="{style}" vertex="1" parent="1">'
                f'<mxGeometry x="{e["x"]}" y="{e["y"]}" width="{e["w"]}" height="{e["h"]}" as="geometry"/>'
                f'</mxCell>'
            )

            # 内嵌 MDI 矢量图标作为子形状（拖动卡片时图标跟着走）
            if e.get("icon"):
                ic_id = cid + "_icon"
                uri = icon_data_uri(e["icon"], e["icon_color"])
                s = round(e["icon_size"])
                ix = round(lay["icon_x"] - s / 2)
                iy = round(lay["icon_y"])
                ic_style = f"shape=image;imageAspect=0;aspect=fixed;pointerEvents=0;image={uri};"
                cells.append(
                    f'<mxCell id="{ic_id}" value="" style="{ic_style}" vertex="1" parent="{cid}">'
                    f'<mxGeometry x="{ix}" y="{iy}" width="{s}" height="{s}" as="geometry"/>'
                    f'</mxCell>'
                )

        elif e["type"] == "text":
            cell_id_map[e["id"]] = cid
            parts = []
            for ln in e["lines"]:
                txt = escape(ln["text"])
                if ln["bold"]:
                    txt = f"<b>{txt}</b>"
                parts.append(f'<font style="font-size:{ln["size"]}px;color:{ln["color"]};">{txt}</font>')
            val_html = "<br/>".join(parts)
            style = f"text;html=1;whiteSpace=wrap;strokeColor=none;fillColor=none;align={e['align']};verticalAlign=middle;fontFamily={esc_attr(T['font'])};"
            cells.append(
                f'<mxCell id="{cid}" value="{esc_attr(val_html)}" style="{style}" vertex="1" parent="1">'
                f'<mxGeometry x="{e["x"]}" y="{e["y"]}" width="{e["w"]}" height="{e["h"]}" as="geometry"/>'
                f'</mxCell>'
            )

        elif e["type"] == "dot":
            r = e["r"]
            style = f"ellipse;aspect=fixed;fillColor={e['color']};strokeColor=none;"
            cells.append(
                f'<mxCell id="{cid}" value="" style="{style}" vertex="1" parent="1">'
                f'<mxGeometry x="{e["x"] - r}" y="{e["y"] - r}" width="{2 * r}" height="{2 * r}" as="geometry"/>'
                f'</mxCell>'
            )

        elif e["type"] == "line":
            pts = e["points"]
            if len(pts) >= 2:
                dash_st = "dashed=1;" if e["dashed"] else ""
                style = f"endArrow=none;html=1;rounded=1;strokeColor={e['color']};strokeWidth={e['width']};{dash_st}"
                mid_xml = "".join(f'<mxPoint x="{p[0]}" y="{p[1]}"/>' for p in pts[1:-1])
                arr_xml = f'<Array as="points">{mid_xml}</Array>' if mid_xml else ""
                cells.append(
                    f'<mxCell id="{cid}" value="" style="{style}" edge="1" parent="1">'
                    f'<mxGeometry relative="1" as="geometry">'
                    f'<mxPoint x="{pts[0][0]}" y="{pts[0][1]}" as="sourcePoint"/>'
                    f'<mxPoint x="{pts[-1][0]}" y="{pts[-1][1]}" as="targetPoint"/>'
                    f'{arr_xml}</mxGeometry></mxCell>'
                )

        elif e["type"] == "arrow":
            pts, sf, st, _ = arrow_geom(S, e)
            src_id = cell_id_map.get(e["frm"]) if isinstance(e["frm"], str) else None
            dst_id = cell_id_map.get(e["to"]) if isinstance(e["to"], str) else None
            ex_x, ex_y = side_pt[sf]
            en_x, en_y = side_pt[st]
            routing_st = "edgeStyle=orthogonalEdgeStyle;rounded=1;" if e.get("routing") == "elbow" else "edgeStyle=none;"
            start_st = "startArrow=classic;startFill=1;" if e["both"] else "startArrow=none;"
            dash_st = "dashed=1;" if e["dashed"] else ""
            cap_col = T["text"]["caption"]["color"]
            cap_sz = T["text"]["caption"]["size"]
            mx, my = path_midpoint(pts)
            lbl_bg = bg_at_point(S, mx, my)
            style = (
                f"{routing_st}html=1;{start_st}endArrow=classic;endFill=1;{dash_st}"
                f"strokeColor={e['color']};strokeWidth={e['width']};"
                f"exitX={ex_x};exitY={ex_y};exitDx=0;exitDy=0;"
                f"entryX={en_x};entryY={en_y};entryDx=0;entryDy=0;"
                f"fontFamily={esc_attr(T['font'])};fontSize={cap_sz};fontColor={cap_col};labelBackgroundColor={lbl_bg};"
            )
            val = esc_attr(e.get("label") or "")
            if src_id and dst_id:
                cells.append(
                    f'<mxCell id="{cid}" value="{val}" style="{style}" edge="1" parent="1" source="{src_id}" target="{dst_id}">'
                    f'<mxGeometry relative="1" as="geometry"/>'
                    f'</mxCell>'
                )
            else:
                cells.append(
                    f'<mxCell id="{cid}" value="{val}" style="{style}" edge="1" parent="1">'
                    f'<mxGeometry relative="1" as="geometry">'
                    f'<mxPoint x="{pts[0][0]}" y="{pts[0][1]}" as="sourcePoint"/>'
                    f'<mxPoint x="{pts[-1][0]}" y="{pts[-1][1]}" as="targetPoint"/>'
                    f'</mxGeometry></mxCell>'
                )

    xml_str = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<mxfile host="Editable-Diagram-Studio" type="device">\n'
        '  <diagram id="diagram-1" name="Diagram">\n'
        f'    <mxGraphModel dx="1422" dy="794" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{S["W"]}" pageHeight="{S["H"]}" background="{S["bg"]}">\n'
        '      <root>\n        ' + "\n        ".join(cells) + '\n      </root>\n'
        '    </mxGraphModel>\n'
        '  </diagram>\n'
        '</mxfile>\n'
    )
    open(path, "w", encoding="utf-8").write(xml_str)


# ------------------------------------------------------------------ 4. PPTX（缺 python-pptx 时优雅跳过）
def build_pptx(S, path):
    try:
        from pptx import Presentation
        from pptx.util import Emu, Pt
        from pptx.dml.color import RGBColor
        from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
        from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
        from pptx.enum.dml import MSO_LINE
        from pptx.oxml.ns import qn
        from lxml import etree
    except ImportError:
        return False

    E = lambda v: Emu(int(round(v * PX)))
    rgb = lambda h: RGBColor.from_string(h[1:].upper())
    prs = Presentation()
    prs.slide_width, prs.slide_height = E(S["W"]), E(S["H"])
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(S["bg"])
    AL = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
    SH = {"rect": MSO_SHAPE.RECTANGLE, "round": MSO_SHAPE.ROUNDED_RECTANGLE, "ellipse": MSO_SHAPE.OVAL, "diamond": MSO_SHAPE.DIAMOND}
    SITE = {"top": 0, "left": 1, "bottom": 2, "right": 3}
    SITE_ELLIPSE = {"top": 0, "left": 2, "bottom": 4, "right": 6}
    sc = DENSITY[S["raw"].get("canvas", {}).get("density", "standard")]

    def outline(shp, color, w_px):
        if color == "none":
            shp.line.fill.background()
        else:
            shp.line.color.rgb = rgb(color)
            shp.line.width = Pt(w_px * 0.75)

    def fill_text(tf, e, lay):
        tf.word_wrap = True
        tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.vertical_anchor = MSO_ANCHOR.TOP
        tf.margin_left, tf.margin_right = E(lay["text_x"]), E(6)
        tf.margin_top, tf.margin_bottom = E(lay["text_y"]), E(0)
        for i, ln in enumerate(e["lines"]):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = AL.get(e["align"], PP_ALIGN.CENTER)
            p.line_spacing = Pt(ln["size"] * 1.3 * 0.75)
            if i:
                p.space_before = Pt(e["line_gap"] * 0.75)
            r = p.add_run()
            r.text = ln["text"]
            f = r.font
            f.size, f.bold = Pt(ln["size"] * 0.75), ln["bold"]
            f.color.rgb = rgb(ln["color"])
            f.name = S["font"]
            rpr = r._r.get_or_add_rPr()
            ea = etree.SubElement(rpr, qn("a:ea"))
            ea.set("typeface", S["font"])
            rpr.find(qn("a:latin")).addnext(ea)

    def draw_icon(shapes, kind, cx, top, s, color):
        g = icon_geom(kind)
        k, ox, oy = icon_xf(kind, cx, top, s)
        x0, y0, x1, y1 = g["bbox"]
        sh = shapes.add_shape(MSO_SHAPE.RECTANGLE, E(ox + x0 * k), E(oy + y0 * k), E(max((x1 - x0) * k, 1)), E(max((y1 - y0) * k, 1)))
        sh.name = "icon:" + kind
        SC = 1000
        P = lambda x, y: f'<a:pt x="{round((x - x0) * SC)}" y="{round((y - y0) * SC)}"/>'
        parts = []
        for sg in g["segs"]:
            if sg[0] == "M":
                parts.append(f"<a:moveTo>{P(sg[1], sg[2])}</a:moveTo>")
            elif sg[0] == "L":
                parts.append(f"<a:lnTo>{P(sg[1], sg[2])}</a:lnTo>")
            elif sg[0] == "C":
                parts.append(f"<a:cubicBezTo>{P(sg[1], sg[2])}{P(sg[3], sg[4])}{P(sg[5], sg[6])}</a:cubicBezTo>")
            else:
                parts.append("<a:close/>")
        W_, H_ = max(1, round((x1 - x0) * SC)), max(1, round((y1 - y0) * SC))
        cg = etree.fromstring(
            '<a:custGeom xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
            '<a:rect l="0" t="0" r="r" b="b"/><a:pathLst><a:path w="%d" h="%d">%s</a:path></a:pathLst></a:custGeom>' % (W_, H_, "".join(parts))
        )
        spPr = sh._element.spPr
        spPr.replace(spPr.find(qn("a:prstGeom")), cg)
        sh.fill.solid()
        sh.fill.fore_color.rgb = rgb(color)
        sh.line.fill.background()

    made = {}
    for e in S["els"]:
        if e["type"] == "text":
            tb = slide.shapes.add_textbox(E(e["x"]), E(e["y"]), E(e["w"]), E(e["h"]))
            tb.name = e["id"]
            fill_text(tb.text_frame, e, box_layout(e))
            made[e["id"]] = (tb, "default")
        elif e["type"] == "box":
            lay = box_layout(e)
            parent = slide.shapes
            if e["icon"]:
                grp = slide.shapes.add_group_shape()
                grp.name = e["id"] + ".group"
                parent = grp.shapes
            shp = parent.add_shape(SH[e["shape"]], E(e["x"]), E(e["y"]), E(e["w"]), E(e["h"]))
            shp.name = e["id"]
            shp.shadow.inherit = False
            if e["shape"] == "round":
                shp.adjustments[0] = min(0.5, e["radius"] / min(e["w"], e["h"]))
            if e["fill"] == "none":
                shp.fill.background()
            else:
                shp.fill.solid()
                shp.fill.fore_color.rgb = rgb(e["fill"])
            outline(shp, e["stroke"], e["stroke_width"])
            fill_text(shp.text_frame, e, lay)
            if e["icon"]:
                draw_icon(parent, e["icon"], e["x"] + lay["icon_x"], e["y"] + lay["icon_y"], e["icon_size"], e["icon_color"])
            made[e["id"]] = (shp, "ellipse" if e["shape"] == "ellipse" else "default")
        elif e["type"] == "line":
            pts = e["points"]
            fb = slide.shapes.build_freeform(E(pts[0][0]), E(pts[0][1]), scale=1.0)
            fb.add_line_segments([(E(x), E(y)) for x, y in pts[1:]], close=False)
            sh = fb.convert_to_shape()
            sh.name = e["id"]
            sh.fill.background()
            outline(sh, e["color"], e["width"])
            if e["dashed"]:
                sh.line.dash_style = MSO_LINE.DASH
            etree.SubElement(sh.line._get_or_add_ln(), qn("a:round"))
        elif e["type"] == "dot":
            sh = slide.shapes.add_shape(MSO_SHAPE.OVAL, E(e["x"] - e["r"]), E(e["y"] - e["r"]), E(2 * e["r"]), E(2 * e["r"]))
            sh.name = e["id"]
            sh.fill.solid()
            sh.fill.fore_color.rgb = rgb(e["color"])
            sh.line.fill.background()
        elif e["type"] == "arrow":
            pts, sf, st, glue = arrow_geom(S, e)
            (x1, y1), (x2, y2) = pts[0], pts[-1]
            conn_type = MSO_CONNECTOR.ELBOW if e.get("routing") == "elbow" else MSO_CONNECTOR.STRAIGHT
            c = slide.shapes.add_connector(conn_type, E(x1), E(y1), E(x2), E(y2))
            c.name = e["id"]
            c.line.color.rgb = rgb(e["color"])
            c.line.width = Pt(e["width"] * 0.75)
            if e["dashed"]:
                c.line.dash_style = MSO_LINE.DASH
            ln = c.line._get_or_add_ln()
            if e["both"]:
                head = etree.SubElement(ln, qn("a:headEnd"))
                head.set("type", "triangle"); head.set("w", "med"); head.set("len", "med")
            tail = etree.SubElement(ln, qn("a:tailEnd"))
            tail.set("type", "triangle"); tail.set("w", "med"); tail.set("len", "med")
            if glue:
                (a, ka), (b, kb) = made[e["frm"]], made[e["to"]]
                tab = lambda k: SITE_ELLIPSE if k == "ellipse" else SITE
                c._connect_begin_to(a, tab(ka)[sf])
                c._connect_end_to(b, tab(kb)[st])
            if e.get("label"):
                mx, my = path_midpoint(pts)
                cap = S["theme"]["text"]["caption"]
                fsz = max(10, round(cap["size"] * sc))
                lw = text_w({"text": e["label"], "size": fsz}) + 14
                lh = fsz * 1.35 + 6
                lbl = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, E(mx - lw / 2), E(my - lh / 2), E(lw), E(lh))
                lbl.name = e["id"] + ".label"
                lbl.shadow.inherit = False
                lbl.fill.solid()
                lbl.fill.fore_color.rgb = rgb(bg_at_point(S, mx, my))
                lbl.line.fill.background()
                tf = lbl.text_frame
                tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = E(0)
                tf.vertical_anchor = MSO_ANCHOR.MIDDLE
                p = tf.paragraphs[0]
                p.alignment = PP_ALIGN.CENTER
                r = p.add_run()
                r.text = e["label"]
                r.font.size = Pt(fsz * 0.75)
                r.font.color.rgb = rgb(cap["color"])
                r.font.name = S["font"]

    for st in list(slide.shapes._spTree.iter(qn("p:style"))):
        st.getparent().remove(st)
    prs.save(path)
    return True


def main():
    ap = argparse.ArgumentParser(description="统一多格式渲染器（HTML / SVG / Draw.io / PPTX）")
    ap.add_argument("spec", nargs="?", help="spec.json 路径（或使用 --plan 传入逻辑结构）")
    ap.add_argument("--plan", help="直接传入无坐标的逻辑结构 plan.json，先自动排版再渲染")
    ap.add_argument("--out", default="out", help="输出目录")
    ap.add_argument("--theme", default="clean-light", help="主题名（clean-light/corporate-blue/dark-tech）或 all")
    ap.add_argument("--formats", default="all", help="输出格式，逗号分隔：html,svg,drawio,pptx（默认 all）")
    ap.add_argument("--list-themes", action="store_true")
    ap.add_argument("--list-icons", action="store_true")
    ap.add_argument("--find-icon", metavar="关键词")
    a = ap.parse_args()

    if a.list_themes:
        for n, T in all_themes().items():
            print(f"{n}\t{T.get('name', '')}\t{T.get('description', '')}")
        return
    if a.list_icons:
        print("| 图标名 | 中文 | 关键词 |\n|---|---|---|")
        for n, v in icon_catalog().items():
            print(f"| {n} | {v['zh']} | {v['tags']} |")
        return
    if a.find_icon:
        hits = suggest_icons(a.find_icon, 10)
        print("\n".join(f"{n}\t{icon_catalog()[n]['zh']}" for n in hits) if hits else "没有匹配的图标：请省略 icon 并按文档方法扩展")
        return

    if not a.spec and not a.plan:
        ap.error("需要传入 spec.json 路径或 --plan plan.json")

    fmts = {"html", "svg", "drawio", "pptx"} if a.formats == "all" else {x.strip().lower() for x in a.formats.split(",") if x.strip()}
    names = list(all_themes()) if a.theme == "all" else [a.theme]

    plan_obj = json.load(open(a.plan, encoding="utf-8")) if a.plan else None
    raw_spec = None if plan_obj else json.load(open(a.spec, encoding="utf-8"))

    for k, name in enumerate(names):
        T = load_theme(name)
        out = os.path.join(a.out, name) if a.theme == "all" else a.out
        os.makedirs(out, exist_ok=True)

        if plan_obj is not None:
            spec_obj, layout_warns = layout_mod.build_spec(plan_obj, T)
            with open(os.path.join(out, "spec.json"), "w", encoding="utf-8") as f:
                json.dump(spec_obj, f, ensure_ascii=False, indent=2)
            if k == 0:
                for w in layout_warns:
                    print("[排版警告]", w)
        else:
            spec_obj = raw_spec

        S, errs, warns = load_spec(spec_obj, T)
        if k == 0:
            for w in warns:
                print("[校验警告]", w)
            if errs:
                for e in errs:
                    print("[错误]", e)
                sys.exit(f"\n共 {len(errs)} 个错误，未生成文件。")

        print(f"[主题] {name}（{T.get('name', '')}）")
        if "svg" in fmts:
            svg_p = os.path.join(out, "diagram.svg")
            build_svg(S, svg_p, name)
            print(f"  [OK] {svg_p}  (矢量图，内嵌可恢复状态)")
        if "html" in fmts:
            html_p = os.path.join(out, "diagram.html")
            build_html(S, html_p, name)
            print(f"  [OK] {html_p}  (浏览器可看可微调)")
        if "drawio" in fmts:
            dio_p = os.path.join(out, "diagram.drawio")
            build_drawio(S, dio_p)
            print(f"  [OK] {dio_p}  (Draw.io 原生文件，已内嵌 MDI 图标)")
        if "pptx" in fmts:
            pptx_p = os.path.join(out, "diagram.pptx")
            if build_pptx(S, pptx_p):
                print(f"  [OK] {pptx_p}  (PowerPoint 原生形状)")
            elif k == 0:
                print("  [提示] 未检测到 python-pptx，已优雅跳过 .pptx 生成（可执行 pip install python-pptx 启用）；其余格式均已正常输出。")


if __name__ == "__main__":
    main()
