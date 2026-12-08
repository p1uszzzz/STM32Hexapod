# -*- coding: utf-8 -*-
"""生成《六足机器人逆运动学推导》的 3 张插图（300 dpi，黑白打印友好）。

输出到 docs/figs/：
  ik_fig1_side.png    单腿侧视几何（含 L2、L3、d、φ、β、∠1、∠2）
  ik_fig2_top.png     俯视图（hip = atan2(y, x)）
  ik_fig3_decomp.png  足尖向量分解（L3·cos∠2、L3·sin∠2）
"""

import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIGDIR = os.path.join(ROOT, "docs", "figs")

BLACK = (0, 0, 0)
GRAY = (110, 110, 110)
LGRAY = (165, 165, 165)
RED = (170, 0, 0)
BLUE = (0, 80, 170)
GREEN = (0, 110, 0)


def load_font(size):
    for path in (r"C:\Windows\Fonts\msyh.ttc",
                 r"C:\Windows\Fonts\simhei.ttf",
                 r"C:\Windows\Fonts\simsun.ttc",
                 r"C:\Windows\Fonts\arial.ttf"):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def a360(dx, dy):
    return math.degrees(math.atan2(dy, dx)) % 360.0


def arrow(d, p0, p1, width=3, color=BLACK):
    d.line([p0, p1], fill=color, width=width)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    L, W = 18, 9
    p2 = (p1[0] - L * math.cos(ang) + W * math.sin(ang),
          p1[1] - L * math.sin(ang) - W * math.cos(ang))
    p3 = (p1[0] - L * math.cos(ang) - W * math.sin(ang),
          p1[1] - L * math.sin(ang) + W * math.cos(ang))
    d.polygon([p1, p2, p3], fill=color)


def dot(d, p, r=9, color=BLACK):
    d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=color)


def dashed(d, p0, p1, color=GRAY, width=3, dash=16, gap=12):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L <= 0:
        return
    ux, uy = dx / L, dy / L
    t = 0.0
    while t < L:
        t1 = min(t + dash, L)
        d.line([(p0[0] + ux * t, p0[1] + uy * t), (p0[0] + ux * t1, p0[1] + uy * t1)],
               fill=color, width=width)
        t += dash + gap


def arc(d, center, R, a0, a1, color=BLACK, width=3):
    """屏幕坐标系下的圆弧：0°=右，角度顺时针增大（y 轴向下）。"""
    steps = max(10, int(abs(a1 - a0) / 1.5))
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((center[0] + R * math.cos(a), center[1] + R * math.sin(a)))
    d.line(pts, fill=color, width=width, joint="curve")


def arc_label(d, center, R, a0, a1, text, font, color=BLACK, dr=20):
    am = math.radians((a0 + a1) / 2.0)
    x = center[0] + (R + dr) * math.cos(am)
    y = center[1] + (R + dr) * math.sin(am)
    d.text((x, y), text, font=font, fill=color, anchor="mm")


