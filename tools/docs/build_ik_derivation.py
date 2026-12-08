# -*- coding: utf-8 -*-
"""
生成《六足机器人逆运动学推导》打印版：
  1) 用 Pillow 画 3 张几何图 -> docs/figs/*.png
  2) 用 python-docx 排 A4 文档 -> docs/逆运动学推导-打印版.docx
  3) 同时导出 Markdown 源 -> docs/逆运动学推导.md

运行（bundled python）：
  python tools/docs/build_ik_derivation.py
"""

import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIGDIR = os.path.join(ROOT, "docs", "figs")
DOCX = os.path.join(ROOT, "docs", "逆运动学推导-打印版.docx")
MD = os.path.join(ROOT, "docs", "逆运动学推导.md")

SONG = "宋体"
HEI = "黑体"
KAI = "楷体"
MONO = "Consolas"


# =============================================================================
# 1. 插图
# =============================================================================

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


def arrow(d, p0, p1, width=3, color=(0, 0, 0)):
    d.line([p0, p1], fill=color, width=width)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    L, W = 16, 8
    p2 = (p1[0] - L * math.cos(ang) + W * math.sin(ang),
          p1[1] - L * math.sin(ang) - W * math.cos(ang))
    p3 = (p1[0] - L * math.cos(ang) - W * math.sin(ang),
          p1[1] - L * math.sin(ang) + W * math.cos(ang))
    d.polygon([p1, p2, p3], fill=color)


def dot(d, p, r=9, color=(0, 0, 0)):
    d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=color)


def draw_fig_side():
    """图 1-1：单腿侧视（u 向上、r 向右），标出 L2、L3、d、phi、beta、∠1、∠2。"""
    S = 5.6
    W, H = 1700, 1180
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f = load_font(34)
    fs = load_font(30)
    fang = load_font(32)

    O = (470, 470)
    L2, L3 = 57.9, 110.0
    a1 = math.radians(74.0)          # 股关节角（从 +u 转向 +r）
    a2 = math.radians(72.0)          # 膝关节弯折角

    def P(u, r):
        return (O[0] + r * S, O[1] - u * S)

    K = P(L2 * math.cos(a1), L2 * math.sin(a1))
    Px = P(L2 * math.cos(a1) + L3 * math.cos(a1 + a2),
           L2 * math.sin(a1) + L3 * math.sin(a1 + a2))

    # 坐标轴
    arrow(d, (O[0], O[1]), (O[0], 90), width=3)
    arrow(d, (O[0], O[1]), (1600, O[1]), width=3)
    d.text((O[0] + 14, 96), "u（中性姿态轴）", font=fs, fill=(0, 0, 0))
    d.text((1520, O[1] + 16), "r（径向外）", font=fs, fill=(0, 0, 0))

    # 杆
    d.line([O, K], fill=(0, 0, 0), width=9)
    d.line([K, Px], fill=(0, 0, 0), width=9)
    # 视线 d
    for k in range(0, 100, 2):
        t0, t1 = k / 100.0, min(k / 100.0 + 0.01, 1.0)
        a = (O[0] + (Px[0] - O[0]) * t0, O[1] + (Px[1] - O[1]) * t0)
        b = (O[0] + (Px[0] - O[0]) * t1, O[1] + (Px[1] - O[1]) * t1)
        d.line([a, b], fill=(90, 90, 90), width=3)
    # 股连杆延长线（用来标 ∠2）
    ext = (K[0] + (K[0] - O[0]) * 0.55, K[1] + (K[1] - O[1]) * 0.55)
    for k in range(0, 100, 2):
        t0, t1 = k / 100.0, min(k / 100.0 + 0.01, 1.0)
        a = (K[0] + (ext[0] - K[0]) * t0, K[1] + (ext[1] - K[1]) * t0)
        b = (K[0] + (ext[0] - K[0]) * t1, K[1] + (ext[1] - K[1]) * t1)
        d.line([a, b], fill=(130, 130, 130), width=2)

    # 角度弧
    def scr_ang(p):
        return math.degrees(math.atan2(p[1] - O[1], p[0] - O[0]))

    angOK = scr_ang(K)
    angOP = scr_ang(Px)
    # ∠1：+u(270°) -> OK
    d.arc([O[0] - 120, O[1] - 120, O[0] + 120, O[1] + 120], 270, angOK, fill=(0, 0, 0), width=3)
    t = math.radians((270 + angOK) / 2.0)
    d.text((O[0] + 135 * math.cos(t) + 6, O[1] + 135 * math.sin(t) - 16), "∠1", font=fang, fill=(0, 0, 0))
    # phi：+u(270°) -> OP
    d.arc([O[0] - 210, O[1] - 210, O[0] + 210, O[1] + 210], 270, angOP, fill=(200, 0, 0), width=3)
    t = math.radians((270 + angOP) / 2.0 + 10)
    d.text((O[0] + 226 * math.cos(t), O[1] + 226 * math.sin(t)), "φ", font=fang, fill=(200, 0, 0))
    # beta：OK -> OP
    d.arc([O[0] - 300, O[1] - 300, O[0] + 300, O[1] + 300], angOK, angOP, fill=(0, 90, 180), width=3)
    t = math.radians((angOK + angOP) / 2.0)
    d.text((O[0] + 316 * math.cos(t), O[1] + 316 * math.sin(t) - 12), "β", font=fang, fill=(0, 90, 180))

    # ∠2：K 点，延长线方向 -> KP
    angExt = math.degrees(math.atan2(ext[1] - K[1], ext[0] - K[0]))
    angKP = math.degrees(math.atan2(Px[1] - K[1], Px[0] - K[0]))
    R = 105
    d.arc([K[0] - R, K[1] - R, K[0] + R, K[1] + R], angExt, angKP, fill=(0, 0, 0), width=3)
    t = math.radians((angExt + angKP) / 2.0)
    d.text((K[0] + (R + 26) * math.cos(t), K[1] + (R + 26) * math.sin(t) - 12), "∠2", font=fang, fill=(0, 0, 0))

    # 点与标注
    dot(d, O)
    dot(d, K)
    dot(d, Px)
    d.text((O[0] - 78, O[1] - 58), "O 股", font=f, fill=(0, 0, 0))
    d.text((K[0] - 5, K[1] - 66), "K 膝", font=f, fill=(0, 0, 0))
    d.text((Px[0] + 16, Px[1] - 20), "P 足尖", font=f, fill=(0, 0, 0))

    # 杆长标注
    mid = ((O[0] + K[0]) / 2.0 - 130, (O[1] + K[1]) / 2.0 - 20)
    d.text(mid, "L2 = 57.9", font=fs, fill=(0, 0, 0))
    mid2 = ((K[0] + Px[0]) / 2.0 + 26, (K[1] + Px[1]) / 2.0 - 25)
    d.text(mid2, "L3 = 110.0", font=fs, fill=(0, 0, 0))
    d.text(((O[0] + Px[0]) / 2.0 + 24, (O[1] + Px[1]) / 2.0 + 4), "d", font=fs, fill=(90, 90, 90))

    path = os.path.join(FIGDIR, "ik_fig1_side.png")
    img.save(path, dpi=(300, 300))
    return path


