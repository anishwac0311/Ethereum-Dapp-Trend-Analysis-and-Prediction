"""Build the 36" x 24" showcase poster in the traditional scientific-poster format.

Layout: a navy title banner (UC Irvine wordmark, title, authors, advisor, dashboard QR code and
the MDS team-number box), then three columns of square-cornered sections with full-width
heading bars, read top-to-bottom, left-to-right:
    Introduction + Methods  |  Results  |  Results (continued) + Conclusions + References

Guidelines kept:
  * MDS: team number in a 5 in white square, black border, top-right corner, bold black sans
    serif at 128 pt (inside the 110-150 pt range)
  * print shop: CMYK only, vector art (no rasters), all content at least 0.5 in from the edge
    (0.75 in margins)
  * design guide: one typeface (Arial), body text 30 pt, section headings and authors 48 pt,
    captions 24 pt, chart labels 20 pt or more; colours limited to UCI blue (with tints),
    UCI gold and neutral greys

Usage:
    pip install reportlab segno svglib
    python poster/build_poster_traditional.py --team "MDS 09" --netid yourucinetid
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import statistics
from collections import Counter

import segno
from reportlab.lib.colors import CMYKColor
from reportlab.lib.fonts import addMapping
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph
from svglib.svglib import svg2rlg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN = 72.0
PW, PH = 36.0, 24.0                      # page, inches (landscape)
M = 0.75                                 # outer margin (print shop minimum is 0.5 in)
HB = 5.20                                # header band height
GAPX = 0.6                               # gap between columns
_W = [10.3, 13.0, 10.0]                  # column widths
COLS = [(M, _W[0]), (M + _W[0] + GAPX, _W[1]), (M + _W[0] + _W[1] + 2 * GAPX, _W[2])]
assert abs(COLS[2][0] + _W[2] - (PW - M)) < 1e-6
BODY_TOP = HB + 0.14 + 0.40              # section top
BODY_BOTTOM = PH - M
DASHBOARD = "https://ethereum-dapp-trends.vercel.app/"
# Official white UC Irvine wordmark (public file from UCI's site). UCI brand rules allow the
# white logo only on PMS 7685 or darker, hence the navy header band.
UCI_LOGO = os.path.join(ROOT, "poster", "assets", "ucirvine-wordmark-white.svg")

# ---------- colours (CMYK): UCI blue, UCI gold, greys
NAVY = CMYKColor(1.00, 0.70, 0.15, 0.40)       # header band, darker than PMS 7685
BLUE = CMYKColor(1.00, 0.50, 0.00, 0.05)
BLUE_MID = CMYKColor(0.45, 0.18, 0.00, 0.00)
BLUE_TINT = CMYKColor(0.10, 0.05, 0.00, 0.00)
CARD = CMYKColor(0.03, 0.015, 0.00, 0.02)
GOLD = CMYKColor(0.00, 0.16, 1.00, 0.00)
INK = CMYKColor(0, 0, 0, 0.92)
GREY = CMYKColor(0, 0, 0, 0.62)
LIGHT = CMYKColor(0, 0, 0, 0.18)
BLACK = CMYKColor(0, 0, 0, 1.00)
WHITE = CMYKColor(0, 0, 0, 0.00)

FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
for name, f in [("Arial", "arial.ttf"), ("Arial-Bold", "arialbd.ttf"),
                ("Arial-Italic", "ariali.ttf"), ("Arial-BoldItalic", "arialbi.ttf")]:
    pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, f)))
addMapping("Arial", 0, 0, "Arial"); addMapping("Arial", 1, 0, "Arial-Bold")
addMapping("Arial", 0, 1, "Arial-Italic"); addMapping("Arial", 1, 1, "Arial-BoldItalic")

S_BODY = ParagraphStyle("body", fontName="Arial", fontSize=30, leading=37, textColor=INK)
S_CAP = ParagraphStyle("cap", fontName="Arial", fontSize=24, leading=29, textColor=GREY)
S_TILE = ParagraphStyle("tile", fontName="Arial", fontSize=22, leading=26, textColor=INK)
S_REF = ParagraphStyle("ref", fontName="Arial", fontSize=24, leading=29, textColor=INK,
                       leftIndent=0.35 * 72, firstLineIndent=-0.35 * 72)


def Y(y: float) -> float:
    return (PH - y) * IN


def sw(s, font, size):
    return pdfmetrics.stringWidth(s, font, size) / IN


class Poster:
    def __init__(self, path: str, team: str):
        self.c = canvas.Canvas(path, pagesize=(PW * IN, PH * IN), initialFontName="Arial")
        self.c.setTitle("Ethereum DApp Trend Analysis and Popularity Prediction")
        self.c.setAuthor("Group 9, UC Irvine Master of Data Science")
        self.team = team

    # ----- primitives ---------------------------------------------------
    def para(self, text, x, y, w, style=S_BODY) -> float:
        p = Paragraph(text, style)
        _, h = p.wrap(w * IN, 1e6)
        p.drawOn(self.c, x * IN, Y(y) - h)
        return y + h / IN

    def para_h(self, text, w, style=S_BODY) -> float:
        return Paragraph(text, style).wrap(w * IN, 1e6)[1] / IN

    def text(self, s, x, y, size, font="Arial", color=INK, anchor="l"):
        c = self.c
        c.setFont(font, size); c.setFillColor(color)
        {"l": c.drawString, "c": c.drawCentredString, "r": c.drawRightString}[anchor](x * IN, Y(y), s)

    def rect(self, x, y, w, h, fill=None, stroke=None, lw=1, r=0, alpha=1.0):
        c = self.c
        c.saveState()
        if fill is not None: c.setFillColor(fill)
        if alpha < 1: c.setFillAlpha(alpha)
        if stroke is not None: c.setStrokeColor(stroke); c.setLineWidth(lw)
        a = (x * IN, Y(y + h), w * IN, h * IN)
        f, s = int(fill is not None), int(stroke is not None)
        c.roundRect(*a, r * IN, stroke=s, fill=f) if r else c.rect(*a, stroke=s, fill=f)
        c.restoreState()

    def line(self, x0, y0, x1, y1, color, lw, dash=None):
        c = self.c
        c.saveState(); c.setStrokeColor(color); c.setLineWidth(lw); c.setLineCap(1)
        if dash: c.setDash(*dash)
        c.line(x0 * IN, Y(y0), x1 * IN, Y(y1)); c.restoreState()

    def poly(self, pts, fill):
        c = self.c; p = c.beginPath()
        p.moveTo(*pts[0])
        for q in pts[1:]: p.lineTo(*q)
        p.close(); c.setFillColor(fill); c.drawPath(p, stroke=0, fill=1)

    def disc(self, cx, cy, r, fill, stroke=None, lw=3):
        c = self.c
        c.setFillColor(fill)
        if stroke is not None: c.setStrokeColor(stroke); c.setLineWidth(lw)
        c.circle(cx * IN, Y(cy), r * IN, stroke=int(stroke is not None), fill=1)

    def measure(self, fn, *a):
        """Run a drawing function on a throwaway canvas and return its result."""
        real = self.c
        self.c = canvas.Canvas(io.BytesIO(), pagesize=(PW * IN, PH * IN), initialFontName="Arial")
        try:
            return fn(*a)
        finally:
            self.c = real

    # ----- header -------------------------------------------------------
    def uci_logo(self, x, y, w):
        """Official UC Irvine wordmark, drawn as vector paths in CMYK white.
        The SVG's paths are replayed directly (not via renderPDF) so no RGB colour
        or stray font is written into the PDF."""
        d = svg2rlg(UCI_LOGO)
        s = w * IN / d.width
        h = d.height * s / IN
        c = self.c
        c.saveState(); c.translate(x * IN, Y(y + h)); c.scale(s, s)
        c.setFillColor(WHITE)

        def mul(a, b):
            return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
                    a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
                    a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])

        def walk(node, m):
            m = mul(m, getattr(node, "transform", (1, 0, 0, 1, 0, 0)))
            for ch in getattr(node, "contents", []):
                if hasattr(ch, "operators"):                 # a Path shape
                    pts = [(m[0] * px + m[2] * py + m[4], m[1] * px + m[3] * py + m[5])
                           for px, py in zip(ch.points[::2], ch.points[1::2])]
                    p, i = c.beginPath(), 0
                    for op in ch.operators:
                        if op == 0: p.moveTo(*pts[i]); i += 1
                        elif op == 1: p.lineTo(*pts[i]); i += 1
                        elif op == 2: p.curveTo(*pts[i], *pts[i + 1], *pts[i + 2]); i += 3
                        elif op == 3: p.close()
                    c.drawPath(p, stroke=0, fill=1, fillMode=0)
                else:
                    walk(ch, m)
        walk(d, (1, 0, 0, 1, 0, 0))
        c.restoreState()
        return h

    def backdrop(self):
        """Faded Ethereum logo behind the body: a soft radial glow plus a very pale logo."""
        c = self.c
        top = HB + 0.14
        cx, cy = PW / 2, (top + PH) / 2 + 0.3
        c.saveState()
        p = c.beginPath(); p.rect(0, 0, PW * IN, Y(top)); c.clipPath(p, stroke=0, fill=0)
        c.radialGradient(cx * IN, Y(cy), 14.0 * IN, (CMYKColor(0.22, 0.08, 0.00, 0.00), WHITE),
                         extend=False)
        c.restoreState()
        lh = 17.0
        lw = 256 / 417 * lh
        self.eth_logo(cx - lw / 2, cy - lh / 2, lh, fade=0.34)

    def eth_logo(self, x, y, h, fade=1.0):
        """Ethereum logo (official 256 x 417 geometry) as vector polygons.
        fade < 1 keeps the facet contrast but lightens every tone (for a backdrop)."""
        s = h / 417.0
        P = lambda pts: [((x + px * s) * IN, Y(y + py * s)) for px, py in pts]
        K = (lambda k: CMYKColor(0, 0, 0, k)) if fade >= 1 else \
            (lambda k: CMYKColor(0.35 * k * fade, 0.12 * k * fade, 0, k * fade))
        self.poly(P([(127.96, 0), (125.17, 9.5), (125.17, 285.17), (127.96, 287.96), (255.92, 212.32)]), K(0.80))
        self.poly(P([(127.96, 0), (0, 212.32), (127.96, 287.96), (127.96, 154.16)]), K(0.45))
        self.poly(P([(127.96, 312.19), (126.39, 314.11), (126.39, 412.31), (127.96, 416.91), (256, 236.59)]), K(0.77))
        self.poly(P([(127.96, 416.91), (127.96, 312.19), (0, 236.59)]), K(0.45))
        self.poly(P([(127.96, 287.96), (255.92, 212.32), (127.96, 154.16)]), K(0.92))
        self.poly(P([(0, 212.32), (127.96, 287.96), (127.96, 154.16)]), K(0.78))
        return 256 * s

    def qr(self, url, x, y, size):
        q = segno.make(url, error="m")
        mat = list(q.matrix); n = len(mat)
        mod = size / (n + 4)                                 # 2-module quiet zone + white box
        self.rect(x, y, size, size, fill=WHITE, r=0.12)
        self.c.setFillColor(BLACK)
        for r, row in enumerate(mat):
            for col, v in enumerate(row):
                if v:
                    self.c.rect((x + (col + 2) * mod) * IN, Y(y + (r + 3) * mod),
                                mod * IN + 0.2, mod * IN + 0.2, stroke=0, fill=1)

    def team_box(self):
        # flush in the top-right corner; the 6 pt border is drawn just inside the page edge so
        # the box's outer size stays exactly 5 in
        x, y, s = PW - 5.0, 0.0, 5.0
        half = 3 / IN
        self.rect(x + half, y + half, s - 2 * half, s - 2 * half, fill=WHITE, stroke=BLACK, lw=6)
        parts = self.team.split()
        size, gap = 128, 0.50                              # 128 pt keeps "MDS" 0.5 in from the paper edge
        cap = size * 0.716 / IN
        if len(parts) == 2:
            top = y + (s - (2 * cap + gap)) / 2
            self.text(parts[0], x + s / 2, top + cap, size, "Arial-Bold", BLACK, "c")
            self.text(parts[1], x + s / 2, top + 2 * cap + gap, size, "Arial-Bold", BLACK, "c")
        else:
            self.text(self.team, x + s / 2, y + (s + cap) / 2, size, "Arial-Bold", BLACK, "c")
        return x

    def header(self):
        self.rect(0, 0, PW, HB, fill=NAVY)
        self.rect(0, HB, PW, 0.14, fill=GOLD)
        # UC Irvine wordmark (white on navy), vertically centred in the band
        bs = 4.6                                             # logo width
        lh = self.measure(self.uci_logo, 0, 0, bs)
        self.uci_logo(M, (HB - lh) / 2, bs)
        # team box in the corner, QR code beside it
        tx = self.team_box()
        qs = 3.7
        qx, qy = tx - 0.45 - qs, 0.45
        self.qr(DASHBOARD, qx, qy, qs)
        self.text("Live dashboard", qx + qs / 2, qy + qs + 0.42, 24, "Arial-Bold", WHITE, "c")
        # centred title block between the logo and the QR code
        x0 = M + bs + 0.8                                    # clear zone around the logo
        x1 = qx - 0.6
        w, cx = x1 - x0, (x0 + x1) / 2
        lines = [("Ethereum DApp Trend Analysis", 80, "Arial-Bold", WHITE, 1.42),
                 ("and Popularity Prediction", 80, "Arial-Bold", WHITE, 2.50),
                 ("Anishwar Chakraborty \u00b7 Austin Lee \u00b7 Ting-Yu Kao", 48, "Arial", WHITE, 3.34),
                 ("William Chen \u00b7 Ved Mistry \u00b7 Victor Wu", 48, "Arial", WHITE, 4.04)]
        for t, size, font, col, base in lines:
            assert sw(t, font, size) <= w, f"header line too wide: {t}"
            self.text(t, cx, base, size, font, col, "c")
        adv, aff = "Advisor: Prof. Faisal Nawab", "  \u00b7  Master of Data Science, UC Irvine"
        aw = sw(adv, "Arial-Bold", 36) + sw(aff, "Arial", 36)
        assert aw <= w
        self.text(adv, cx - aw / 2, 4.70, 36, "Arial-Bold", GOLD)
        self.text(aff, cx - aw / 2 + sw(adv, "Arial-Bold", 36), 4.70, 36, "Arial", WHITE)
        assert 4.70 + 0.2 < HB, "header text overflows"

    # ----- cards --------------------------------------------------------
    HBAR = 0.90                                          # heading-bar height
    PADT, PADB, PADX, GAP = 0.32, 0.30, 0.40, 0.40

    def section(self, x, y, w, h, title):
        """Traditional poster section: white panel, UCI-blue border, full-width heading bar."""
        self.rect(x, y, w, h, fill=WHITE, alpha=0.88)       # backdrop shows faintly through
        self.rect(x, y, w, self.HBAR, fill=BLUE)
        assert sw(title, "Arial-Bold", 48) <= w - 0.6, f"heading too wide: {title}"
        self.text(title, x + w / 2, y + (self.HBAR + 48 * 0.716 / IN) / 2, 48, "Arial-Bold", WHITE, "c")
        self.rect(x, y, w, h, stroke=BLUE, lw=3)

    def card_h(self, fn, x, w):
        return (self.measure(fn, x + self.PADX, 0.0, w - 2 * self.PADX)
                + self.HBAR + self.PADT + self.PADB)

    def column(self, x, w, sections, bottom=BODY_BOTTOM):
        """Stack sections; spare height is shared out so every column ends on the same line."""
        hs = [self.card_h(fn, x, w) for _, fn in sections]
        extra = (bottom - BODY_TOP) - sum(hs) - self.GAP * (len(sections) - 1)
        assert extra >= -0.005, f"column at x={x} overflows by {-extra:.2f} in"
        y = BODY_TOP
        for (title, fn), h in zip(sections, hs):
            e = max(extra, 0) / len(sections)
            self.section(x, y, w, h + e, title)
            fn(x + self.PADX, y + self.HBAR + self.PADT + e / 2, w - 2 * self.PADX)
            y += h + e + self.GAP
        return round(extra, 2)

    def sub(self, t, x, y, w):
        """Results sub-heading (bold UCI blue)."""
        assert sw(t, "Arial-Bold", 36) <= w, f"sub-heading too wide: {t}"
        self.text(t, x, y + 0.50, 36, "Arial-Bold", BLUE)
        return y + 0.78

    # ----- figures ------------------------------------------------------
    def funnel(self, x, y, w):
        rows = [(1816, "registry apps (DeFiLlama)"), (676, "mapped to 544,296 contracts"),
                (622, "with on-chain activity"), (547, "with a 12-month outcome"),
                (512, "modeled (2020\u201324 launches)")]
        rh, lab = 0.52, 1.45
        for i, (n, t) in enumerate(rows):
            yy = y + i * rh
            last = i == len(rows) - 1
            self.text(f"{n:,}", x + lab - 0.2, yy + 0.44, 30, "Arial-Bold", BLUE, "r")
            self.text(t, x + lab, yy + 0.28, 24, "Arial-Bold" if last else "Arial", INK)
            self.rect(x + lab, yy + 0.38, w - lab, 0.13, fill=BLUE_TINT)
            self.rect(x + lab, yy + 0.38, (w - lab) * n / rows[0][0], 0.13, fill=BLUE)
        return y + len(rows) * rh - 0.05

    def success_grid(self, x, y, w):
        cols = ["250", "500", "1k", "2.5k", "5k"]; rows = ["15%", "25%", "40%"]
        lab, ch = 0.95, 0.46
        cw = (w - lab) / len(cols)
        for j, t in enumerate(cols):
            self.text(t, x + lab + (j + 0.5) * cw, y + 0.30, 20, "Arial-Bold", GREY, "c")
        for i, r in enumerate(rows):
            yy = y + 0.45 + i * ch
            self.text(r, x + lab - 0.15, yy + 0.32, 20, "Arial-Bold", GREY, "r")
            for j in range(len(cols)):
                main = cols[j] == "1k" and r == "25%"
                self.rect(x + lab + j * cw + 0.03, yy + 0.03, cw - 0.06, ch - 0.06,
                          fill=BLUE if main else BLUE_MID)
        return y + 0.45 + len(rows) * ch

    def fair_grid(self, x, y, w):
        years = ["\u201920", "\u201921", "\u201922", "\u201923", "\u201924"]
        lab, ch = 1.25, 0.40
        cw = (w - lab) / len(years)
        for j, t in enumerate(years):
            self.text(t, x + lab + (j + 0.5) * cw, y + 0.30, 20, "Arial-Bold", GREY, "c")
        for i in range(4):
            yy = y + 0.45 + i * ch
            self.text(f"Round {i + 1}", x + lab - 0.15, yy + 0.29, 20, "Arial-Bold", GREY, "r")
            for j in range(len(years)):
                fill = BLUE_MID if j <= i else (BLUE if j == i + 1 else None)
                if fill is None:
                    self.rect(x + lab + j * cw + 0.03, yy + 0.03, cw - 0.06, ch - 0.06, stroke=LIGHT, lw=1.5)
                else:
                    self.rect(x + lab + j * cw + 0.03, yy + 0.03, cw - 0.06, ch - 0.06, fill=fill)
        return y + 0.45 + 4 * ch

    def flow(self, x, y, w):
        steps = ["Forecasters + classifiers", "Average log-odds", "Calibrate", "Fail / unsure / success"]
        arrow, h = 0.38, 0.95
        bw = (w - arrow * (len(steps) - 1)) / len(steps)
        st = ParagraphStyle("fl", fontName="Arial-Bold", fontSize=22, leading=25, textColor=BLUE, alignment=1)
        st2 = ParagraphStyle("fl2", parent=st, textColor=WHITE)
        for i, t in enumerate(steps):
            bx = x + i * (bw + arrow)
            last = i == len(steps) - 1
            self.rect(bx, y, bw, h, fill=BLUE if last else WHITE, stroke=BLUE, lw=2, r=0.12)
            ph = self.para_h(t, bw - 0.2, st)
            self.para(t, bx + 0.1, y + (h - ph) / 2, bw - 0.2, st2 if last else st)
            if not last:
                ax, ay = bx + bw + 0.07, y + h / 2
                self.poly([(ax * IN, Y(ay - 0.15)), ((ax + arrow - 0.14) * IN, Y(ay)),
                           (ax * IN, Y(ay + 0.15))], BLUE)
        return y + h

    def trajectories(self, x, y, w, h):
        traj = {r["slug"]: [float(r[f"m{i}"]) for i in range(24)]
                for r in csv.DictReader(open(os.path.join(ROOT, "eda/tables/03_trajectories_normalized.csv")))}
        groups = {"flash": [], "slow": []}
        for r in csv.DictReader(open(os.path.join(ROOT, "eda/tables/trajectory_clusters.csv"))):
            groups["flash" if r["cluster_name"] == "flash_fade" else "slow"].append(traj[r["slug"]])
        med = {k: [statistics.median(v[i] for v in vs) for i in range(24)] for k, vs in groups.items()}
        n_f, n_s = len(groups["flash"]), len(groups["slow"])
        px, pw = x + 1.15, w - 1.2
        py, ph = y + 0.15, h - 0.95
        ymax = 0.70
        X_ = lambda m: px + pw * m / 23
        Yv = lambda v: py + ph * (1 - v / ymax)
        for v in (0, 0.2, 0.4, 0.6):
            self.line(px, Yv(v), px + pw, Yv(v), LIGHT if v else GREY, 1.5)
            self.text(f"{int(v * 100)}%", px - 0.12, Yv(v) + 0.09, 20, color=GREY, anchor="r")
        for m in (0, 6, 12, 18, 23):
            self.text(str(m), X_(m), py + ph + 0.36, 20, color=GREY, anchor="c")
        self.text("Months since launch", px + pw / 2, py + ph + 0.74, 20, color=GREY, anchor="c")
        c = self.c
        c.saveState(); c.translate((x + 0.25) * IN, Y(py + ph / 2)); c.rotate(90)
        c.setFont("Arial", 20); c.setFillColor(GREY); c.drawCentredString(0, 0, "% of own peak")
        c.restoreState()
        for k, col in (("flash", GREY), ("slow", BLUE)):
            p = c.beginPath()
            for m, v in enumerate(med[k]):
                (p.moveTo if m == 0 else p.lineTo)(X_(m) * IN, Y(Yv(v)))
            c.setStrokeColor(col); c.setLineWidth(6); c.setLineJoin(1); c.setLineCap(1)
            c.drawPath(p, stroke=1, fill=0)
        share = round(100 * n_f / (n_f + n_s))
        self.text("Flash and fade", X_(23), Yv(0.30), 22, "Arial-Bold", GREY, "r")
        self.text(f"{n_f} apps ({share}%)", X_(23), Yv(0.30) + 0.32, 22, "Arial", GREY, "r")
        self.text(f"Slow build: {n_s} apps ({100 - share}%)", X_(23), Yv(0.69), 22, "Arial-Bold", BLUE, "r")
        return y + h

    def tiles(self, x, y, w, items, ncol, gap=0.22, num_pt=36, lab_style=S_TILE):
        tw = (w - gap * (ncol - 1)) / ncol
        th = max(0.33 + 0.60 + self.para_h(lab, tw - 0.3, lab_style) for _, _, lab in items) + 0.14
        for tag, num, _ in items:
            assert sw(tag, "Arial-Bold", 20) <= tw - 0.3, f"tile tag too wide: {tag}"
            assert sw(num, "Arial-Bold", num_pt) <= tw - 0.3, f"tile number too wide: {num}"
        for i, (tag, num, lab) in enumerate(items):
            r, cidx = divmod(i, ncol)
            tx, ty = x + cidx * (tw + gap), y + r * (th + gap)
            self.rect(tx, ty, tw, th, fill=BLUE_TINT, r=0.15)
            self.text(tag, tx + 0.2, ty + 0.33, 20, "Arial-Bold", GREY)
            self.text(num, tx + 0.2, ty + 0.33 + 0.50, num_pt, "Arial-Bold", BLUE)
            self.para(lab, tx + 0.2, ty + 0.33 + 0.60, tw - 0.3, lab_style)
        rows = (len(items) + ncol - 1) // ncol
        return y + rows * th + (rows - 1) * gap

    def prauc_chart(self, x, y, w):
        models = [("Early size only", .61, .64), ("v1 boosted trees", .55, .70),
                  ("Pooled AR forecaster", .63, .66), ("Boosted panel forecaster", .59, .74),
                  ("v3 ensemble (final)", .60, .72)]
        lab = sw("Boosted panel forecaster", "Arial", 20) + 0.2
        bx, bwmax = x + lab, w - lab - 0.7
        vmax = 0.8
        # legend
        self.rect(bx, y + 0.08, 0.3, 0.26, fill=BLUE_MID)
        self.text("Month 3", bx + 0.4, y + 0.30, 20, "Arial-Bold", INK)
        self.rect(bx + 1.75, y + 0.08, 0.3, 0.26, fill=BLUE)
        self.text("Month 6", bx + 2.15, y + 0.30, 20, "Arial-Bold", INK)
        y0 = y + 0.55
        bh, grp = 0.23, 0.58
        for i, (m, a, b) in enumerate(models):
            gy = y0 + i * grp
            final = "final" in m
            self.text(m, bx - 0.15, gy + 0.36, 20, "Arial-Bold" if final else "Arial", INK, "r")
            for j, (v, col) in enumerate(((a, BLUE_MID), (b, BLUE))):
                yy = gy + j * (bh + 0.03)
                L = bwmax * v / vmax
                self.rect(bx, yy, L, bh, fill=col)
                self.text(f"{v:.2f}", bx + L + 0.08, yy + bh / 2 + 0.1, 20, "Arial-Bold" if final else "Arial", INK)
        yb = y0 + len(models) * grp - 0.15
        rx = bx + bwmax * 0.16 / vmax
        self.line(rx, y0 - 0.1, rx, yb, GREY, 2, dash=(6, 4))
        self.text("random 0.16", rx + 0.08, yb + 0.30, 20, "Arial", GREY)
        self.line(bx, y0 - 0.1, bx, yb, GREY, 1.5)
        return yb + 0.35

    def found_grid(self, x, y, w):
        self.text("Successes found (2024)", x, y + 0.32, 22, "Arial-Bold", GREY)
        assert sw("Successes found (2024)", "Arial-Bold", 22) <= w
        blocks = [("Month 3", 4, "\u201cLikely fail\u201d calls 98% right"),
                  ("Month 6", 8, "Confident calls 95% right")]
        bw = (w - 0.35) / 2
        d, step = 0.40, 0.49
        y0 = y + 0.55
        bottom = y0
        for k, (t, n, note) in enumerate(blocks):
            bx = x + k * (bw + 0.35)
            self.text(t, bx, y0 + 0.36, 26, "Arial-Bold", INK)
            for i in range(9):
                r, cidx = divmod(i, 3)
                self.disc(bx + d / 2 + cidx * step, y0 + 0.75 + d / 2 + r * step, d / 2,
                          BLUE if i < n else WHITE, BLUE, 3)
            yy = y0 + 0.75 + 3 * step + 0.55
            self.text(f"{n} of 9", bx, yy, 40, "Arial-Bold", BLUE if n > 5 else GREY)
            bottom = max(bottom, self.para(note, bx, yy + 0.15, bw, S_CAP))
        return bottom

    def mentions_chart(self, x, y, w, h):
        cnt = Counter(r["month"][:4] for r in csv.DictReader(
            open(os.path.join(ROOT, "model/news_sentiment/data/dapp_mentions.csv"), encoding="utf-8")))
        years = sorted(cnt)
        vmax = max(cnt.values())
        bw = w / len(years)
        base = y + h - 0.40
        top = y + 0.35
        for i, yr in enumerate(years):
            v = cnt[yr]
            bh = (base - top) * v / vmax
            bx = x + i * bw + 0.12
            hi = yr in ("2019", "2023")
            self.rect(bx, base - bh, bw - 0.24, bh, fill=BLUE if hi else BLUE_MID)
            self.text(f"{v:,}", bx + (bw - 0.24) / 2, base - bh - 0.1, 20,
                      "Arial-Bold" if hi else "Arial", INK, "c")
            self.text(yr, bx + (bw - 0.24) / 2, base + 0.34, 20, "Arial", GREY, "c")
        self.line(x, base, x + w, base, GREY, 1.5)
        return y + h, sum(cnt.values())

    def headline(self, x, y, w):
        pad = 0.22
        s_q = ParagraphStyle("q", fontName="Arial-Italic", fontSize=24, leading=29, textColor=INK)
        q = ("\u201cNorth Korean hackers are creating memecoins to wash loot from "
             "$6.3 billion Binance hack\u201d")
        chips = [("Bearish", BLUE), ("Impact 5.8/10", BLUE), ("Event: hack", BLUE),
                 ("7 articles = 1 event", GREY)]
        qh = self.para_h(q, w - 2 * pad, s_q)
        h = pad + qh + 0.15 + 0.50 + pad
        self.rect(x, y, w, h, fill=BLUE_TINT, r=0.15)
        self.rect(x, y, 0.12, h, fill=GOLD)
        self.para(q, x + pad + 0.05, y + pad, w - 2 * pad, s_q)
        cx, cy = x + pad + 0.05, y + pad + qh + 0.15
        for t, col in chips:
            cw = sw(t, "Arial-Bold", 20) + 0.36
            if cx + cw > x + w - pad:
                break
            self.rect(cx, cy, cw, 0.44, fill=col, r=0.22)
            self.text(t, cx + cw / 2, cy + 0.30, 20, "Arial-Bold", WHITE, "c")
            cx += cw + 0.12
        return y + h

    def pair_bars(self, x, y, w, rows, maxv, lab):
        bh, gap = 0.42, 0.10
        bmax = w - lab - 1.0
        for i, (t, v, hi) in enumerate(rows):
            yy = y + i * (bh + gap)
            self.text(t, x + lab - 0.15, yy + bh - 0.10, 22, "Arial", INK, "r")
            L = bmax * v / maxv
            self.rect(x + lab, yy, L, bh, fill=BLUE if hi else LIGHT)
            self.text(f"{v}%", x + lab + L + 0.1, yy + bh - 0.09, 24, "Arial-Bold", BLUE if hi else GREY)
        return y + len(rows) * (bh + gap) - gap

    def weights_chart(self, x, y, w, h):
        """Share of model weight by feature group across the Terra and Dencun shifts."""
        periods = ["Before\nTerra", "Terra to\nDencun", "After\nDencun"]
        series = [("Stickiness", [17, 33, 32], BLUE, 0.16), ("Context", [21, 21, 30], BLUE_MID, -0.18),
                  ("Size", [33, 19, 19], GREY, 0.0)]
        lx, rx = x + 0.85, x + w - 2.55
        py, ph = y + 0.2, h - 0.95
        lo, hi = 14, 36
        X_ = lambda i: lx + (rx - lx) * i / 2
        Yv = lambda v: py + ph * (1 - (v - lo) / (hi - lo))
        for i, p in enumerate(periods):
            self.line(X_(i), py - 0.05, X_(i), py + ph, LIGHT, 1.5)
            for k, part in enumerate(p.split("\n")):
                self.text(part, X_(i), py + ph + 0.36 + k * 0.30, 20, "Arial", GREY, "c")
        c = self.c
        for name, vals, col, nudge in series:
            p = c.beginPath()
            for i, v in enumerate(vals):
                (p.moveTo if i == 0 else p.lineTo)(X_(i) * IN, Y(Yv(v)))
            c.setStrokeColor(col); c.setLineWidth(6); c.setLineJoin(1); c.setLineCap(1)
            c.drawPath(p, stroke=1, fill=0)
            for i, v in enumerate(vals):
                self.disc(X_(i), Yv(v), 0.1, col)
            lnudge = {"Stickiness": 0.10, "Context": -0.10}.get(name, 0.0)   # keep 17% and 21% apart
            self.text(f"{vals[0]}%", lx - 0.2, Yv(vals[0]) + 0.08 + lnudge, 20, "Arial-Bold", col, "r")
            self.text(f"{name} {vals[-1]}%", rx + 0.2, Yv(vals[-1]) + 0.08 - nudge, 20, "Arial-Bold", col)
        return y + h

    # ----- section contents ---------------------------------------------
    def c_intro(self, x, y, w):
        y = self.para("Every Ethereum transaction is public, so each decentralized app (DApp) "
                      "can be followed from launch to decline. Exchanges alone draw "
                      "<b>657K\u20131.14M</b> wallets a month, yet most apps fade.", x, y, w)
        q = ParagraphStyle("q", parent=S_BODY, fontName="Arial-Bold", textColor=BLUE)
        t = ("Which DApps last? Can an app\u2019s first 3 or 6 months predict its active "
             "users one year after launch?")
        y += 0.3
        self.rect(x, y, 0.14, self.para_h(t, w - 0.45, q), fill=GOLD)
        return self.para(t, x + 0.45, y, w - 0.45, q)

    def c_methods(self, x, y, w):
        y = self.para("We tracked monthly active wallets per app, linked 87,330 news articles, "
                      "and always trained on past years and tested on the next.", x, y, w)
        y = self.funnel(x, y + 0.3, w)
        y = self.para("<b>Fig. 1.</b> From 1,816 registry apps to the 512 we model.",
                      x, y + 0.1, w, S_CAP)
        gw = (w - 0.5) / 2
        y0 = y + 0.3
        a = self.success_grid(x, y0, gw)
        b = self.fair_grid(x + gw + 0.5, y0, gw)
        y = max(a, b)
        a = self.para("<b>Fig. 2.</b> 15 success rules; dark = main rule.", x, y + 0.1, gw, S_CAP)
        b = self.para("<b>Fig. 3.</b> Train on past years, test on the next.",
                      x + gw + 0.5, y + 0.1, gw, S_CAP)
        y = self.flow(x, max(a, b) + 0.35, w)
        return self.para("<b>Fig. 4.</b> Final model on 47 features from months 1\u20133 or 1\u20136.",
                         x, y + 0.1, w, S_CAP)

    def c_results(self, x, y, w):
        y = self.sub("Most breakout apps flash and fade", x, y, w)
        y = self.trajectories(x, y, w, 2.85)
        y = self.para("<b>Fig. 5.</b> Median wallets by month, 170 apps that reached 1,000 wallets.",
                      x, y + 0.05, w, S_CAP)
        y = self.tiles(x, y + 0.25, w, [
            ("CATEGORIES", "DEX", "only growing category"),
            ("CONCENTRATION", "70\u201380%", "of wallets in top 10 apps"),
            ("RETURNING", "13\u201328%", "of wallets back next month"),
        ], 3, gap=0.2, num_pt=36)
        y = self.sub("Early size is hard to beat", x, y + 0.4, w)
        cw = w * 0.60
        a = self.prauc_chart(x, y, cw)
        a = self.para("<b>Fig. 6.</b> PR-AUC, mean over 15 success rules.",
                      x, a + 0.05, cw, S_CAP)
        b = self.found_grid(x + cw + 0.5, y, w - cw - 0.5)
        y = self.sub("The market changes the rules", x, max(a, b) + 0.4, w)
        y = self.weights_chart(x, y, w, 2.2)
        return self.para("<b>Fig. 9.</b> Share of model weight by era: after Terra (May 2022) "
                         "stickiness beats size; after Dencun (Mar 2024) context rises.",
                         x, y + 0.05, w, S_CAP)

    def c_results2(self, x, y, w):
        y = self.sub("News adds little", x, y, w)
        y, total = self.mentions_chart(x, y, w, 1.7)
        y = self.para(f"<b>Fig. 7.</b> App mentions per year ({total:,} in 87,330 articles), "
                      "scored for tone and impact.", x, y + 0.05, w, S_CAP)
        y = self.pair_bars(x, y + 0.35, w, [("Press before launch", 45, True), ("No press", 12, False)],
                           50, lab=sw("Press before launch", "Arial", 22) + 0.25)
        return self.para("<b>Fig. 8.</b> Share of apps that last (p &lt; 0.001). Audits and open "
                         "source show no link.", x, y + 0.1, w, S_CAP)

    def c_concl(self, x, y, w):
        items = ["<b>Start big:</b> early size predicts best.",
                 "<b>Judge at month 6,</b> not month 3.",
                 "<b>Off-chain adds little;</b> early press helps.",
                 "<b>After shocks,</b> returning users matter most."]
        for i, t in enumerate(items):
            self.disc(x + 0.3, y + 0.30, 0.30, BLUE)
            self.text(str(i + 1), x + 0.3, y + 0.40, 28, "Arial-Bold", WHITE, "c")
            y = max(y + 0.6, self.para(t, x + 0.8, y, w - 0.8)) + 0.12
        return self.para("<b>Limitations:</b> Ethereum mainnet only; wallets are not people; "
                         "63 test successes, so results are associations, not causes.",
                         x, y + 0.1, w, S_CAP)

    def c_refs(self, x, y, w):
        refs = ["Szabo &amp; Huberman (2010). <i>Commun. ACM</i> 53(8).",
                "Wu et al. (2019). arXiv:1902.04969.",
                "B\u00e4rtl (2023). <i>Frontiers in Blockchain</i>.",
                "Arvanitou et al. (2024). <i>Inf. Softw. Technol.</i>"]
        for i, r in enumerate(refs):
            y = self.para(f"[{i + 1}]\u00a0 {r}", x, y, w, S_REF) + 0.04
        return self.para("<b>Data:</b> DeFiLlama, AWS Public Blockchain Data, Cointelegraph, "
                         "The Block, EF blog.", x, y + 0.1, w, S_CAP)

    # ----- page ---------------------------------------------------------
    def build(self):
        self.header()
        self.backdrop()
        (x1, w1), (x2, w2), (x3, w3) = COLS
        log = {
            "col 1 spare": self.column(x1, w1, [("Introduction", self.c_intro),
                                                ("Methods", self.c_methods)]),
            "col 2 spare": self.column(x2, w2, [("Results", self.c_results)]),
            "col 3 spare": self.column(x3, w3, [("Results (continued)", self.c_results2),
                                                ("Conclusions", self.c_concl),
                                                ("References", self.c_refs)]),
        }
        self.c.showPage(); self.c.save()
        return log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default="MDS 09")
    ap.add_argument("--netid", default="UCINETID")
    ap.add_argument("--out", default=os.path.join(ROOT, "poster"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, f"{a.netid}@uci.edu-24x36.pdf")       # file name MDS asks for
    for k, v in Poster(path, a.team).build().items():
        print(f"{k}: {v} in")
    print("wrote", path)


if __name__ == "__main__":
    main()