def draw_fig_side():
    S = 6.0
    img = Image.new("RGB", (1700, 1150), "white")
    d = ImageDraw.Draw(img)
    f = load_font(36)
    fs = load_font(31)
    fang = load_font(34)

    O = (430, 430)
    L2, L3 = 57.9, 110.0
    a1 = math.radians(74.0)
    a2 = math.radians(72.0)

    def P(u, r):
        return (O[0] + r * S, O[1] - u * S)

    K = P(L2 * math.cos(a1), L2 * math.sin(a1))
    Px = P(L2 * math.cos(a1) + L3 * math.cos(a1 + a2),
           L2 * math.sin(a1) + L3 * math.sin(a1 + a2))

    # 坐标轴
    arrow(d, O, (O[0], 105), width=3)
    arrow(d, O, (1615, O[1]), width=3)
    d.text((O[0] + 18, 108), "u（中性姿态轴）", font=fs, fill=BLACK, anchor="lt")
    d.text((1620, O[1] + 26), "r（径向外）", font=fs, fill=BLACK, anchor="rt")

    # 杆 + 视线 + 延长线
    d.line([O, K], fill=BLACK, width=10)
    d.line([K, Px], fill=BLACK, width=10)
    dashed(d, O, Px, color=GRAY, width=3)
    ext = (K[0] + (K[0] - O[0]) * 1.0, K[1] + (K[1] - O[1]) * 1.0)
    dashed(d, K, ext, color=LGRAY, width=3, dash=14, gap=10)

    angOK = a360(K[0] - O[0], K[1] - O[1])
    angOP = a360(Px[0] - O[0], Px[1] - O[1])
    angKP = a360(Px[0] - K[0], Px[1] - K[1])

    # 角弧与标注
    arc(d, O, 118, 270, angOK, color=BLACK, width=4)
    d.text((O[0] + 54, O[1] - 74), "∠1", font=fang, fill=BLACK, anchor="mm")
    arc(d, O, 180, 270, angOP + 360, color=RED, width=3)
    d.text((O[0] + 190, O[1] - 100), "φ", font=fang, fill=RED, anchor="mm")

    arc(d, O, 286, angOK, angOP + 360, color=BLUE, width=4)
    d.text((O[0] + 238, O[1] + 40), "β", font=fang, color=BLUE, anchor="mm")

    arc(d, K, 100, angOK, angKP + 360, color=BLACK, width=4)
    d.text((K[0] + 112, K[1] + 20), "∠2", font=fang, fill=BLACK, anchor="mm")

    # 点
    dot(d, O)
    dot(d, K)
    dot(d, Px)
    d.text((O[0] - 26, O[1] + 20), "O 股", font=f, fill=BLACK, anchor="rt")
    d.text((K[0] + 16, K[1] - 52), "K 膝", font=f, fill=BLACK, anchor="lt")
    d.text((Px[0] + 20, Px[1] + 6), "P 足尖", font=f, fill=BLACK, anchor="lm")

    # 杆长 / 视线标注
    angOK_rad = math.radians(angOK)
    nx, ny = math.sin(angOK_rad), -math.cos(angOK_rad)   # 指向左上（屏幕）
    mid = ((O[0] + K[0]) / 2.0, (O[1] + K[1]) / 2.0)
    d.text((mid[0] + nx * 150, mid[1] + ny * 150), "L2 = 57.9", font=fs, fill=BLACK, anchor="mm")

    angKP_rad = math.radians(angKP)
    nx2, ny2 = math.sin(angKP_rad), -math.cos(angKP_rad)
    mid2 = ((K[0] + Px[0]) / 2.0, (K[1] + Px[1]) / 2.0)
    d.text((mid2[0] + nx2 * 78, mid2[1] + ny2 * 78), "L3 = 110.0", font=fs, fill=BLACK, anchor="mm")

    angOP_rad = math.radians(angOP)
    nx3, ny3 = math.sin(angOP_rad), -math.cos(angOP_rad)
    mid3 = ((O[0] + Px[0]) / 2.0, (O[1] + Px[1]) / 2.0)
    d.text((mid3[0] + nx3 * 44, mid3[1] + ny3 * 44), "d", font=fs, fill=GRAY, anchor="mm")

    path = os.path.join(FIGDIR, "ik_fig1_side.png")
    img.save(path, dpi=(300, 300))
    return path


def draw_fig_top():
    img = Image.new("RGB", (1400, 1080), "white")
    d = ImageDraw.Draw(img)
    f = load_font(33)
    fs = load_font(29)
    fb = load_font(35)

    O = (560, 640)
    S = 3.2

    arrow(d, O, (O[0] + 610, O[1]), width=3)
    arrow(d, O, (O[0], O[1] - 490), width=3)
    d.text((O[0] + 620, O[1] + 18), "x（前）", font=fs, fill=BLACK, anchor="lt")
    d.text((O[0] + 14, O[1] - 512), "y（左）", font=fs, fill=BLACK, anchor="lt")

    legs = [
        (100, 0, "hip = 0°", (18, 34)),
        (0, 100, "hip = 90°", (20, 8)),
        (0, -100, "hip = −90°", (22, 8)),
        (85, 85, "hip = 45°", (26, -14)),
    ]
    for x, y, label, off in legs:
        p = (O[0] + x * S, O[1] - y * S)
        dashed(d, O, p, color=LGRAY, width=3)
        dot(d, p, r=8)
        d.text((p[0] + off[0], p[1] + off[1]), label, font=fs, fill=(60, 60, 60), anchor="lm")

    # 45° 角弧（屏幕 315° → 360°）
    arc(d, O, 150, 315, 360, color=BLACK, width=3)
    d.text((O[0] + 123, O[1] - 75), "45°", font=fs, fill=BLACK, anchor="mm")

    dot(d, O, r=10)
    d.text((O[0] - 28, O[1] + 36), "O（该腿股关节转轴 = 坐标原点）", font=f, fill=BLACK, anchor="rt")
    d.text((O[0] + 300, O[1] - 470), "θ = atan2(y, x)", font=fb, fill=BLACK, anchor="lt")
    d.text((O[0] + 300, O[1] - 410), "逆时针为正", font=fs, fill=(60, 60, 60), anchor="lt")

    path = os.path.join(FIGDIR, "ik_fig2_top.png")
    img.save(path, dpi=(300, 300))
    return path


