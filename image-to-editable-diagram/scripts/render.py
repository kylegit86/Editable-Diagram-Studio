#!/usr/bin/env python3
"""spec.json -> 可编辑 .pptx（原生形状）+ preview.svg（+ preview.png，若本机有转换工具）

用法:  python render.py spec.json --out out/ --theme clean-light
只做两件事：1) 严格校验 spec（出错会指明哪个元素哪个字段）；2) 确定性渲染。
依赖: python-pptx（必需）。PNG 预览可选: LibreOffice(soffice)+pdftoppm，或 cairosvg / rsvg-convert。
"""
import argparse, difflib, json, math, os, re, shlex, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import svgpath
from xml.sax.saxutils import escape

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
PX = 9525  # 1 px = 9525 EMU (96 dpi)
KINDS = ("rect", "round", "ellipse", "diamond")
OPP = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}

# ------------------------------------------------------------------ 图标库（icons/catalog.json + icons/svg/*.svg）
ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "icons")
_CAT, _GEOM = None, {}

def icon_catalog():
    global _CAT
    if _CAT is None:
        f = os.path.join(ICON_DIR, "catalog.json")
        _CAT = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
    return _CAT

def icon_geom(name):
    """读取并解析图标：返回 {d, segs, bbox}。segs 只含 M/L/C/Z 绝对坐标。"""
    if name not in _GEOM:
        txt = open(os.path.join(ICON_DIR, "svg", icon_catalog()[name]["mdi"] + ".svg"), encoding="utf-8").read()
        d = " ".join(re.findall(r'\sd="([^"]+)"', txt))
        segs = svgpath.parse_path(d)
        _GEOM[name] = dict(d=d, segs=segs, bbox=svgpath.bbox(segs))
    return _GEOM[name]

def icon_xf(kind, cx, top, s):
    """icon_size = 图标可见部分的最大边（像素）。图标在 s x s 的方块里居中；
    返回 (k, ox, oy)：图标网格点 (x,y) -> 画布像素 (ox + x*k, oy + y*k)"""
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

# ------------------------------------------------------------------ 主题
ROLES = ("container", "group", "card", "input", "default", "accent", "process", "check", "output", "human", "plain", "solid")
TONES = ("neutral", "blue", "green", "purple", "orange", "red")
TONE_FIELDS = ("tint", "stroke", "ink", "solid", "on_solid", "on_solid_sub")
TEXT_STYLES = ("title", "heading", "label", "body", "caption")
WEIGHTS = ("thin", "normal", "thick")
DENSITY = {"compact": 0.9, "standard": 1.0, "loose": 1.1}
# spec 里禁止直接写的样式字段：样式只能来自主题（role / tone / style / weight），这样所有图风格一致
RAW = ("fill", "stroke", "stroke_width", "radius", "icon_color", "color", "size", "bold", "icon_size", "icon_gap", "line_gap", "font")

def theme_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "themes")

def all_themes():
    d, out = theme_dir(), {}
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.endswith(".json"):
                out[f[:-5]] = json.load(open(os.path.join(d, f), encoding="utf-8"))
    return out