def draw_fig_top():
    """图 3-1：俯视图（x 前、y 左），hip = atan2(y, x)。"""
    W, H = 1400, 1000
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f = load_font(32)
    fs = load_font(28)

    O = (560, 620)
    S = 3.2
    arrow(d, (O[0], O[1]), (O[0] + 620, O[1]), width=3)
    arrow(d, (O[0], O[1]), (O[0], O[1] - 480), width=3)
    d.text((O[0] + 590, O[1] + 14), "x（前）", font=fs, fill=(0, 0, 0))
    d.text((O[0] + 12, O[1] - 500), "y（左）", font=fs, fill=(0, 0, 0))

    legs = [
        (100, 0, "hip = 0°"),
        (0, 100, "hip = 90°"),
        (0, -100, "hip = −90°"),
        (85, 85, "hip = 45°"),
    ]
    for x, y, label in legs:
        p = (O[0] + x * S, O[1] - y * S)
        d.line([O, p], fill=(150, 150, 150), width=3)
        dot(d, p, r=8)
        off = (14, -34) if y >= 0 else (14, 10)
        d.text((p[0] + off[0], p[1] + off[1]), label, font=fs, fill=(60, 60, 60))

    # 45° 的角弧
    d.arc([O[0] - 150, O[1] - 150, O[0] + 150, O[1] + 150], 270, 0, fill=(0, 0, 0), width=3) if False else None
    d.text((O[0] - 40, O[1] + 20), "O（该腿股关节 = 原点）", font=f, fill=(0, 0, 0))
    d.text((O[0] + 170, O[1] - 120), "逆时针为正", font=fs, fill=(0, 0, 0))
    d.text((O[0] + 470, O[1] - 200), "θ = atan2(y, x)", font=load_font(34), fill=(0, 0, 0))

    dot(d, O, r=10)
    path = os.path.join(FIGDIR, "ik_fig2_top.png")
    img.save(path, dpi=(300, 300))
    return path


def draw_fig_decomp():
    """图 3-2：把 OP 拆成 OK + KP；股连杆方向为 x'，标出 L3cos∠2 与 L3sin∠2。"""
    S = 5.6
    W, H = 1700, 1050
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f = load_font(32)
    fs = load_font(28)
    fang = load_font(30)

    O = (430, 700)
    L2, L3 = 57.9, 110.0
    a1 = math.radians(74.0)
    a2 = math.radians(72.0)

    def P(u, r):
        return (O[0] + r * S, O[1] - u * S)

    K = P(L2 * math.cos(a1), L2 * math.sin(a1))
    Px = P(L2 * math.cos(a1) + L3 * math.cos(a1 + a2),
           L2 * math.sin(a1) + L3 * math.sin(a1 + a2))

    d.line([O, K], fill=(0, 0, 0), width=9)
    d.line([K, Px], fill=(0, 0, 0), width=9)
    for k in range(0, 100, 2):
        t0, t1 = k / 100.0, min(k / 100.0 + 0.01, 1.0)
        a = (O[0] + (Px[0] - O[0]) * t0, O[1] + (Px[1] - O[1]) * t0)
        b = (O[0] + (Px[0] - O[0]) * t1, O[1] + (Px[1] - O[1]) * t1)
        d.line([a, b], fill=(90, 90, 90), width=3)

    # 股连杆延长线（x' 轴）
    ext = (K[0] + (K[0] - O[0]) * 1.15, K[1] + (K[1] - O[1]) * 1.15)
    for k in range(0, 100, 2):
        t0, t1 = k / 100.0, min(k / 100.0 + 0.01, 1.0)
        a = (K[0] + (ext[0] - K[0]) * t0, K[1] + (ext[1] - K[1]) * t0)
        b = (K[0] + (ext[0] - K[0]) * t1, K[1] + (ext[1] - K[1]) * t1)
        d.line([a, b], fill=(150, 150, 150), width=3)
    d.text((ext[0] - 60, ext[1] + 16), "x′（沿股连杆）", font=fs, fill=(120, 120, 120))

    # 分解：沿 x' 的 L3cos∠2，垂直的 L3sin∠2
    foot = (K[0] + L3 * math.cos(a2) * S * math.cos(a1), K[1] - L3 * math.cos(a2) * S * math.sin(a1))
    for k in range(0, 100, 2):
        t0, t1 = k / 100.0, min(k / 100.0 + 0.01, 1.0)
        a = (K[0] + (foot[0] - K[0]) * t0, K[1] + (foot[1] - K[1]) * t0)
        b = (K[0] + (foot[0] - K[0]) * t1, K[1] + (foot[1] - K[1]) * t1)
        d.line([a, b], fill=(0, 120, 0), width=4)
    for k in range(0, 100, 2):
        t0, t1 = k / 100.0, min(k / 100.0 + 0.01, 1.0)
        a = (foot[0] + (Px[0] - foot[0]) * t0, foot[1] + (Px[1] - foot[1]) * t0)
        b = (foot[0] + (Px[0] - foot[0]) * t1, foot[1] + (Px[1] - foot[1]) * t1)
        d.line([a, b], fill=(0, 120, 0), width=4)

    d.text(((K[0] + foot[0]) / 2.0 - 110, (K[1] + foot[1]) / 2.0 + 22), "L3·cos∠2", font=fs, fill=(0, 120, 0))
    d.text((foot[0] + 12, (foot[1] + Px[1]) / 2.0 - 16), "L3·sin∠2", font=fs, fill=(0, 120, 0))

    # beta 角
    angOK = math.degrees(math.atan2(K[1] - O[1], K[0] - O[0]))
    angOP = math.degrees(math.atan2(Px[1] - O[1], Px[0] - O[0]))
    d.arc([O[0] - 250, O[1] - 250, O[0] + 250, O[1] + 250], angOK, angOP, fill=(0, 90, 180), width=3)
    t = math.radians((angOK + angOP) / 2.0)
    d.text((O[0] + 266 * math.cos(t), O[1] + 266 * math.sin(t) - 12), "β", font=fang, fill=(0, 90, 180))

    dot(d, O)
    dot(d, K)
    dot(d, Px)
    d.text((O[0] - 78, O[1] + 16), "O 股", font=f, fill=(0, 0, 0))
    d.text((K[0] - 100, K[1] - 52), "K 膝", font=f, fill=(0, 0, 0))
    d.text((Px[0] + 16, Px[1] + 4), "P 足尖", font=f, fill=(0, 0, 0))
    d.text(((O[0] + K[0]) / 2.0 - 140, (O[1] + K[1]) / 2.0 - 10), "L2", font=fs, fill=(0, 0, 0))

    path = os.path.join(FIGDIR, "ik_fig3_decomp.png")
    img.save(path, dpi=(300, 300))
    return path


# =============================================================================
# 2. 文档构件
# =============================================================================

def set_run_font(run, name=SONG, size=10.5, bold=False, color=None, italic=False):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = RGBColor(*color)
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), name)
    rFonts.set(qn("w:hAnsi"), name)
    rFonts.set(qn("w:ascii"), name)


def shade(paragraph, fill="F2F2F2"):
    pPr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pPr.append(shd)


def shade_cell(cell, fill="EDEDED"):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def left_bar(paragraph, color="808080"):
    pPr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), "18")
    left.set(qn("w:space"), "8")
    left.set(qn("w:color"), color)
    pbdr.append(left)
    pPr.append(pbdr)