def draw_fig_decomp():
    S = 5.2
    img = Image.new("RGB", (1650, 1300), "white")
    d = ImageDraw.Draw(img)
    f = load_font(35)
    fs = load_font(30)
    fang = load_font(32)

    O = (380, 690)
    L2, L3 = 57.9, 110.0
    a1 = math.radians(74.0)
    a2 = math.radians(72.0)

    def P(u, r):
        return (O[0] + r * S, O[1] - u * S)

    K = P(L2 * math.cos(a1), L2 * math.sin(a1))
    Px = P(L2 * math.cos(a1) + L3 * math.cos(a1 + a2),
           L2 * math.sin(a1) + L3 * math.sin(a1 + a2))

    d.line([O, K], fill=BLACK, width=10)
    d.line([K, Px], fill=BLACK, width=10)
    dashed(d, O, Px, color=GRAY, width=3)

    angOK = a360(K[0] - O[0], K[1] - O[1])
    angOP = a360(Px[0] - O[0], Px[1] - O[1])
    angKP = a360(Px[0] - K[0], Px[1] - K[1])

    # 股连杆延长线（x′）
    ext = (K[0] + (K[0] - O[0]) * 0.95, K[1] + (K[1] - O[1]) * 0.95)
    dashed(d, K, ext, color=LGRAY, width=3, dash=14, gap=10)
    d.text((ext[0] + 10, ext[1] - 26), "x′（沿股连杆）", font=fs, fill=GRAY, anchor="lt")

    # 分解点：从 K 沿股连杆方向走 L3·cos∠2
    ux = (K[0] - O[0]) / math.hypot(K[0] - O[0], K[1] - O[1])
    uy = (K[1] - O[1]) / math.hypot(K[0] - O[0], K[1] - O[1])
    along = L3 * math.cos(a2) * S
    foot = (K[0] + ux * along, K[1] + uy * along)
    d.line([K, foot], fill=GREEN, width=6)
    d.line([foot, Px], fill=GREEN, width=6)
    dot(d, foot, r=7, color=GREEN)

    mid_along = ((K[0] + foot[0]) / 2.0, (K[1] + foot[1]) / 2.0)
    d.text((mid_along[0] + 92, mid_along[1] - 62), "L3·cos∠2", font=fs, fill=GREEN, anchor="mb")
    mid_perp = ((foot[0] + Px[0]) / 2.0, (foot[1] + Px[1]) / 2.0)
    d.text((mid_perp[0] + 26, mid_perp[1]), "L3·sin∠2", font=fs, fill=GREEN, anchor="lm")

    arc(d, O, 235, angOK, angOP + 360, color=BLUE, width=4)
    d.text((O[0] + 148, O[1] + 26), "β", font=fang, color=BLUE, anchor="mm")

    dot(d, O)
    dot(d, K)
    dot(d, Px)
    d.text((O[0] - 24, O[1] + 22), "O 股", font=f, fill=BLACK, anchor="rt")
    d.text((K[0] - 40, K[1] - 58), "K 膝", font=f, fill=BLACK, anchor="lb")
    d.text((Px[0] + 22, Px[1] - 4), "P 足尖", font=f, fill=BLACK, anchor="lm")

    angOK_rad = math.radians(angOK)
    nx, ny = math.sin(angOK_rad), -math.cos(angOK_rad)
    mid = ((O[0] + K[0]) / 2.0, (O[1] + K[1]) / 2.0)
    d.text((mid[0] + nx * 62, mid[1] + ny * 62), "L2 = 57.9", font=fs, fill=BLACK, anchor="mm")

    path = os.path.join(FIGDIR, "ik_fig3_decomp.png")
    img.save(path, dpi=(300, 300))
    return path


def trim_white(path, pad=36):
    """裁掉四周白边，让图形在文档里按内容大小排版（打印更清晰）。"""
    img = Image.open(path).convert("RGB")
    gray = img.convert("L")
    # 找出非白像素的外接框
    bbox = gray.point(lambda v: 255 if v < 250 else 0).getbbox()
    if not bbox:
        return
    x0, y0, x1, y1 = bbox
    x0 = max(0, x0 - pad)
    y0 = max(0, y0 - pad)
    x1 = min(img.width, x1 + pad)
    y1 = min(img.height, y1 + pad)
    img.crop((x0, y0, x1, y1)).save(path, dpi=(300, 300))


def main():
    os.makedirs(FIGDIR, exist_ok=True)
    for fn in (draw_fig_side, draw_fig_top, draw_fig_decomp):
        p = fn()
        trim_white(p)
        with Image.open(p) as im:
            print(fn.__name__, "->", p, os.path.getsize(p), "bytes", im.size)


if __name__ == "__main__":
    main()