def load_theme(name):
    path = name if name.endswith(".json") else os.path.join(theme_dir(), name + ".json")
    if not os.path.exists(path):
        sys.exit(f"[错误] 找不到主题 {name!r}。可用主题: {', '.join(all_themes()) or '(themes/ 目录为空)'}")
    T = json.load(open(path, encoding="utf-8"))
    hexv = lambda v: isinstance(v, str) and bool(HEX.match(v))
    ref = lambda v, none=False: hexv(v) or (none and v == "none") or (isinstance(v, str) and v.startswith("@") and v[1:] in TONE_FIELDS)
    num = lambda v: isinstance(v, (int, float))
    bad = []
    if not hexv(T.get("canvas_bg")): bad.append("canvas_bg")
    if not isinstance(T.get("font"), str): bad.append("font")
    ar = T.get("arrow") or {}
    if not (hexv(ar.get("color")) and num(ar.get("width"))): bad.append("arrow.color/width")
    if not all(num((T.get("lines") or {}).get(w)) for w in WEIGHTS): bad.append("lines.thin/normal/thick")
    if not num(T.get("dot_radius")): bad.append("dot_radius")
    for n in TEXT_STYLES:
        st = (T.get("text") or {}).get(n) or {}
        if not (num(st.get("size")) and hexv(st.get("color"))): bad.append(f"text.{n}")
    for n in TONES:
        tn = (T.get("tones") or {}).get(n) or {}
        for f in TONE_FIELDS:
            if not hexv(tn.get(f)): bad.append(f"tones.{n}.{f}")
    for n in ROLES:
        R = (T.get("roles") or {}).get(n)
        if not R or not (ref(R.get("fill"), True) and ref(R.get("stroke"), True)):
            bad.append(f"roles.{n}.fill/stroke")
            continue
        if R.get("tone", "neutral") not in TONES: bad.append(f"roles.{n}.tone")
        if n == "container":
            continue
        l1, l2 = R.get("line1") or {}, R.get("line2")
        if not (num(l1.get("size")) and ref(l1.get("color")) and ref(R.get("icon_color"))):
            bad.append(f"roles.{n}.line1/icon_color")
        elif l2 and not (num(l2.get("size")) and ref(l2.get("color")) and l2["size"] <= l1["size"]):
            bad.append(f"roles.{n}.line2（说明行字号不能大于标题行）")
    if bad:
        sys.exit(f"[错误] 主题 {name} 缺字段/颜色不合法: " + "; ".join(bad))
    return T