def add_page_field(paragraph):
    run = paragraph.add_run()
    f1 = OxmlElement("w:fldChar")
    f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = "PAGE"
    f2 = OxmlElement("w:fldChar")
    f2.set(qn("w:fldCharType"), "end")
    run._r.append(f1)
    run._r.append(it)
    run._r.append(f2)
    set_run_font(run, SONG, 9, color=(110, 110, 110))


class Builder:
    def __init__(self, doc):
        self.doc = doc
        self.md = []
        self.table_count = 0
        self.fig_count = 0

    # ---------- 结构 ----------
    def title(self, text, sub=None):
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(90)
        p.paragraph_format.space_after = Pt(10)
        r = p.add_run(text)
        set_run_font(r, HEI, 26, bold=True)
        if sub:
            p2 = self.doc.add_paragraph()
            p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p2.paragraph_format.space_after = Pt(6)
            r2 = p2.add_run(sub)
            set_run_font(r2, HEI, 14)
        self.md.append("# " + text + "\n")
        if sub:
            self.md.append("### " + sub + "\n")

    def h1(self, text, page_break=True):
        p = self.doc.add_paragraph(style="Heading 1")
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(8)
        if page_break:
            # 用“段前分页”代替插入空段落，避免多出一张空白页
            p.paragraph_format.page_break_before = True
        r = p.add_run(text)
        set_run_font(r, HEI, 17, bold=True, color=(0, 0, 0))
        self.md.append("\n# " + text + "\n")

    def h2(self, text):
        p = self.doc.add_paragraph(style="Heading 2")
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(text)
        set_run_font(r, HEI, 12.5, bold=True, color=(0, 0, 0))
        self.md.append("\n## " + text + "\n")

    def p(self, text, indent=True, size=10.5, after=3):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.line_spacing = 1.32
        pf.space_after = Pt(after)
        pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        if indent:
            pf.first_line_indent = Pt(size * 2)
        r = p.add_run(text)
        set_run_font(r, SONG, size)
        self.md.append(text + "\n")

    def lead(self, text):
        """段首加粗的小标题 + 正文"""
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.line_spacing = 1.32
        pf.space_after = Pt(3)
        pf.first_line_indent = Pt(21)
        pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        r = p.add_run(text)
        set_run_font(r, SONG, 10.5)
        self.md.append(text + "\n")

    def formula(self, text, size=10, fill="F2F2F2"):
        lines = text.split("\n")
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(0.5)
        pf.right_indent = Cm(0.5)
        pf.space_before = Pt(3)
        pf.space_after = Pt(3)
        pf.line_spacing = 1.25
        pf.keep_together = True
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        shade(p, fill)
        for i, ln in enumerate(lines):
            r = p.add_run(ln)
            set_run_font(r, MONO, size)
            if i < len(lines) - 1:
                r.add_break()
        self.md.append("```\n" + text + "\n```\n")

    def note(self, text):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(0.6)
        pf.space_before = Pt(2)
        pf.space_after = Pt(4)
        pf.line_spacing = 1.25
        left_bar(p, "9A9A9A")
        r = p.add_run(text)
        set_run_font(r, KAI, 9.5, color=(70, 70, 70))
        self.md.append("> " + text + "\n")

    def callout(self, title, text):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(0.4)
        pf.right_indent = Cm(0.4)
        pf.space_before = Pt(4)
        pf.space_after = Pt(4)
        pf.line_spacing = 1.3
        shade(p, "EAEAEA")
        r1 = p.add_run(title + "  ")
        set_run_font(r1, HEI, 10.5, bold=True)
        r2 = p.add_run(text)
        set_run_font(r2, SONG, 10.5)
        self.md.append("> **%s** %s\n" % (title, text))

    def bullets(self, items, size=10.5):
        for it in items:
            p = self.doc.add_paragraph()
            pf = p.paragraph_format
            pf.left_indent = Cm(0.9)
            pf.first_line_indent = Cm(-0.45)
            pf.line_spacing = 1.3
            pf.space_after = Pt(2)
            r = p.add_run("• " + it)
            set_run_font(r, SONG, size)
            self.md.append("- " + it + "\n")

    def numbered(self, items, size=10.5):
        for i, it in enumerate(items, 1):
            p = self.doc.add_paragraph()
            pf = p.paragraph_format
            pf.left_indent = Cm(1.0)
            pf.first_line_indent = Cm(-0.55)
            pf.line_spacing = 1.3
            pf.space_after = Pt(2)
            r = p.add_run("%d. %s" % (i, it))
            set_run_font(r, SONG, size)
            self.md.append("%d. %s\n" % (i, it))

    def table(self, header, rows, widths, size=9, header_fill="E6E6E6"):
        self.table_count += 1
        t = self.doc.add_table(rows=1, cols=len(header))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        hdr = t.rows[0].cells
        for i, h in enumerate(header):
            hdr[i].text = ""
            pa = hdr[i].paragraphs[0]
            pa.alignment = WD_ALIGN_PARAGRAPH.CENTER
            pa.paragraph_format.space_after = Pt(1)
            pa.paragraph_format.space_before = Pt(1)
            r = pa.add_run(h)
            set_run_font(r, HEI, size, bold=True)
            shade_cell(hdr[i], header_fill)
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = ""
                pa = cells[i].paragraphs[0]
                pa.alignment = WD_ALIGN_PARAGRAPH.CENTER if i > 0 else WD_ALIGN_PARAGRAPH.LEFT
                pa.paragraph_format.space_after = Pt(1)
                pa.paragraph_format.space_before = Pt(1)
                r = pa.add_run(v)
                set_run_font(r, SONG, size)
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
            # 行内不允许跨页断开（否则会出现被切成两半的行）
            trPr = row._tr.get_or_add_trPr()
            cant = OxmlElement("w:cantSplit")
            trPr.append(cant)
            # 表头行在跨页时重复
            if row._tr is t.rows[0]._tr:
                th = OxmlElement("w:tblHeader")
                trPr.append(th)
        for i, w in enumerate(widths):
            t.columns[i].width = Cm(w)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)
        self.md.append("| " + " | ".join(header) + " |\n")
        self.md.append("|" + "---|" * len(header) + "\n")
        for row in rows:
            self.md.append("| " + " | ".join(row) + " |\n")
        self.md.append("\n")

    def figure(self, path, caption, width=13.0):
        self.fig_count += 1
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(path, width=Cm(width))
        c = self.doc.add_paragraph()
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.paragraph_format.space_after = Pt(8)
        r = c.add_run(caption)
        set_run_font(r, SONG, 9, color=(80, 80, 80))
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        self.md.append("![%s](%s)\n" % (caption, rel))

    def space(self, pt=4):
        p = self.doc.add_paragraph()
        p.paragraph_format.space_after = Pt(pt)
        p.paragraph_format.space_before = Pt(0)
        r = p.add_run("")
        set_run_font(r, SONG, 6)


# =============================================================================
# 3. 内容
# =============================================================================

