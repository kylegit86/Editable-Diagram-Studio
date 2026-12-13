#!/usr/bin/env python3
"""给"看图估坐标"的模型用的小工具（需要 Pillow）。
  size    IMG                      打印图片宽高（像素）——画布尺寸就用它
  grid    IMG [--step 100]         生成带坐标网格的副本 IMG_grid.png，用它估坐标
  crop    IMG X Y W H [--scale 3]  裁出局部并放大，用来读小字/看细节
  color   IMG X Y [X Y ...]        取点的颜色（3x3 平均），输出 #rrggbb
  compare ORIG RENDER [--out compare.png]   左：原图 / 中：渲染图 / 右：50% 叠加（错位会出现重影）
"""
import argparse, os, sys
from PIL import Image, ImageDraw, ImageFont

def font(sz):
    try:
        return ImageFont.load_default(size=sz)
    except TypeError:
        return ImageFont.load_default()

def cmd_size(a):
    w, h = Image.open(a.img).size
    print(f"{w} {h}")

def cmd_grid(a):
    im = Image.open(a.img).convert("RGBA")
    W, H = im.size
    step = a.step or (100 if max(W, H) <= 1600 else 200)
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    f = font(max(12, step // 7))
    for x in range(0, W, step):
        d.line([(x, 0), (x, H)], fill=(255, 0, 0, 110), width=1)
        d.text((x + 3, 2), str(x), fill=(255, 0, 0, 255), font=f)
        d.text((x + 3, H - 18), str(x), fill=(255, 0, 0, 255), font=f)
    for y in range(0, H, step):
        d.line([(0, y), (W, y)], fill=(0, 0, 255, 110), width=1)
        d.text((3, y + 2), str(y), fill=(0, 0, 255, 255), font=f)
        d.text((W - 40, y + 2), str(y), fill=(0, 0, 255, 255), font=f)
    out = a.out or os.path.splitext(a.img)[0] + "_grid.png"
    Image.alpha_composite(im, ov).convert("RGB").save(out)
    print(f"{out}  (网格间距 {step}px；红线=x，蓝线=y)")

def cmd_crop(a):
    im = Image.open(a.img).convert("RGB").crop((a.x, a.y, a.x + a.w, a.y + a.h))
    im = im.resize((int(a.w * a.scale), int(a.h * a.scale)), Image.LANCZOS)
    out = a.out or os.path.splitext(a.img)[0] + f"_crop_{a.x}_{a.y}.png"
    im.save(out)
    print(out)

def cmd_color(a):
    im = Image.open(a.img).convert("RGB")
    if len(a.xy) % 2:
        sys.exit("color 需要成对的 X Y")
    for i in range(0, len(a.xy), 2):
        x, y = int(a.xy[i]), int(a.xy[i + 1])
        px = [im.getpixel((min(max(x + dx, 0), im.width - 1), min(max(y + dy, 0), im.height - 1))) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
        r, g, b = (sum(p[c] for p in px) // 9 for c in range(3))
        print(f"({x},{y}) -> #{r:02x}{g:02x}{b:02x}")

def cmd_compare(a):
    o = Image.open(a.orig).convert("RGB")
    r = Image.open(a.render).convert("RGB").resize(o.size, Image.LANCZOS)
    blend = Image.blend(o, r, 0.5)
    gap = 12
    canvas = Image.new("RGB", (o.width * 3 + gap * 2, o.height), (200, 200, 200))
    for i, im in enumerate((o, r, blend)):
        canvas.paste(im, (i * (o.width + gap), 0))
    if canvas.width > 3600:
        s = 3600 / canvas.width
        canvas = canvas.resize((3600, int(canvas.height * s)), Image.LANCZOS)
    out = a.out or "compare.png"
    canvas.save(out)
    print(f"{out}  (左=原图 中=渲染 右=叠加)")

p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="cmd", required=True)
s = sub.add_parser("size"); s.add_argument("img"); s.set_defaults(f=cmd_size)
s = sub.add_parser("grid"); s.add_argument("img"); s.add_argument("--step", type=int); s.add_argument("--out"); s.set_defaults(f=cmd_grid)
s = sub.add_parser("crop"); s.add_argument("img"); [s.add_argument(n, type=int) for n in ("x", "y", "w", "h")]
s.add_argument("--scale", type=float, default=3); s.add_argument("--out"); s.set_defaults(f=cmd_crop)
s = sub.add_parser("color"); s.add_argument("img"); s.add_argument("xy", nargs="+"); s.set_defaults(f=cmd_color)
s = sub.add_parser("compare"); s.add_argument("orig"); s.add_argument("render"); s.add_argument("--out"); s.set_defaults(f=cmd_compare)
a = p.parse_args()
a.f(a)