# ------------------------------------------------------------------ 载入与校验
def load(path, T):
    errs, warns = [], []
    try:
        spec = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        sys.exit(f"[错误] 读不了 {path}: {e}")
    cv = spec.get("canvas") or {}
    W, H = cv.get("width"), cv.get("height")
    if not all(isinstance(v, (int, float)) and v > 0 for v in (W, H)):
        errs.append("canvas.width / canvas.height 必须是正数（单位像素，建议等于原图像素尺寸）")
        W = H = 1000
    if "background" in cv or "font" in spec:
        errs.append("canvas.background 和顶层 font 已取消：背景色、字体由主题决定，请删掉")
    dens = cv.get("density", "standard")
    if dens not in DENSITY:
        errs.append(f"canvas.density 只能是 {tuple(DENSITY)}，当前 {dens!r}")
        dens = "standard"
    sc = DENSITY[dens]
    S = dict(W=W, H=H, bg=T["canvas_bg"], font=T["font"], els=[], rows={}, theme=T)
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
            errs.append(f"[{el.get('id')}] 不能写 {', '.join(bad)}：颜色/字号/圆角等样式由主题决定，请改用 role / tone（role 可选: {', '.join(ROLES)}；tone 可选: {', '.join(TONES)}）")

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
                errs.append(f"[{el.get('id')}] lines 的每一项必须是字符串")
                continue
            if len(ln) > 1:
                errs.append(f"[{el.get('id')}] lines 里只能写文字本身；字号/颜色/粗细由主题决定")
            st = style_of(i)
            out.append(dict(text=ln["text"], size=max(8, round(st["size"] * sc)), bold=bool(st.get("bold", False)), color=st["color"]))
        return out

    def geom(el):
        for k in ("x", "y", "w", "h"):
            if not isinstance(el.get(k), (int, float)):
                errs.append(f"[{el.get('id')}] 缺少数字字段 {k}")
                el[k] = 0
        if el["w"] <= 0 or el["h"] <= 0:
            errs.append(f"[{el['id']}] w/h 必须大于 0")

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
            errs.append(f"[{el['id']}] shape 只能是 {KINDS}，当前 {shape!r}")
            shape = "round"
        icon = el.get("icon")
        if icon is not None and icon not in icon_catalog():
            sug = suggest_icons(str(icon))
            errs.append(f"[{el['id']}] 图标库里没有 {icon!r}。" + (f"相近的有: {', '.join(sug)}。" if sug else "") +
                        "用 --find-icon 关键词 搜索；确实没有合适的就不要写 icon（不要自己编名字或自己画）")
            icon = None
        l1 = R.get("line1", T["text"]["body"])
        l2 = R.get("line2", l1)
        st1 = {**l1, "color": res(l1["color"])}
        st2 = {**l2, "color": res(l2["color"])}
        hd = R.get("header")
        hd = {k: v * sc for k, v in hd.items()} if hd else None
        return dict(type="box", id=el["id"], x=el["x"], y=el["y"], w=el["w"], h=el["h"], shape=shape,
                    radius=R.get("radius", 12), fill=res(R["fill"]), stroke=res(R["stroke"]), stroke_width=R.get("stroke_width", 1),
                    lines=lines(el, lambda i: st1 if i == 0 else st2), icon=icon, icon_color=res(R.get("icon_color", "#555555")),
                    icon_size=R.get("icon_size", 30) * sc, icon_gap=R.get("icon_gap", 24) * sc, line_gap=R.get("line_gap", 10) * sc,
                    header=hd, align="left" if hd else el.get("align", "center"))

    for idx, el in enumerate(spec.get("elements", [])):
        t = el.get("type")
        if t == "box":
            el["id"] = need_id(el, idx)
            S["els"].append(make_box(el))
        elif t == "text":
            el["id"] = need_id(el, idx)
            geom(el)
            forbid(el)
            sname = el.get("style", "body")
            if sname not in TEXT_STYLES:
                errs.append(f"[{el['id']}] style 只能是 {TEXT_STYLES}，当前 {sname!r}")
                sname = "body"
            st = T["text"][sname]
            S["els"].append(dict(type="text", id=el["id"], x=el["x"], y=el["y"], w=el["w"], h=el["h"],
                                 lines=lines(el, lambda i: st), align=el.get("align", "center"),
                                 line_gap=st.get("line_gap", 6) * sc, icon=None, icon_size=0, icon_gap=0, header=None))
        elif t == "row":
            el["id"] = need_id(el, idx)
            geom(el)
            forbid(el)
            if "style" in el:
                errs.append(f"[{el['id']}] row.style 已取消：请把 role / tone / icon 直接写在 row 上")
            items = el.get("items") or []
            if not items:
                errs.append(f"[{el['id']}] row.items 不能为空")
                continue
            gap = el.get("gap", 0)
            wts = [it.get("weight", 1) for it in items]
            avail = el["w"] - gap * (len(items) - 1)
            x = el["x"]
            S["rows"][el["id"]] = []
            for it, wt in zip(items, wts):
                it = {**{k: el[k] for k in ("role", "tone", "icon", "align") if k in el}, **it}
                it["id"] = need_id(it, idx)
                it.pop("weight", None)
                iw = avail * wt / sum(wts)
                it.update(x=x, y=el["y"], w=iw, h=el["h"])
                x += iw + gap
                S["els"].append(make_box(it))
                S["rows"][el["id"]].append(it["id"])
        elif t == "arrow":
            el["id"] = el.get("id") or f"arrow{idx}"
            seen.add(el["id"])
            forbid(el, ("color", "width"))
            S["els"].append(dict(type="arrow", id=el["id"], frm=el.get("from"), to=el.get("to"),
                                 color=T["arrow"]["color"], width=T["arrow"]["width"], both=bool(el.get("both", False)),
                                 gap=el.get("gap", 0), dashed=bool(el.get("dashed", False)),
                                 from_side=el.get("from_side"), to_side=el.get("to_side")))
        elif t == "line":
            el["id"] = need_id(el, idx)
            forbid(el, ("color", "width", "stroke", "stroke_width"))
            pts = el.get("points")
            okp = isinstance(pts, list) and len(pts) >= 2 and all(isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in pts)
            if not okp:
                errs.append(f"[{el['id']}] points 必须是至少两个 [x,y] 点的列表，如 [[200,769],[200,832],[826,832]]")
                continue
            wt = el.get("weight", "normal")
            if wt not in WEIGHTS:
                errs.append(f"[{el['id']}] weight 只能是 {WEIGHTS}，当前 {wt!r}")
                wt = "normal"
            tn = pick_tone(el, "neutral")
            S["els"].append(dict(type="line", id=el["id"], points=pts, color=tn["stroke"], width=T["lines"][wt], dashed=bool(el.get("dashed", False))))
        elif t == "dot":
            el["id"] = need_id(el, idx)
            forbid(el, ("color", "size", "stroke", "fill"))
            if not all(isinstance(el.get(k), (int, float)) for k in ("x", "y")):
                errs.append(f"[{el['id']}] dot 需要数字字段 x, y（圆心坐标）")
                continue
            tn = pick_tone(el, "blue")
            S["els"].append(dict(type="dot", id=el["id"], x=el["x"], y=el["y"], r=T["dot_radius"], color=tn["stroke"]))
        else:
            errs.append(f"elements[{idx}] type 只能是 box / text / row / arrow / line / dot，当前 {t!r}")

    S["by"] = {e["id"]: e for e in S["els"] if e["type"] in ("box", "text")}
    by = S["by"]
    for e in S["els"]:
        if e["type"] == "arrow":
            for end in ("frm", "to"):
                r = e[end]
                ok = (isinstance(r, str) and (r in by or r in S["rows"])) or \
                     (isinstance(r, list) and r and all(isinstance(i, str) and i in by for i in r)) or \
                     (isinstance(r, list) and len(r) == 2 and all(isinstance(i, (int, float)) for i in r))
                if not ok:
                    errs.append(f"[{e['id']}] {'from' if end == 'frm' else 'to'} 必须是已存在的 id / id 列表 / [x,y] 坐标，当前 {r!r}")
            continue
        if e["type"] == "line":
            if any(p[0] < -2 or p[1] < -2 or p[0] > W + 2 or p[1] > H + 2 for p in e["points"]):
                errs.append(f"[{e['id']}] 有点超出画布 {W}x{H}")
            continue
        if e["type"] == "dot":
            continue
        if e["x"] < -2 or e["y"] < -2 or e["x"] + e["w"] > W + 2 or e["y"] + e["h"] > H + 2:
            errs.append(f"[{e['id']}] 超出画布 {W}x{H}: x={e['x']:.0f} y={e['y']:.0f} w={e['w']:.0f} h={e['h']:.0f}")
        lay = layout(e)
        avail = e["w"] - lay["text_x"] - 6
        for ln in e["lines"]:
            if text_w(ln) > avail:
                warns.append(f"[{e['id']}] 文字「{ln['text']}」估计宽 {text_w(ln):.0f}px，框内可用 {avail:.0f}px，可能折行：请加宽方框，或把 canvas.density 调小一档（字号由主题决定，不能单独改）")
        if lay["total"] > e["h"] + 1:
            warns.append(f"[{e['id']}] 内容估计高 {lay['total']:.0f}px 大于框高 {e['h']:.0f}px，请加高方框")
    boxes = [e for e in S["els"] if e["type"] == "box"]
    for i, a_ in enumerate(boxes):
        for b_ in boxes[i + 1:]:
            ix = min(a_["x"] + a_["w"], b_["x"] + b_["w"]) - max(a_["x"], b_["x"])
            iy = min(a_["y"] + a_["h"], b_["y"] + b_["h"]) - max(a_["y"], b_["y"])
            if ix > 1 and iy > 1 and not (contains(a_, b_) or contains(b_, a_)):
                warns.append(f"[{a_['id']}] 与 [{b_['id']}] 部分重叠（{ix:.0f}x{iy:.0f}px）：若是一个压在另一个的边上，通常是坐标估错或元素被挤出了外框")
    return S, errs, warns