def build_content(B):
    # ---------------- 封面 ----------------
    B.title("六足机器人的逆运动学推导", "从脚尖坐标到三个舵机角度")
    p = B.doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("—— 一份可以用高中数学读懂的推导 ——")
    set_run_font(r, KAI, 12, color=(70, 70, 70))
    B.space(24)
    B.table(
        ["项目", "内容"],
        [["适用对象", "高一学生、第一次接触逆运动学的同学"],
         ["配套工程", "STM32Hexapod 固件（Core/Src/leg_ik.c、Core/Src/gait.c）"],
         ["教材参照", "人教 A 版《数学》必修第一册、必修第二册"],
         ["数学工具", "三角函数定义、诱导公式、余弦定理、平面向量"],
         ["篇幅", "约 16 页（A4 单面）；推导主线约 40 分钟"],
         ["版本", "2026-11-29"]],
        [3.2, 11.6], size=9.5)
    B.callout("怎么读：", "先读第 1 章、第 3 章（推导主线）；第 2 章当工具书，卡住时回来查；"
                        "第 5 章的三道算例请拿笔跟着算一遍——算完就真正懂了。")

    # ---------------- 第 0 章 ----------------
    B.h1("第 0 章  阅读指南与符号")
    B.h2("0.1 三种标记")
    B.bullets([
        "★ 教材内的知识点，必须掌握（第 2 章逐条标了教材位置）。",
        "☆ 教材外的记法（反三角函数、atan2 等），会用就行，不必推导。",
        "※ 容易出错的地方，请重点看。",
    ])
    B.h2("0.2 符号表（本册与代码通用）")
    B.table(
        ["符号", "读法", "含义", "单位"],
        [["x", "—", "足端前后位置，向前为正", "mm"],
         ["y", "—", "足端左右位置，向左为正", "mm"],
         ["z", "—", "足端上下位置，向上为正（足在身体下方，通常为负）", "mm"],
         ["r", "—", "足端到髋轴的水平距离，r = √(x²+y²)", "mm"],
         ["u", "—", "足端沿中性姿态轴的分量（腿朝上装时 u = z）", "mm"],
         ["d", "—", "髋关节到足端的直线距离", "mm"],
         ["L2", "L-二", "股连杆长度，实测 57.9", "mm"],
         ["L3", "L-三", "胫连杆长度，实测 110.0", "mm"],
         ["∠1", "角一", "股关节角：股连杆与中性姿态轴的夹角", "弧度"],
         ["∠2", "角二", "膝关节角：胫连杆与股连杆延长线的夹角（弯折角）", "弧度"],
         ["φ", "fai", "视线角：中性姿态轴与视线 OP 的夹角", "弧度"],
         ["β", "beita", "视线 OP 与股连杆的夹角", "弧度"],
         ["atan2", "—", "由坐标求方向角（教材外）", "弧度"],
         ["acos", "—", "由余弦值求角（教材外）", "弧度"]],
        [2.0, 2.2, 9.4, 1.6], size=9)
    B.note("※ 代码里角度一律用弧度（180° = π 弧度）。本册讲原理时用度（°），"
           "只在第 4 章对照代码时才提到弧度换算 rad × 57.29578 = 度。")

    # ---------------- 第 1 章 ----------------
    B.h1("第 1 章  问题：脚尖要在某处，舵机该转多少")
    B.h2("1.1 正运动学与逆运动学")
    B.p("如果三个关节角都已知，要问脚尖在哪里，这叫正运动学：把每一段连杆看成一个向量，"
        "首尾相加就能得到脚尖坐标，代入即得。这是第 3 章最后一步要用到的向量加法。")
    B.p("反过来，已知脚尖应该落在哪里，要问三个关节各转多少，这叫逆运动学"
        "（Inverse Kinematics，本册简称 IK）。倒着解，难度大得多，也正是本册的主题。")
    B.p("机器人走路时，上层程序（步态）给出的永远是“脚尖该落在哪里”，而舵机只认角度。"
        "中间这座桥就是 IK：它把“位置”翻译成“角度”。")
    B.h2("1.2 为什么是“1 + 2”")
    B.p("一条腿有三个舵机，它们不是随便装的，而是分工明确：")
    B.table(
        ["关节", "转轴方向", "决定什么", "自由度"],
        [["髋", "竖直轴", "腿朝哪个方向伸出去（前 / 侧 / 后）", "水平面内 1 个角"],
         ["股", "水平轴", "股连杆在竖直面内抬高或落下", "竖直面内第 1 个角"],
         ["膝", "水平轴", "胫连杆在竖直面内弯折", "竖直面内第 2 个角"]],
        [2.2, 3.4, 7.6, 3.6])
    B.p("于是问题被拆成两层：先在水平面上确定腿的方向（1 个角），再在竖直平面内解一个"
        "“两节杆”的位置（2 个角）。这就是标题里的“1 + 2”。")
    B.callout("关键：", "竖直面内的腿只有两节（股连杆 L2、胫连杆 L3），所以它是一个"
                       "“两自由度平面机械臂”。本册推导的核心，就是解这个平面问题。")

    B.h2("1.3 三条实测事实（决定了公式长什么样）")
    B.p("公式不是凭空写的。下面三条是这个机器人实测出来的，与你手里的实物一一对应：")
    B.numbered([
        "18 个舵机都转到 90° 时，整条腿竖直向上（朝向天花板），并且股连杆与胫连杆共线。"
        "这条“竖直向上、两杆共线”的方向叫中性姿态轴。",
        "股连杆（股关节转轴 → 膝关节转轴）实测 57.9 mm；胫连杆（膝关节转轴 → 足尖）实测 110.0 mm。"
        "髋座还有 22.3 mm 的水平偏移，但它只影响“腿装在哪”，不参与竖直面内的解算。",
        "两个平面关节的机械行程都是 ±90°：∠1 ∈ [−90°, 90°]，∠2 ∈ [−90°, 90°]。",
    ])
    B.note("※ 第 1 条最容易搞反。如果上电发现“90° 时腿朝下”，说明装配方向反了——"
           "代码里 LEG_IK_NEUTRAL_UP 这个开关就是干这个的（1 = 朝上，0 = 朝下）。")

    B.h2("1.4 两种坐标系")
    B.bullets([
        "整机坐标：x 向前、y 向左、z 向上，原点在机身中心。",
        "单腿坐标：方向约定完全相同（x 前、y 左、z 上），但原点在“该腿的股关节转轴中心”。",
        "注意：髋舵机的竖直轴在股关节转轴内侧 22.3 mm（LEG_L1），它只决定腿装在身体的哪里，不参与平面两连杆解算。",
    ])
    B.p("IK 函数吃的就是这套单腿坐标——六条腿共用一套定义，各用各的原点。所以同一条指令"
        "给六条腿，会得到六条方向不同的腿。")
    B.figure(os.path.join(FIGDIR, "ik_fig1_side.png"),
             "图 1-1  一条腿的侧视（把髋关节转好之后看到的那一面）。O 股关节（坐标原点）、K 膝、P 足尖；"
             "中性姿态轴（u）朝上，足尖在身体下方，所以 u 为负。", width=15.5)
    B.p("图 1-1 里，竖直面内只需要两个坐标就能描述足尖：径向外 r、沿轴 u。"
        "所以平面问题可写成：“已知 (u, r)，求 ∠1、∠2。”")

    # ---------------- 第 2 章 ----------------
    B.h1("第 2 章  预备知识（高一数学就够）")
    B.p("本章把后面要用的工具集中列一遍：每条都标了人教 A 版教材的位置，并注明"
        "“在本推导里用来干什么”。可以当手册查，不必一次读完。")
    B.h2("2.1 任意角与弧度制 ★ 必修一 §5.1")
    B.p("初中只学 0°~360° 的角；高中数学把角推广成“任意角”：按逆时针转为正、顺时针为负。"
        "所以 “−90°” 是合法的，表示顺时针转 90°。本推导里 ∠1、∠2 有正有负，用的就是这个约定。")
    B.p("弧度制：圆心角所对的弧长等于半径时，这个角就是 1 弧度。换算关系为")
    B.formula("180° = π 弧度，  1 弧度 = 180°/π ≈ 57.29578°")
    B.p("用途：C 语言的数学函数（sin、cos、acos、atan2）全部吃弧度；"
        "代码里 rad * 57.29578f 就是“弧度 → 度”的换算。")

    B.h2("2.2 三角函数的定义：终边过一点 ★ 必修一 §5.2.1")
    B.p("设角 θ 的终边经过点 P(x, y)，记 r = √(x²+y²) 为 P 到原点的距离，则")
    B.formula("sinθ = y / r,    cosθ = x / r,    tanθ = y / x   (x ≠ 0)")
    B.p("这是把“直角三角形里的 sin/cos”推广到任意角的定义。好处是：角可以是负的、"
        "可以超过 90°，而 sin、cos 的正负自动由坐标符号决定。")
    B.p("反过来用：已知一个点 (x, y)，想求“从原点指向它的方向角”，就是找 θ 使 (cosθ, sinθ) 与 (x, y) 同向。"
        "这个运算记作 atan2(y, x)。它比 atan(y/x) 多一个好处：自动判断象限，x = 0 时也不会出错。")
    B.table(
        ["点 (x, y)", "atan2(y, x)", "方向"],
        [["(1, 0)", "0°", "正右方"], ["(0, 1)", "90°", "正上方"],
         ["(−1, 0)", "180°", "正左方"], ["(0, −1)", "−90°", "正下方"],
         ["(1, 1)", "45°", "右上 45°"]],
        [4.0, 4.0, 8.8], size=9)
    B.note("☆ atan2 在教材里没有，它是编程语言提供的函数。本册用到时按“由坐标求角”理解即可。")

    B.h2("2.3 同角三角函数关系 ★ 必修一 §5.2.2")
    B.formula("sin²θ + cos²θ = 1")
    B.p("用途：把 sin 换成 cos（或反过来）。第 3 章求 β 时会用到“已知 cos 求 sin”的思路。")

    B.h2("2.4 诱导公式 ★ 必修一 §5.3")
    B.formula("cos(180° − α) = −cosα,    sin(180° − α) = sinα")
    B.p("用途：第 3 章中，膝关节的“弯折角 ∠2”与三角形的“内角”相差 180°（邻补角，初中知识），"
        "正是这条公式把两者连起来——否则余弦定理里会出现一个符号错误。")

    B.h2("2.5 余弦定理 ★ 必修二 §6.4.3")
    B.p("在 △ABC 中，a、b 是夹成角 C 的两条边，则")
    B.formula("c² = a² + b² − 2ab·cosC\n⇔  cosC = (a² + b² − c²) / (2ab)")
    B.p("用途：求 ∠2 的唯一工具。它比“作高线再用勾股定理”方便，因为不需要知道高在哪里。")
    B.p("顺带一提，它和平面向量的数量积是同一件事：把两边看成向量 a、b，第三边是 a − b，则")
    B.formula("|a − b|² = |a|² + |b|² − 2|a||b|cosC")
    B.p("而数量积 |a||b|cosC = a·b（必修二 §6.2.4）。所以余弦定理其实是“向量展开”的几何版。"
        "本推导后面也会用一次纯向量加法。")

    B.h2("2.6 反三角记法 acos ☆ 教材外")
    B.p("cos 是“角 → 余弦值”，acos 是“余弦值 → 角”：若 cosθ = c 且 θ ∈ [0°, 180°]，就记 θ = acos(c)。")
    B.p("为什么限定 [0°, 180°]？因为余弦函数在这个区间上单调递减（必修一 §5.4），"
        "一个余弦值只对应一个角，反过来才唯一。若 c 超出 [−1, 1]，acos 无意义——"
        "这也是代码里必须把 c 限幅到 ±1 的原因。")

    B.h2("2.7 三个初中结论")
    B.bullets([
        "勾股定理 a² + b² = c²：用来算 d。",
        "三角形内角和 180°：用来做角度关系。",
        "邻补角之和 180°：用来把“弯折角 ∠2”和“三角形内角”对应起来。",
    ])

    # ---------------- 第 3 章 ----------------
    B.h1("第 3 章  推导：五步求出两个角")
    B.p("下面只看一条腿的竖直面（图 1-1）。已知：足尖 P 在平面内的坐标 (u, r)，两杆长 L2、L3。"
        "求：两个关节角 ∠1、∠2。推导分五步，每一步都只用一个高中工具。")

    B.h2("3.1 第 1 步：髋关节角（水平面）")
    B.p("这一步只看俯视图（图 3-1）。足尖的水平坐标是 (x, y)，髋关节只能绕竖直轴转，"
        "所以“腿指向哪个方向”完全由 x、y 决定。")
    B.formula("hip = atan2(y, x)")
    B.table(
        ["足尖位置", "(x, y)", "hip", "说明"],
        [["正前方", "(100, 0)", "0°", "指向 +x（前）"],
         ["正左方", "(0, 100)", "90°", "指向 +y（左）"],
         ["正右方", "(0, −100)", "−90°", "指向 −y（右）"],
         ["斜前左", "(100, 100)", "45°", "——"]],
        [3.0, 4.4, 3.0, 6.4], size=9)
    B.note("※ x 必须是“前后”，y 必须是“左右”。这两个填反，髋关节会顶到 0°/180° 的极限"
           "（旧版代码就是这个毛病）。")
    B.p("对应代码：Core/Src/leg_ik.c 第 52 行 angles.hip = atan2f(y, x);")
    B.callout("小结：", "hip 只由 (x, y) 决定，与高度 z 无关。先算它，算完就可以把整条腿"
                       "“转”到一个竖直平面里看。")
    B.figure(os.path.join(FIGDIR, "ik_fig2_top.png"),
             "图 3-1  俯视图：足尖的水平方向角就是 hip。逆时针为正，所以正左方是 +90°，"
             "正右方是 −90°。", width=11.5)

    B.h2("3.2 第 2 步：把问题压成二维")
    B.p("髋关节转好之后，腿就待在一个竖直平面里了。这个平面里，足尖只需要两个坐标：")
    B.formula("r = √(x² + y²)          —— 水平方向（径向）\n"
              "u = z                   —— 沿中性姿态轴（腿朝上装时）\n"
              "d = √(r² + u²)          —— 髋关节到足尖的直线距离（勾股定理）")
    B.note("※ 为什么 u = z？因为中性姿态轴朝上，而足尖在身体下方，所以足在轴上的坐标就是 z 本身（负值）。"
           "若实测发现中性轴朝下，就要改用 u = −z；代码里 LEG_IK_NEUTRAL_UP 正是在这两行之间切换。")
    B.p("对应代码：第 55 行 radial、第 57/59 行 axis、第 62 行 d。")
    B.p("到这里，二维问题就变成：“髋在 O、膝在 K、足尖在 P，其中 |OK| = L2、|KP| = L3、|OP| = d，"
        "求两个角。”这就是图 1-1 中的三角形。")

    B.h2("3.3 第 3 步：用余弦定理求膝角 ∠2")
    B.p("看三角形 O-K-P，三条边分别是 OK = L2 = 57.9、KP = L3 = 110.0、OP = d。")
    B.p("先弄清一件事：∠2 是“胫连杆与股连杆延长线的夹角”（膝盖弯了多少），而三角形里"
        "“膝处的内角”是股连杆 OK 与胫连杆 KP 之间的角。两者是邻补角，加起来 180°：")
    B.formula("三角形内角 K = 180° − ∠2")
    B.p("在 △OKP 中对边 d 用余弦定理：")
    B.formula("d² = L2² + L3² − 2·L2·L3·cos(180° − ∠2)")
    B.p("用诱导公式 cos(180° − α) = −cosα，负号变正号：")
    B.formula("d² = L2² + L3² + 2·L2·L3·cos∠2")
    B.p("解出 cos∠2，再用反余弦得到 ∠2：")
    B.formula("cos∠2 = (d² − L2² − L3²) / (2·L2·L3)\n"
              "∠2 = acos( (d² − L2² − L3²) / (2·L2·L3) )")
    B.p("对应代码第 90~97 行。第 94~95 行的限幅是为了防止浮点误差让 acos 收到 1.0000001 而返回 NaN。")
    B.note("※ 公式只有“正的一支”（acos 返回 0°~180°，代码只取 0°~90°）。这意味着实际膝关节只能"
           "朝一个方向弯——物理上确实如此（膝盖不会反关节）。换方向装时改方向表，不要改公式。")
    B.figure(os.path.join(FIGDIR, "ik_fig3_decomp.png"),
             "图 3-2  把足尖向量 OP 拆成 OK + KP，并在“跟着股连杆转”的坐标里看两个分量。"
             "这就是求 β 的思路。", width=12.0)

    B.h2("3.4 第 4 步：由 cos∠2 的取值范围得到“能到的距离”")
    B.p("已知 |∠2| ≤ 90°，所以 cos∠2 只能取 [0, 1] 中的值（必修一 §5.4 余弦函数的性质）。"
        "代回上面的式子：")
    B.formula("d² = L2² + L3² + 2·L2·L3·cos∠2  ∈ [L2²+L3², (L2+L3)²]")
    B.p("代入 L2 = 57.9、L3 = 110.0：")
    B.formula("d ∈ [√(57.9² + 110²), 57.9 + 110]\n"
              "  = [124.31, 167.90] mm")
    B.p("这就是这条腿“够得着”的距离区间：太远（> 167.90）腿伸直也不够；"
        "太近（< 124.31）必须把膝盖弯过 90°，机械上做不到。")
    B.p("两个边界分别对应：d = 167.90 时 ∠2 = 0°（完全伸直）；d = 124.31 时 ∠2 = 90°（折到极限）。")
    B.note("☆ 顺便解释代码里“越界怎么办”：不是硬算（会得到 NaN），而是把目标点沿视线缩放到边界上。"
           "方向不变、只改长度，所以 φ 不变、输出连续，机器人不会“抽一下”。")

    B.h2("3.5 第 5 步：视线角 φ 与夹角 β")
    B.p("现在 d 和 ∠2 都知道了，只剩 ∠1。思路是把“足尖向量 OP”拆成两段（向量加法，必修二 §6.2.1）：")
    B.formula("OP = OK + KP")
    B.p("为了看清夹角，在 O 点建一个“临时坐标系”：x′ 轴与股连杆 OK 同向，y′ 轴与它垂直。"
        "在这个“跟着股连杆转”的坐标系里：")
    B.bullets([
        "OK 就是 (L2, 0)；",
        "KP 从 K 出发、方向比股连杆多转了 ∠2，所以它是 (L3·cos∠2, L3·sin∠2)"
        "（三角函数定义：长度 L3、方向角 ∠2）。",
    ])
    B.p("两段一加：")
    B.formula("OP（在临时坐标系里） = ( L2 + L3·cos∠2 ,  L3·sin∠2 )")
    B.p("设 OP 与股连杆的夹角为 β。由正切的定义（对边 / 邻边）：")
    B.formula("tanβ = L3·sin∠2 / (L2 + L3·cos∠2)")
    B.p("因为 |∠2| ≤ 90° ⇒ cos∠2 ≥ 0 ⇒ 分母 L2 + L3·cos∠2 ≥ L2 > 0，所以 β 一定落在 (−90°, 90°) 内，"
        "用 atan2 求不会出错：")
    B.formula("β = atan2( L3·sin∠2 , L2 + L3·cos∠2 )")
    B.p("另一个角度是“视线 OP 相对中性姿态轴”的角 φ。中性姿态轴就是平面里的 u 方向，径向是 r 方向，所以：")
    B.formula("φ = atan2(r, u)")
    B.p("对应代码第 100~102 行。")
    B.note("☆ 若想用正弦定理核对（必修二 §6.4.3）：在 △OKP 中 L3/sinβ = d/sin(180°−∠2) = d/sin∠2，"
           "所以 sinβ = L3·sin∠2 / d。与上式等价——但代码用 atan2 的写法更好，因为它连 β 的正负号一起给出。")

    B.h2("3.6 第 6 步：股角 ∠1 = φ − β")
    B.p("看图 1-1：股连杆 OK 夹在“中性轴”和“视线 OP”之间。φ 是从中性轴量到 OP，β 是从股连杆量到 OP，所以")
    B.formula("φ = ∠1 + β     ⇒     ∠1 = φ − β")
    B.p("这就是最后一条公式，对应代码第 103 行 float femur = phi - beta;")
    B.note("※ 常见错误：写成 ∠1 = φ + β。那样股连杆会跑到视线另一侧，角度常常超过 90° 被限幅，"
           "机器人把腿甩到很奇怪的位置。用第 5 章算例 1 验证：φ = 122.7°、β = 48.7°，"
           "相加得 171.4°（超限），相减得 74.0°（正常站姿）。")

    B.h2("3.7 第 7 步：限幅（工程上的保险丝）")
    B.p("最后把两个角夹到 ±90°（代码第 106~109 行），对应机械行程，超了会顶死舵机。"
        "实际上工程里有两层保护：")
    B.table(
        ["保护层", "位置", "作用"],
        [["第一层：工作空间保护", "leg_ik.c 第 76~87 行", "距离超出 [124.31, 167.90] 时，把目标点缩放到边界"],
         ["第二层：角度限幅", "leg_ik.c 第 106~109 行", "单个角超出 ±90° 时夹住"]],
        [5.4, 5.4, 6.0], size=9)
    B.p("为什么两层都要？因为“距离合法”不代表“每个角都合法”（极端方向会让 ∠1 逼近 90°），"
        "而“角度合法”也不代表“距离合法”。两层叠加才能保证输出永远可用。")

    B.h2("3.8 五种情况速查")
    B.table(
        ["情况", "几何特征", "∠2", "∠1", "说明"],
        [["腿完全伸直", "股、胫共线，d = 167.90", "0°", "φ", "最远"],
         ["正常站姿", "如图 1-1，d ≈ 139.25", "72.0°", "74.0°", "第 5 章算例 1"],
         ["腿抬高", "d 变小、逼近 124.31", "接近 90°", "变小", "抬太高会顶膝"],
         ["腿伸向侧方", "只有 x、y 变化", "由 d 决定", "由 φ、β 决定", "髋角变化大"],
         ["超出范围", "d > 167.90 或 < 124.31", "—", "—", "触发第一层保护"]],
        [3.0, 5.0, 2.6, 2.6, 3.6], size=9)

    # ---------------- 第 4 章 ----------------
    B.h1("第 4 章  算法与代码对照", page_break=False)
    B.h2("4.1 伪代码")
    B.formula("输入：x, y, z（mm）；常量 L2 = 57.9、L3 = 110.0、∠MAX = 90°\n"
              "\n"
              "1. hip ← atan2(y, x)\n"
              "2. r ← √(x² + y²)；u ← z；d ← √(r² + u²)\n"
              "3. 若 d 不在 [124.31, 167.90]：沿视线把点缩放到边界\n"
              "4. c2 ← (d² − L2² − L3²) / (2·L2·L3)；把 c2 限幅到 [−1, 1]\n"
              "   ∠2 ← acos(c2)\n"
              "5. φ ← atan2(r, u)；β ← atan2(L3·sin∠2, L2 + L3·cos∠2)\n"
              "   ∠1 ← φ − β\n"
              "6. ∠1、∠2 各自限幅到 ±∠MAX\n"
              "\n"
              "输出：hip、∠1、∠2（弧度）")
    B.h2("4.2 与 leg_ik.c 逐行对照")
    B.table(
        ["步骤", "公式", "代码位置"],
        [["1", "hip = atan2(y, x)", "第 52 行"],
         ["2", "r、u、d", "第 55、57–62 行"],
         ["3", "越界投影", "第 76–87 行"],
         ["4", "cos∠2、∠2 = acos(cos∠2)", "第 90–97 行"],
         ["5", "φ、β、∠1 = φ − β", "第 100–103 行"],
         ["6", "±90° 限幅", "第 106–109 行"]],
        [2.0, 8.4, 6.4], size=9)
    B.h2("4.3 从 IK 角到舵机角度")
    B.p("IK 算出来的是“几何角”，舵机要的是 0~180 的数值。这一步在 Core/Src/gait.c 里，公式很简单：")
    B.formula("servo = 90 + DIR × (IK角 − 中位角) + 微调，然后限幅")
    B.table(
        ["关节", "中位角", "DIR", "软限位", "说明"],
        [["髋", "左 +90°、右 −90°", "左 +1、右 −1", "15°~165°", "舵机 90° 时腿指向正侧方；角度增大 = 腿朝后扫"],
         ["股", "0°", "−1（实测方向相反）", "5°~175°", "舵机 90° 时股连杆与中性轴重合"],
         ["膝", "0°", "+1", "5°~175°", "舵机 90° 时胫连杆与股连杆共线"]],
        [2.2, 4.4, 4.0, 3.0, 3.2], size=9)
    B.p("以站姿（hip = 90°、∠1 = 74.0°、∠2 = 72.0°）为例：")
    B.formula("髋：90 + (+1) × (90 − 90)  = 90.0°\n"
              "股：90 + (−1) × (74.0 − 0) = 16.0°\n"
              "膝：90 + (+1) × (72.0 − 0) = 162.0°")
    B.p("这三个数就是上电后应该看到的舵机值（tools/ik_check.py 会打印同样的结果）。")
    B.note("※ 股关节只有 16°，数字很小，但这完全正常——别以为它“没转”。它只是方向被装反了，"
           "所以 74° 的几何角对应 90° − 74° = 16° 的舵机值。")

    # ---------------- 第 5 章 ----------------
    B.h1("第 5 章  三道算例（请拿笔跟着算）", page_break=False)
    B.h2("算例 1：站姿（中左腿）")
    B.p("设足尖 (x, y, z) = (0, 117.2, −75.2)，单位 mm。这就是代码里 2 号腿的站姿。")
    B.table(
        ["步骤", "计算", "结果"],
        [["1 髋角", "atan2(117.2, 0)", "90.00°"],
         ["2 r、u", "r = √(0² + 117.2²) = 117.2；u = z = −75.2", "—"],
         ["3 d", "√(117.2² + 75.2²) = √(13735.84 + 5655.04) = √19390.88", "139.25 mm"],
         ["4 cos∠2", "(19390.88 − 3352.41 − 12100) / 12738 = 3938.47 / 12738", "0.3092"],
         ["5 ∠2", "acos(0.3092)", "72.01°"],
         ["6 φ", "atan2(117.2, −75.2)：参考角 57.29°，第二象限", "122.71°"],
         ["7 β", "atan2(110×sin72.01°, 57.9 + 110×cos72.01°) = atan2(104.62, 91.91)", "48.71°"],
         ["8 ∠1", "φ − β = 122.71° − 48.71°", "74.00°"],
         ["9 舵机", "髋 90.0°、股 16.0°、膝 162.0°", "—"]],
        [2.4, 10.6, 3.8], size=9)
    B.p("检查：∠1 = 74°、∠2 = 72°，与代码注释、tools/ik_check.py 的输出一致。✓")

    B.h2("算例 2：把腿抬高 30 mm 会发生什么")
    B.p("保持径向不变，只把高度从 −75.2 改到 −45.2（即 Gait_SetFoot(2, 0.0f, 117.2f, −45.2f)）。")
    B.table(
        ["步骤", "计算", "结果"],
        [["1 d", "√(117.2² + 45.2²) = √15778.88", "125.61 mm"],
         ["2 cos∠2", "(15778.88 − 3352.41 − 12100) / 12738 = 326.47 / 12738", "0.02563"],
         ["3 ∠2", "acos(0.02563)", "88.53°"],
         ["4 φ", "atan2(117.2, −45.2) = 180° − 68.91°", "111.09°"],
         ["5 β", "atan2(109.97, 60.72)", "61.10°"],
         ["6 ∠1", "111.09° − 61.10°", "49.99°"],
         ["7 舵机", "髋 90.0°、股 40.0°、膝 90 + 88.53 = 178.53° → 被 5°~175° 夹到 175°", "175.0°"]],
        [2.4, 10.6, 3.8], size=9)
    B.p("结论：抬 30 mm 时膝角已到 88.5°，舵机值 178.5° 撞到上限。所以步态里 lift 只能取 10~15 mm。")

    B.h2("算例 3：如果膝盖反向弯（∠2 取负）")
    B.p("把 ∠2 改成 −72.01°（数学上的另一支解），其余不变：")
    B.formula("β = atan2(110×sin(−72.01°), 57.9 + 110×cos(−72.01°))\n"
              "  = atan2(−104.62, 91.91) = −48.71°\n"
              "∠1 = φ − β = 122.71° − (−48.71°) = 171.42°  → 被 ±90° 限幅到 90°")
    B.p("这说明：同一个足尖位置有两组解（膝盖往里弯 / 往外弯），而实物的膝盖只能往一个方向弯。"
        "所以代码固定取正的一支；若实物装反了，用 gait.c 的 DIR_TIBIA 翻符号，而不是让 IK 返回另一支。")
    B.note("※ 思考题：为什么不能两组解都发？因为一旦越过 90° 就会触发限幅，机器人会突然“甩腿”。")

    # ---------------- 第 6 章 ----------------
    B.h1("第 6 章  练习", page_break=False)
    B.numbered([
        "足尖 (0, −120, −60)，求 hip。（提示：atan2(−120, 0)）",
        "已知 d = 140.0 mm，求 ∠2。（L2、L3 用本册的值）",
        "用 cos∠2 ∈ [0, 1] 说明“腿不能离髋太近”，写出下界的过程。",
        "设 φ = 100°、β = 30°、DIR_FEMUR = −1，求 ∠1 与股舵机值。",
        "若代码把 femur = phi − beta 误写成 femur = phi + beta，算例 1 会得到什么？为什么会被限幅？",
    ])
    B.h2("答案")
    B.p("1. −90°。")
    B.p("2. cos∠2 = (19600 − 3352.41 − 12100) / 12738 = 4147.59 / 12738 = 0.32565，∠2 = 71.00°。")
    B.p("3. cos∠2 ≥ 0 ⇒ d² = L2² + L3² + 2·L2·L3·cos∠2 ≥ L2² + L3² ⇒ d ≥ √(57.9² + 110²) = 124.31 mm。")
    B.p("4. ∠1 = 70°；股 servo = 90 + (−1) × (70 − 0) = 20°。")
    B.p("5. ∠1 = 122.71° + 48.71° = 171.42° > 90°，被限幅到 90°；股 servo = 90 − 90 = 0°，"
        "再被 5°~175° 下限夹到 5°，腿会甩到几乎贴住中性轴。")

    # ---------------- 附录 ----------------
    B.h1("附录 A  教材知识点对照表")
    B.table(
        ["教材位置", "知识点", "在本推导中的用途", "出现处"],
        [["必修一 §5.1.1", "任意角（正负、象限）", "∠1、∠2 的符号", "1.3、3 章"],
         ["必修一 §5.1.2", "弧度制", "代码用弧度", "2.1"],
         ["必修一 §5.2.1", "三角函数定义（终边过点）", "求 sin/cos；atan2 的来源", "2.2、3.1、3.5"],
         ["必修一 §5.2.2", "sin²θ + cos²θ = 1", "化简与验证", "2.3"],
         ["必修一 §5.3", "诱导公式", "内角 = 180° − ∠2", "2.4、3.3"],
         ["必修一 §5.4", "余弦函数值域、单调性", "推出 d 的范围；acos 唯一", "2.6、3.4"],
         ["必修二 §6.2.1", "向量加法（三角形法则）", "OP = OK + KP", "3.5"],
         ["必修二 §6.2.4", "数量积", "解释余弦定理", "2.5"],
         ["必修二 §6.4.3", "余弦定理、正弦定理", "求 ∠2；验证 β", "3.3、3.5"],
         ["初中", "勾股定理、内角和、邻补角", "求 d、角度关系", "2.7、3.2、3.3"],
         ["教材外", "acos、atan2", "由值求角", "2.2、2.6"],
         ["教材外", "反三角函数的值域", "理解“只取一支解”", "3.3、算例 3"]],
        [3.6, 5.6, 5.2, 3.6], size=8.5)

    B.h1("附录 B  常见错误清单")
    B.numbered([
        "把 x、y 定义反了（x 写成左右）→ 髋角顶到 ±180°，腿指向错误。",
        "u = z 还是 u = −z 取决于中性轴朝上还是朝下；搞反会导致整条腿镜像。",
        "三角形内角写成 ∠2（而不是 180° − ∠2）→ cos 符号错，膝盖算反。",
        "角度没限幅就送舵机 → 舵机顶死、堵转发热。",
        "acos 的输入没夹到 ±1 → 浮点误差导致 NaN，舵机乱跳。",
        "只调 Gait_SetFoot 却不先 Gait_Home() → 机器人重心突然偏移，可能摔倒。",
    ])

    B.h1("附录 C  想继续深入")
    B.bullets([
        "用 python tools/ik_check.py 在不上机的情况下验证任意姿势：它打印 d、∠1、∠2 和三路舵机值，"
        "并提示是否越界或限幅。",
        "把 ik_check.py 的 --stride / --lift 调到 40 / 20，看哪条腿先撞限位——这就是步态参数不能乱调的原因。",
        "下一步可以学“正运动学”（已知角度求位置），它其实就是把本册的公式倒过来、用向量加法算一遍；"
        "再往后是雅可比矩阵（大学内容）。",
    ])
    B.callout("结束语：", "遇到算不对的地方，先检查三件事——坐标定义、角度正负、限幅是否触发。"
                        "这三条能解决 90% 的“机器人乱动”问题。")
    B.space(6)
    p = B.doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("—— 全册完 ——")
    set_run_font(r, KAI, 11, color=(90, 90, 90))


