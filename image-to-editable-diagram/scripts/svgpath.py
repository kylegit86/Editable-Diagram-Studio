"""最小 SVG 路径解析：把 d="..." 转成只含 M / L / C / Z 的绝对坐标线段（弧线、二次曲线都转成三次贝塞尔）。"""
import math, re

_NUM = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")

def arc_to_cubics(x1, y1, rx, ry, phi, fa, fs, x2, y2):
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        return [("L", x2, y2)]
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(phi)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = x1p ** 2 / rx ** 2 + y1p ** 2 / ry ** 2
    if lam > 1:
        s = math.sqrt(lam)
        rx, ry = rx * s, ry * s
    num = rx ** 2 * ry ** 2 - rx ** 2 * y1p ** 2 - ry ** 2 * x1p ** 2
    den = rx ** 2 * y1p ** 2 + ry ** 2 * x1p ** 2
    co = math.sqrt(max(0.0, num / den)) * (-1 if fa == fs else 1)
    cxp, cyp = co * rx * y1p / ry, -co * ry * x1p / rx
    cx, cy = cp * cxp - sp * cyp + (x1 + x2) / 2, sp * cxp + cp * cyp + (y1 + y2) / 2
    ang = lambda ux, uy, vx, vy: math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
    th1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dth = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not fs and dth > 0:
        dth -= 2 * math.pi
    elif fs and dth < 0:
        dth += 2 * math.pi
    n = max(1, math.ceil(abs(dth) / (math.pi / 2) - 1e-9))
    delta = dth / n
    t = 4 / 3 * math.tan(delta / 4)
    out, a = [], th1
    for _ in range(n):
        c1, s1, c2, s2 = math.cos(a), math.sin(a), math.cos(a + delta), math.sin(a + delta)
        pts = []
        for ux, uy in ((c1 - t * s1, s1 + t * c1), (c2 + t * s2, s2 - t * c2), (c2, s2)):
            pts += [cp * rx * ux - sp * ry * uy + cx, sp * rx * ux + cp * ry * uy + cy]
        out.append(("C", *pts))
        a += delta
    out[-1] = out[-1][:5] + (x2, y2)
    return out

def parse_path(d):
    i, n = 0, len(d)
    segs, cx, cy, sx, sy, pc, pq, cmd = [], 0.0, 0.0, 0.0, 0.0, None, None, None

    def ws():
        nonlocal i
        while i < n and d[i] in " ,\t\r\n":
            i += 1

    def num():
        nonlocal i
        ws()
        m = _NUM.match(d, i)
        if not m:
            raise ValueError(f"路径解析失败: {d[i:i + 16]!r}")
        i = m.end()
        return float(m.group())

    def flag():
        nonlocal i
        ws()
        c = d[i]
        i += 1
        if c not in "01":
            raise ValueError("弧线标志位应为 0/1")
        return c == "1"

    while True:
        ws()
        if i >= n:
            break
        if d[i].isalpha():
            cmd = d[i]
            i += 1
        elif cmd is None:
            raise ValueError("路径必须以命令字母开头")
        rel, C = cmd.islower(), cmd.upper()
        if C == "Z":
            segs.append(("Z",))
            cx, cy, pc, pq = sx, sy, None, None
            continue
        if C == "M":
            x, y = num(), num()
            if rel: x, y = x + cx, y + cy
            segs.append(("M", x, y)); cx, cy, sx, sy, pc, pq = x, y, x, y, None, None
            cmd = "l" if rel else "L"
        elif C == "L":
            x, y = num(), num()
            if rel: x, y = x + cx, y + cy
            segs.append(("L", x, y)); cx, cy, pc, pq = x, y, None, None
        elif C == "H":
            x = num()
            if rel: x += cx
            segs.append(("L", x, cy)); cx, pc, pq = x, None, None
        elif C == "V":
            y = num()
            if rel: y += cy
            segs.append(("L", cx, y)); cy, pc, pq = y, None, None
        elif C in "CS":
            if C == "C":
                x1, y1 = num(), num()
                if rel: x1, y1 = x1 + cx, y1 + cy
            else:
                x1, y1 = (2 * cx - pc[0], 2 * cy - pc[1]) if pc else (cx, cy)
            x2, y2, x, y = num(), num(), num(), num()
            if rel: x2, y2, x, y = x2 + cx, y2 + cy, x + cx, y + cy
            segs.append(("C", x1, y1, x2, y2, x, y)); cx, cy, pc, pq = x, y, (x2, y2), None
        elif C in "QT":
            if C == "Q":
                qx, qy = num(), num()
                if rel: qx, qy = qx + cx, qy + cy
            else:
                qx, qy = (2 * cx - pq[0], 2 * cy - pq[1]) if pq else (cx, cy)
            x, y = num(), num()
            if rel: x, y = x + cx, y + cy
            segs.append(("C", cx + 2 / 3 * (qx - cx), cy + 2 / 3 * (qy - cy), x + 2 / 3 * (qx - x), y + 2 / 3 * (qy - y), x, y))
            cx, cy, pc, pq = x, y, None, (qx, qy)
        elif C == "A":
            rx, ry, rot = num(), num(), num()
            fa, fs = flag(), flag()
            x, y = num(), num()
            if rel: x, y = x + cx, y + cy
            segs += arc_to_cubics(cx, cy, rx, ry, rot, fa, fs, x, y)
            cx, cy, pc, pq = x, y, None, None
        else:
            raise ValueError(f"不支持的路径命令 {cmd!r}")
    return segs

def bbox(segs, steps=10):
    pts, cur = [], (0.0, 0.0)
    for s in segs:
        if s[0] in ("M", "L"):
            cur = (s[1], s[2]); pts.append(cur)
        elif s[0] == "C":
            (x0, y0), (x1, y1, x2, y2, x3, y3) = cur, s[1:]
            for k in range(1, steps + 1):
                t = k / steps; u = 1 - t
                pts.append((u**3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3,
                            u**3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3))
            cur = (x3, y3)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))