def contains(a, b):
    return a["x"] <= b["x"] + 1 and a["y"] <= b["y"] + 1 and a["x"] + a["w"] >= b["x"] + b["w"] - 1 and a["y"] + a["h"] >= b["y"] + b["h"] - 1

def text_w(ln):
    return sum(ln["size"] * (1.0 if ord(c) >= 0x2E80 else 0.55) for c in ln["text"])

def layout(e):
    lh = [ln["size"] * 1.3 for ln in e["lines"]]
    th = sum(lh) + e["line_gap"] * max(len(lh) - 1, 0)
    hd = e.get("header")
    if hd:  # 分组标题栏：图标在标题左边，文字靠左
        s = e["icon_size"] if e.get("icon") else 0
        l0 = lh[0] if lh else 0
        return dict(lh=lh, total=hd["pad_y"] + th, icon_y=hd["pad_y"] + (l0 - s) / 2, icon_x=hd["pad_x"] + s / 2,
                    text_y=hd["pad_y"], text_x=hd["pad_x"] + ((s + hd["icon_gap"]) if s else 0))
    ih = (e["icon_size"] + (e["icon_gap"] if lh else 0)) if e.get("icon") else 0
    y0 = (e["h"] - (ih + th)) / 2
    return dict(lh=lh, total=ih + th, icon_y=y0, icon_x=e["w"] / 2, text_y=y0 + ih, text_x=6)