# =============================================================================
# 4. 组装文档
# =============================================================================

def main():
    os.makedirs(FIGDIR, exist_ok=True)

    # 插图改由 tools/docs/build_ik_figs.py 生成（自包含、已修好标注位置）；
    # 本脚本只负责把现成 PNG 排进文档，避免覆盖手工调过的图。
    missing = [f for f in ("ik_fig1_side.png", "ik_fig2_top.png", "ik_fig3_decomp.png")
               if not os.path.exists(os.path.join(FIGDIR, f))]
    if missing:
        raise SystemExit("缺少插图：%s —— 先运行 tools/docs/build_ik_figs.py" % ", ".join(missing))

    doc = Document()

    # 页面：A4，页边距
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(1.9)
    sec.left_margin = Cm(2.1)
    sec.right_margin = Cm(1.9)
    sec.header_distance = Cm(1.1)
    sec.footer_distance = Cm(1.0)

    # 正文默认样式
    normal = doc.styles["Normal"]
    normal.font.name = SONG
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), SONG)

    for lvl, size in ((1, 17), (2, 12.5)):
        st = doc.styles["Heading %d" % lvl]
        st.font.name = HEI
        st.font.size = Pt(size)
        st.font.color.rgb = RGBColor(0, 0, 0)
        rPr = st.element.get_or_add_rPr()
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = OxmlElement("w:rFonts")
            rPr.append(rFonts)
        rFonts.set(qn("w:eastAsia"), HEI)
        rFonts.set(qn("w:ascii"), HEI)
        rFonts.set(qn("w:hAnsi"), HEI)

    # 页脚
    footer = sec.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run("六足机器人逆运动学推导 · 第 ")
    set_run_font(r, SONG, 9, color=(110, 110, 110))
    add_page_field(fp)
    r = fp.add_run(" 页")
    set_run_font(r, SONG, 9, color=(110, 110, 110))

    B = Builder(doc)
    build_content(B)

    doc.save(DOCX)
    with open(MD, "w", encoding="utf-8") as f:
        f.write("# 六足机器人的逆运动学推导\n\n")
        f.write("> 由 tools/docs/build_ik_derivation.py 生成；打印版见 docs/逆运动学推导-打印版.pdf\n\n")
        f.write("".join(B.md))

    print("DOCX:", DOCX, os.path.getsize(DOCX), "bytes")
    print("MD  :", MD, os.path.getsize(MD), "bytes")
    print("FIG :", FIGDIR)
    for fn in sorted(os.listdir(FIGDIR)):
        print("  ", fn, os.path.getsize(os.path.join(FIGDIR, fn)), "bytes")


if __name__ == "__main__":
    main()