# ------------------------------------------------------------------ 箭头几何
def ref_box(S, r):
    if isinstance(r, str):
        ids = S["rows"].get(r, [r])
    elif r and isinstance(r[0], str):
        ids = r
    else:
        return (r[0], r[1], 0, 0)
    bs = [S["by"][i] for i in ids]
    x0, y0 = min(b["x"] for b in bs), min(b["y"] for b in bs)
    x1, y1 = max(b["x"] + b["w"] for b in bs), max(b["y"] + b["h"] for b in bs)
    return (x0, y0, x1 - x0, y1 - y0)

def site(b, side):
    x, y, w, h = b
    return {"top": (x + w / 2, y), "bottom": (x + w / 2, y + h), "left": (x, y + h / 2), "right": (x + w, y + h / 2)}[side]

def arrow_geom(S, a):
    fb, tb = ref_box(S, a["frm"]), ref_box(S, a["to"])
    dx, dy = (tb[0] + tb[2] / 2) - (fb[0] + fb[2] / 2), (tb[1] + tb[3] / 2) - (fb[1] + fb[3] / 2)
    sf = a["from_side"] or (("bottom" if dy >= 0 else "top") if abs(dy) >= abs(dx) else ("right" if dx >= 0 else "left"))
    st = a["to_side"] or OPP[sf]
    p1, p2 = site(fb, sf), site(tb, st)
    L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    g = a["gap"]
    if L > 0 and 2 * g < L:
        ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
        p1, p2 = (p1[0] + ux * g, p1[1] + uy * g), (p2[0] - ux * g, p2[1] - uy * g)
    glue = g == 0 and isinstance(a["frm"], str) and a["frm"] in S["by"] and isinstance(a["to"], str) and a["to"] in S["by"]
    return p1, p2, sf, st, glue

# ------------------------------------------------------------------ PPTX
def build_pptx(S, path):
    from pptx import Presentation
    from pptx.util import Emu, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
    from pptx.enum.dml import MSO_LINE
    from pptx.oxml.ns import qn
    from lxml import etree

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
        cg = etree.fromstring('<a:custGeom xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
                              '<a:rect l="0" t="0" r="r" b="b"/><a:pathLst><a:path w="%d" h="%d">%s</a:path></a:pathLst></a:custGeom>' % (W_, H_, "".join(parts)))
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
            fill_text(tb.text_frame, e, layout(e))
            made[e["id"]] = (tb, "default")
        elif e["type"] == "box":
            lay = layout(e)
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
        else:
            (x1, y1), (x2, y2), sf, st, glue = arrow_geom(S, e)
            c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, E(x1), E(y1), E(x2), E(y2))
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
            if glue:  # 箭头"粘"在方框上：之后在 PowerPoint 里移动方框，箭头会跟着走
                (a, ka), (b, kb) = made[e["frm"]], made[e["to"]]
                tab = lambda k: SITE_ELLIPSE if k == "ellipse" else SITE
                c._connect_begin_to(a, tab(ka)[sf])
                c._connect_end_to(b, tab(kb)[st])
    for st in list(slide.shapes._spTree.iter(qn("p:style"))):  # 去掉主题样式引用：形状只用我们显式设置的填充/线条，不带主题阴影
        st.getparent().remove(st)
    prs.save(path)

# ------------------------------------------------------------------ SVG 预览
def build_svg(S, path):
    F = "'Microsoft YaHei','PingFang SC','Noto Sans CJK SC','Noto Sans SC',sans-serif"
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{S["W"]}" height="{S["H"]}" viewBox="0 0 {S["W"]} {S["H"]}" font-family="{F}">',
         f'<rect width="100%" height="100%" fill="{S["bg"]}"/>']
    for e in S["els"]:
        if e["type"] == "arrow":
            (x1, y1), (x2, y2), *_ = arrow_geom(S, e)
            d = ' stroke-dasharray="6 4"' if e["dashed"] else ""
            ang = math.atan2(y2 - y1, x2 - x1)
            hx, hy = x2 - 9 * math.cos(ang), y2 - 9 * math.sin(ang)
            nx, ny = -math.sin(ang) * 4.5, math.cos(ang) * 4.5
            sx, sy = x1, y1
            if e["both"]:
                sx, sy = x1 + 9 * math.cos(ang), y1 + 9 * math.sin(ang)
                o.append(f'<path d="M{x1:.1f},{y1:.1f} L{sx + nx:.1f},{sy + ny:.1f} L{sx - nx:.1f},{sy - ny:.1f} z" fill="{e["color"]}"/>')
            o.append(f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{hx:.1f}" y2="{hy:.1f}" stroke="{e["color"]}" stroke-width="{e["width"]}"{d}/>')
            o.append(f'<path d="M{x2:.1f},{y2:.1f} L{hx + nx:.1f},{hy + ny:.1f} L{hx - nx:.1f},{hy - ny:.1f} z" fill="{e["color"]}"/>')
            continue
        if e["type"] == "line":
            d = ' stroke-dasharray="8 6"' if e["dashed"] else ""
            o.append(f'<polyline points="{" ".join(f"{px:.1f},{py:.1f}" for px, py in e["points"])}" fill="none" stroke="{e["color"]}" stroke-width="{e["width"]}" stroke-linejoin="round"{d}/>')
            continue
        if e["type"] == "dot":
            o.append(f'<circle cx="{e["x"]}" cy="{e["y"]}" r="{e["r"]}" fill="{e["color"]}"/>')
            continue
        x, y, w, h = e["x"], e["y"], e["w"], e["h"]
        lay = layout(e)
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
            anchor, tx = {"left": ("start", x + lay["text_x"]), "right": ("end", x + w - 6)}.get(e["align"], ("middle", x + w / 2))
            o.append(f'<text x="{tx:.1f}" y="{mid + ln["size"] * 0.35:.1f}" font-size="{ln["size"]}" font-weight="{700 if ln["bold"] else 400}" fill="{ln["color"]}" text-anchor="{anchor}">{escape(ln["text"])}</text>')
    o.append("</svg>")
    open(path, "w", encoding="utf-8").write("\n".join(o))

# ------------------------------------------------------------------ PNG 预览（尽力而为）
def make_png(pptx, svg, outdir):
    png = os.path.join(outdir, "preview.png")
    cmd = shlex.split(os.environ["SOFFICE"]) if os.environ.get("SOFFICE") else [p for p in (shutil.which("soffice"), shutil.which("libreoffice")) if p][:1]
    if cmd and shutil.which("pdftoppm"):
        try:
            subprocess.run(cmd + ["--headless", "--convert-to", "pdf", "--outdir", outdir, pptx], check=True, timeout=90, capture_output=True)
            pdf = os.path.join(outdir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
            subprocess.run(["pdftoppm", "-png", "-r", "96", "-singlefile", pdf, os.path.join(outdir, "preview")], check=True, timeout=60, capture_output=True)
            os.remove(pdf)
            return png, "由 .pptx 经 LibreOffice 渲染（最接近真实文件）"
        except Exception:
            pass
    try:
        import cairosvg
        cairosvg.svg2png(url=svg, write_to=png)
        return png, "由 preview.svg 经 cairosvg 渲染"
    except Exception:
        pass
    if shutil.which("rsvg-convert"):
        try:
            subprocess.run(["rsvg-convert", svg, "-o", png], check=True, timeout=60)
            return png, "由 preview.svg 经 rsvg-convert 渲染"
        except Exception:
            pass
    return None, None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec", nargs="?")
    ap.add_argument("--out", default="out")
    ap.add_argument("--theme", default="clean-light", help="主题名（见 --list-themes），或 all = 每个主题各出一份")
    ap.add_argument("--list-themes", action="store_true")
    ap.add_argument("--list-icons", action="store_true", help="以 markdown 表格列出图标库")
    ap.add_argument("--find-icon", metavar="关键词", help="按名字/中文/关键词搜索图标，如 --find-icon 时钟")
    ap.add_argument("--icon-sheet", action="store_true", help="把整个图标库渲染成一张预览图（输出到 --out）")
    ap.add_argument("--no-png", action="store_true")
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
        print("\n".join(f"{n}\t{icon_catalog()[n]['zh']}" for n in hits) if hits else "没有匹配的图标：请不要写 icon，并在报告里说明")
        return
    if a.icon_sheet:
        cat, cols, bw, bh, gap, m = icon_catalog(), 6, 190, 150, 10, 20
        rows = (len(cat) + cols - 1) // cols
        els = [{"type": "box", "id": "i_" + n, "role": "default", "icon": n, "x": m + (i % cols) * (bw + gap),
                "y": m + (i // cols) * (bh + gap), "w": bw, "h": bh, "lines": [n, v["zh"]]} for i, (n, v) in enumerate(cat.items())]
        os.makedirs(a.out, exist_ok=True)
        a.spec = os.path.join(a.out, "icon_sheet_spec.json")
        json.dump({"canvas": {"width": m * 2 + cols * bw + (cols - 1) * gap, "height": m * 2 + rows * bh + (rows - 1) * gap}, "elements": els},
                  open(a.spec, "w", encoding="utf-8"), ensure_ascii=False)
    if not a.spec:
        ap.error("需要 spec.json 路径")
    names = list(all_themes()) if a.theme == "all" else [a.theme]
    for k, name in enumerate(names):
        T = load_theme(name)
        S, errs, warns = load(a.spec, T)
        if k == 0:
            for w in warns:
                print("[警告]", w)
            if errs:
                for e in errs:
                    print("[错误]", e)
                sys.exit(f"\n共 {len(errs)} 个错误，未生成文件。请修改 spec 后重试。")
        out = os.path.join(a.out, name) if a.theme == "all" else a.out
        os.makedirs(out, exist_ok=True)
        pptx, svg = os.path.join(out, "diagram.pptx"), os.path.join(out, "preview.svg")
        build_pptx(S, pptx)
        build_svg(S, svg)
        nb = sum(e["type"] == "box" for e in S["els"])
        na = sum(e["type"] in ("arrow", "line") for e in S["els"])
        print(f"[主题] {name}（{T.get('name', '')}）")
        print(f"[OK] {pptx}  ({nb} 个方框, {na} 条箭头/线)")
        print(f"[OK] {svg}")
        if not a.no_png:
            png, how = make_png(pptx, svg, out)
            print(f"[OK] {png}  {how}" if png else "[提示] 本机没有可用的 PNG 转换工具（soffice+pdftoppm / cairosvg / rsvg-convert），请直接用浏览器打开 preview.svg 查看")
        if k == 0:
            print("\n[文字清单] 请逐条和原图核对（一字不差，包括 · / → 等符号）：")
            for e in S["els"]:
                for ln in e.get("lines", []):
                    print(f"  {e['id']}: {ln['text']}")

if __name__ == "__main__":
    main()
