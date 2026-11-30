"""Build the 24" x 36" portrait showcase poster as a print-ready PDF.

Print rules followed (MDS showcase + print shop + poster-design guide):
  * page is exactly 24 in wide x 36 in tall, portrait
  * team number in a 5 in white square with black border, top-right corner,
    bold black Arial, letters ~1.5 in tall (144 pt)
  * every colour is CMYK; text is Arial (embedded); all charts and the QR code
    are vector, so there are no low-resolution images
  * 1 in outer margins and 1.5 in between columns (print shop minimum is
    0.5 in); nothing but the solid header background comes closer to the edge
  * title 72 pt (2 lines), authors / advisor / headings 48 pt, body 30 pt

Usage:
    pip install reportlab segno
    python poster/build_poster.py --team "MDS 09" --netid yourucinetid
"""
from __future__ import annotations

import argparse
import csv
import os
import statistics

import segno
from reportlab.lib.colors import CMYKColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN = 72.0
PW, PH = 24.0, 36.0                     # page, inches
M = 1.0                                  # outer margin
GUT = 1.5                                # space between columns
COLW = (PW - 2 * M - GUT) / 2            # 10.25 in
X1, X2 = M, M + COLW + GUT
FULL = PW - 2 * M
BOTTOM = PH - M                          # content must end above 35 in

# ---------- colours (CMYK, 0-1) -- three colours: UCI blue, UCI gold, black/grey
BLUE = CMYKColor(1.00, 0.50, 0.00, 0.05)      # UCI Blue (PMS 2935 approx.)
BLUE_TINT = CMYKColor(0.10, 0.05, 0.00, 0.00) # light tint of the same blue
GOLD = CMYKColor(0.00, 0.16, 1.00, 0.00)      # UCI Gold (PMS 116 approx.)
INK = CMYKColor(0, 0, 0, 0.92)
GREY = CMYKColor(0, 0, 0, 0.62)
LIGHT = CMYKColor(0, 0, 0, 0.18)
RULE = CMYKColor(0, 0, 0, 0.30)
BLACK = CMYKColor(0, 0, 0, 1.00)
WHITE = CMYKColor(0, 0, 0, 0.00)

# ---------- fonts: Arial only (one sans-serif typeface)
FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
for name, f in [("Arial", "arial.ttf"), ("Arial-Bold", "arialbd.ttf"),
                ("Arial-Italic", "ariali.ttf"), ("Arial-BoldItalic", "arialbi.ttf")]:
    pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, f)))
addMapping("Arial", 0, 0, "Arial"); addMapping("Arial", 1, 0, "Arial-Bold")
addMapping("Arial", 0, 1, "Arial-Italic"); addMapping("Arial", 1, 1, "Arial-BoldItalic")

BODY_PT, LEAD = 30, 38
S_BODY = ParagraphStyle("body", fontName="Arial", fontSize=BODY_PT, leading=LEAD, textColor=INK)
S_BULLET = ParagraphStyle("bullet", parent=S_BODY, leftIndent=0.42 * IN, bulletIndent=0,
                          bulletFontName="Arial-Bold", bulletFontSize=BODY_PT, bulletColor=BLUE)
S_CAP = ParagraphStyle("cap", fontName="Arial", fontSize=24, leading=30, textColor=GREY)
S_SMALL = ParagraphStyle("small", fontName="Arial", fontSize=24, leading=30, textColor=INK)


def Y(y: float) -> float:
    """inches from the top -> PDF points from the bottom"""
    return (PH - y) * IN


class Poster:
    def __init__(self, path: str, team: str):
        self.c = canvas.Canvas(path, pagesize=(PW * IN, PH * IN), initialFontName="Arial")
        self.c.setTitle("Ethereum DApp Trend Analysis and Popularity Prediction")
        self.c.setAuthor("Group 9, UC Irvine Master of Data Science")
        self.team = team

    # ----- primitives ---------------------------------------------------
    def para(self, text, x, y, w, style=S_BODY, **kw) -> float:
        p = Paragraph(text, style, **kw)
        _, h = p.wrap(w * IN, 1e6)
        p.drawOn(self.c, x * IN, Y(y) - h)
        return y + h / IN

    def para_h(self, text, w, style=S_BODY, **kw) -> float:
        _, h = Paragraph(text, style, **kw).wrap(w * IN, 1e6)
        return h / IN

    def bullets(self, items, x, y, w, gap=0.14, style=S_BULLET) -> float:
        for it in items:
            y = self.para(it, x, y, w, style, bulletText="\u2022") + gap
        return y - gap

    def text(self, s, x, y, size, font="Arial", color=INK, anchor="l"):
        c = self.c
        c.setFont(font, size); c.setFillColor(color)
        fn = {"l": c.drawString, "c": c.drawCentredString, "r": c.drawRightString}[anchor]
        fn(x * IN, Y(y), s)

    def rect(self, x, y, w, h, fill=None, stroke=None, lw=1, r=0):
        c = self.c
        if fill is not None: c.setFillColor(fill)
        if stroke is not None: c.setStrokeColor(stroke); c.setLineWidth(lw)
        args = (x * IN, Y(y + h), w * IN, h * IN)
        if r: c.roundRect(*args, r * IN, stroke=int(stroke is not None), fill=int(fill is not None))
        else: c.rect(*args, stroke=int(stroke is not None), fill=int(fill is not None))

    def heading(self, num, title, x, y, w) -> float:
        """48 pt section heading with a rule; returns y below it."""
        base = y + 0.50
        r = 0.38                                             # white number in a blue disc
        self.c.setFillColor(BLUE)
        self.c.circle((x + r) * IN, Y(base - 0.17), r * IN, stroke=0, fill=1)
        self.text(f"{num}", x + r, base - 0.03, 40, "Arial-Bold", WHITE, "c")
        nw = 2 * r + 0.25
        tw = pdfmetrics.stringWidth(title, "Arial-Bold", 48) / IN
        assert nw + tw <= w + 0.01, f"heading too wide for its column: {title!r}"
        self.text(title, x + nw, base, 48, "Arial-Bold", BLUE)
        self.c.setStrokeColor(BLUE); self.c.setLineWidth(4)
        self.c.line(x * IN, Y(base + 0.22), (x + w) * IN, Y(base + 0.22))
        return base + 0.62

    # ----- header -------------------------------------------------------
    def header(self) -> float:
        H = 6.45
        self.rect(0, 0, PW, H, fill=BLUE)
        self.rect(0, H, PW, 0.16, fill=GOLD)
        tw = PW - 0.5 - 5.0 - 0.4 - M                        # stop before the team box
        s_title = ParagraphStyle("t", fontName="Arial-Bold", fontSize=72, leading=82, textColor=WHITE)
        y = self.para("Ethereum DApp Trend Analysis<br/>and Popularity Prediction", M, 0.80, tw, s_title)
        s_auth = ParagraphStyle("a", fontName="Arial", fontSize=48, leading=58, textColor=WHITE)
        y = self.para("Anishwar Chakraborty \u00b7 Austin Lee \u00b7 Ting-Yu Kao<br/>"
                      "William Chen \u00b7 Ved Mistry \u00b7 Victor Wu", M, y + 0.22, tw, s_auth)
        base = max(y + 0.80, 5.90)                           # below the 5 in team box
        self.text("Advisor: Prof. Faisal Nawab", M, base, 48, "Arial-Bold", GOLD)
        self.text("Master of Data Science \u00b7 UC Irvine", PW - M, base, 34, "Arial", WHITE, "r")
        assert base - 34 * 0.716 / IN > 0.5 + 5.0 + 0.05, "affiliation touches the team box"
        self.team_box()
        assert base + 0.25 < H, "header text overflows the band"
        return H + 0.16

    def team_box(self):
        """MDS rule: 5 in white square, black border, top-right, bold black sans ~1.5 in letters."""
        x, y, s = PW - 0.5 - 5.0, 0.5, 5.0
        self.rect(x, y, s, s, fill=WHITE, stroke=BLACK, lw=6)
        parts = self.team.split()
        size = 144                                           # cap height 144*0.716 = 1.43 in
        cap = size * 0.716 / IN
        if len(parts) == 2:
            gap = 0.55
            top = y + (s - (2 * cap + gap)) / 2
            self.text(parts[0], x + s / 2, top + cap, size, "Arial-Bold", BLACK, "c")
            self.text(parts[1], x + s / 2, top + 2 * cap + gap, size, "Arial-Bold", BLACK, "c")
        else:
            self.text(self.team, x + s / 2, y + (s + cap) / 2, size, "Arial-Bold", BLACK, "c")

    # ----- figures -----------------------------------------------------
    def funnel(self, x, y, w) -> float:
        rows = [(1816, "registry apps (DeFiLlama)"), (676, "mapped to 544,296 contracts"),
                (622, "with on-chain activity"), (547, "with a 12-month outcome"),
                (512, "modeled (2020\u201324 launches)")]
        rh, lab = 0.64, 1.55                                 # row height, number column
        maxw = w - lab
        for i, (n, t) in enumerate(rows):
            yy = y + i * rh
            last = i == len(rows) - 1
            self.text(f"{n:,}", x + lab - 0.2, yy + 0.46, 32, "Arial-Bold", BLUE, "r")
            self.text(t, x + lab, yy + 0.30, 26, "Arial-Bold" if last else "Arial", INK)
            self.rect(x + lab, yy + 0.44, maxw, 0.13, fill=BLUE_TINT)
            self.rect(x + lab, yy + 0.44, maxw * n / rows[0][0], 0.13, fill=BLUE)
        return y + len(rows) * rh - 0.1

    def trajectories(self, x, y, w, h) -> float:
        """Median launch-aligned wallets / own peak, flash-and-fade vs slow-build clusters."""
        traj = {r["slug"]: [float(r[f"m{i}"]) for i in range(24)]
                for r in csv.DictReader(open(os.path.join(ROOT, "eda/tables/03_trajectories_normalized.csv")))}
        groups = {"flash": [], "slow": []}
        for r in csv.DictReader(open(os.path.join(ROOT, "eda/tables/trajectory_clusters.csv"))):
            groups["flash" if r["cluster_name"] == "flash_fade" else "slow"].append(traj[r["slug"]])
        med = {k: [statistics.median(v[i] for v in vs) for i in range(24)] for k, vs in groups.items()}
        n_f, n_s = len(groups["flash"]), len(groups["slow"])

        c = self.c
        px, pw = x + 1.25, w - 1.45                          # plot area
        py, ph = y + 0.2, h - 1.05
        ymax = 0.70
        X_ = lambda m: px + pw * m / 23
        Yv = lambda v: py + ph * (1 - v / ymax)
        c.setLineWidth(1.5)
        for v in (0, 0.2, 0.4, 0.6):
            c.setStrokeColor(LIGHT if v else RULE)
            c.line(px * IN, Y(Yv(v)), (px + pw) * IN, Y(Yv(v)))
            self.text(f"{int(v * 100)}%", px - 0.15, Yv(v) + 0.11, 24, color=GREY, anchor="r")
        for m in (0, 6, 12, 18, 23):
            self.text(str(m), X_(m), py + ph + 0.42, 24, color=GREY, anchor="c")
        self.text("Months since launch", px + pw / 2, py + ph + 0.85, 24, color=GREY, anchor="c")
        c.saveState(); c.translate((x + 0.30) * IN, Y(py + ph / 2)); c.rotate(90)
        c.setFont("Arial", 24); c.setFillColor(GREY); c.drawCentredString(0, 0, "Wallets, % of own peak")
        c.restoreState()
        for k, col in (("flash", GREY), ("slow", BLUE)):
            p = c.beginPath()
            for m, v in enumerate(med[k]):
                (p.moveTo if m == 0 else p.lineTo)(X_(m) * IN, Y(Yv(v)))
            c.setStrokeColor(col); c.setLineWidth(7); c.setLineJoin(1); c.setLineCap(1)
            c.drawPath(p, stroke=1, fill=0)
        share_f = round(100 * n_f / (n_f + n_s))
        self.text("Flash and fade", X_(23), Yv(0.30), 26, "Arial-Bold", GREY, "r")
        self.text(f"{n_f} apps ({share_f}%)", X_(23), Yv(0.30) + 0.38, 26, "Arial", GREY, "r")
        self.text(f"Slow build: {n_s} apps ({100 - share_f}%)", X_(23), Yv(0.69), 26, "Arial-Bold", BLUE, "r")
        return y + h

    def found(self, x, y, w) -> float:
        """Icon array: successes found among the 9 on unseen 2024 launches."""
        rows = [("Month 3", 4, "4 of 9"), ("Month 6", 8, "8 of 9")]
        lab = pdfmetrics.stringWidth("Month 6", "Arial-Bold", 30) / IN + 0.3
        cnt = pdfmetrics.stringWidth("8 of 9", "Arial-Bold", 30) / IN
        step = (w - lab - cnt - 0.3) / 9                     # circles fill what is left
        d = step * 0.80
        for i, (t, k, s) in enumerate(rows):
            yy = y + i * 0.85
            self.text(t, x, yy + 0.47, 30, "Arial-Bold", INK)
            for j in range(9):
                cx = x + lab + j * step + d / 2
                self.c.setLineWidth(4); self.c.setStrokeColor(BLUE)
                self.c.setFillColor(BLUE if j < k else WHITE)
                self.c.circle(cx * IN, Y(yy + 0.30), d / 2 * IN, stroke=1, fill=1)
            self.text(s, x + w, yy + 0.47, 30, "Arial-Bold", BLUE if k > 5 else GREY, "r")
        return y + 0.85 + 0.62

    def pair_bars(self, x, y, w, rows, maxv, lab=3.45) -> float:
        """rows: (label, value, highlighted?)"""
        bh, gap = 0.48, 0.12
        bw_max = w - lab - 1.25
        for i, (t, v, hi) in enumerate(rows):
            yy = y + i * (bh + gap)
            self.text(t, x + lab - 0.15, yy + bh - 0.11, 26, "Arial", INK, "r")
            bw = bw_max * v / maxv
            self.rect(x + lab, yy, bw, bh, fill=BLUE if hi else LIGHT)
            self.text(f"{v}%", x + lab + bw + 0.12, yy + bh - 0.10, 28, "Arial-Bold", BLUE if hi else GREY)
        return y + len(rows) * (bh + gap) - gap

    def qa_list(self, x, y, w, rows, sw=3.0) -> float:
        """Six-question overview: big stat on the left, question + answer on the right."""
        for i, (q, stat, ans) in enumerate(rows):
            if i:
                self.c.setStrokeColor(LIGHT); self.c.setLineWidth(1.5)
                self.c.line(x * IN, Y(y), (x + w) * IN, Y(y))
                y += 0.14
            self.text(stat, x, y + 0.60, 40, "Arial-Bold", BLUE)
            self.text(q, x + sw, y + 0.28, 24, "Arial-Bold", GREY)
            yb = self.para(ans, x + sw, y + 0.36, w - sw)
            y = max(y + 0.74, yb) + 0.14
        return y - 0.14

    def qr(self, url, x, y, size):
        q = segno.make(url, error="m")
        mat = list(q.matrix); n = len(mat)
        mod = size / (n + 8)                                 # 4-module quiet zone each side
        self.rect(x, y, size, size, fill=WHITE)
        self.c.setFillColor(BLACK)
        for r, row in enumerate(mat):
            for cidx, v in enumerate(row):
                if v:
                    self.c.rect((x + (cidx + 4) * mod) * IN, Y(y + (r + 5) * mod),
                                mod * IN + 0.2, mod * IN + 0.2, stroke=0, fill=1)

    # ----- table -------------------------------------------------------
    def score_table(self, x, y, w) -> float:
        hdr = ParagraphStyle("th", fontName="Arial-Bold", fontSize=26, leading=30, textColor=WHITE)
        cell = ParagraphStyle("td", fontName="Arial", fontSize=28, leading=32, textColor=INK)
        num = ParagraphStyle("tn", parent=cell, alignment=2)
        numh = ParagraphStyle("tnh", parent=hdr, alignment=2)
        rows = [("Early size only (baseline)", "0.61", "0.64"),
                ("Pooled AR forecaster", "<b>0.63</b>", "0.66"),
                ("Boosted panel forecaster", "0.59", "<b>0.74</b>"),
                ("<b>v3 ensemble (final)</b>", "<b>0.60</b>", "<b>0.72</b>")]
        data = [[Paragraph("Model (PR-AUC)", hdr), Paragraph("Month 3", numh), Paragraph("Month 6", numh)]]
        data += [[Paragraph(a, cell), Paragraph(b, num), Paragraph(c, num)] for a, b, c in rows]
        cw = [w - 2 * 1.75, 1.75, 1.75]
        t = Table(data, colWidths=[v * IN for v in cw])
        t.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), "Arial"), ("TEXTCOLOR", (0, 0), (-1, -1), INK),
            ("BACKGROUND", (0, 0), (-1, 0), BLUE),
            ("BACKGROUND", (0, -1), (-1, -1), BLUE_TINT),
            ("LINEBELOW", (0, 1), (-1, -2), 1, LIGHT),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
            ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ]))
        _, h = t.wrap(w * IN, 1e6)
        t.drawOn(self.c, x * IN, Y(y) - h)
        return y + h / IN

    def news_card(self, x, y, w) -> float:
        """News-sentiment pipeline: one real headline as scored by our scorer."""
        pad = 0.28
        s_lab = ParagraphStyle("nl", fontName="Arial-Bold", fontSize=28, leading=34, textColor=BLUE)
        s_q = ParagraphStyle("nq", fontName="Arial-Italic", fontSize=28, leading=34, textColor=INK)
        s_tag = ParagraphStyle("nt", fontName="Arial-Bold", fontSize=26, leading=32, textColor=INK)
        lab = "News sentiment: 87,330 articles → 16 features"
        qt = ("“North Korean hackers are creating memecoins to wash loot from "
              "$6.3 billion Binance hack”")
        tag = "Bearish · impact 5.8/10 · hack · 7 articles = 1 event"
        note = ("Scored for tone and impact; only articles before the prediction date are "
                "used. Tone tracks ETH returns (r = 0.36).")
        iw = w - 2 * pad - 0.16
        h = (pad + self.para_h(lab, iw, s_lab) + 0.12 + self.para_h(qt, iw, s_q) + 0.10
             + self.para_h(tag, iw, s_tag) + 0.15 + self.para_h(note, iw, S_CAP) + pad)
        self.rect(x, y, w, h, fill=BLUE_TINT)
        self.rect(x, y, 0.16, h, fill=BLUE)
        ix = x + 0.16 + pad
        yy = self.para(lab, ix, y + pad, iw, s_lab)
        yy = self.para(qt, ix, yy + 0.12, iw, s_q)
        yy = self.para(tag, ix, yy + 0.10, iw, s_tag)
        self.para(note, ix, yy + 0.15, iw, S_CAP)
        return y + h

    # ----- page --------------------------------------------------------
    def build(self) -> dict:
        P = self
        log = {}
        top = self.header() + 0.75
        SEC = 0.60                                           # gap between sections

        # ===== left column: 1 Introduction, 2 Data and Methods, 3 Six questions
        y = P.heading(1, "Introduction", X1, top, COLW)
        y = P.para("Ethereum records every transaction on a public ledger, so we can follow "
                   "decentralized apps (DApps) from launch to decline. DEX apps alone draw "
                   "<b>657K–1.14M</b> wallets a month, yet most apps do not last.", X1, y, COLW)
        q = "Can an app’s first 3 or 6 months predict its users at months 10–12?"
        qh = 0.28 + 0.62 + P.para_h(q, COLW - 0.75) + 0.28
        y += 0.32
        P.rect(X1, y, COLW, qh, fill=BLUE_TINT)
        P.rect(X1, y, 0.16, qh, fill=GOLD)
        P.text("Which DApps last?", X1 + 0.45, y + 0.28 + 0.48, 44, "Arial-Bold", BLUE)
        P.para(q, X1 + 0.45, y + 0.28 + 0.62, COLW - 0.75)
        y += qh

        y = P.heading(2, "Data and Methods", X1, y + SEC, COLW)
        y = P.funnel(X1, y + 0.05, COLW)
        y = P.para("<b>Fig. 1.</b> Apps kept at each step; off-chain adds 87,330 news articles.", X1, y + 0.12, COLW, S_CAP)
        y = P.bullets([
            "<b>Success:</b> 1,000+ wallets at months 10–12 and 25% of early peak; "
            "15 cutoffs tested.",
            "<b>Features:</b> 27 on-chain, 16 news, 4 project flags, from the first 3 or 6 "
            "months only.",
            "<b>Fair test:</b> train on earlier launch years, test on later ones "
            "(396 apps, 63 successes).",
        ], X1, y + 0.25, COLW, gap=0.10)
        y = P.news_card(X1, y + 0.35, COLW)

        y = P.heading(3, "Six Questions, Six Answers", X1, y + SEC, COLW)
        y = P.qa_list(X1, y + 0.02, COLW, [
            ("Q1 · Which categories grow?", "DEX", "the only clearly growing category"),
            ("Q2 · Which apps last?", "68%", "of apps that took off flash and fade"),
            ("Q3 · How concentrated is activity?", "70–80%",
             "of wallets go to the top 10 apps"),
            ("Q4 · How fast do winners grow?", "1 vs 2 mo",
             "to 1,000 wallets, flash vs. lasting"),
            ("Q5 · Do users come back?", "13–28%", "of wallets return the next month"),
            ("Q6 · What comes before take-off?", "46–50%",
             "monthly retention of lasting apps"),
        ])
        log["left bottom"] = round(y, 2)

        # ===== right column: 4 Flash and fade, 5 Prediction, 6 What else, 7 Conclusions
        y = P.heading(4, "Most Apps Flash and Fade", X2, top, COLW)
        y = P.trajectories(X2, y + 0.05, COLW, 4.3)
        y = P.para("<b>Fig. 2.</b> Median wallets by month since launch (share of own peak), "
                   "170 apps that reached 1,000 wallets. Flash apps keep about 6%.",
                   X2, y + 0.10, COLW, S_CAP)

        y = P.heading(5, "Month 6 Finds the Winners", X2, y + SEC, COLW)
        y = P.score_table(X2, y + 0.05, COLW)
        y = P.para("<b>Early size alone is hard to beat.</b> v3 averages forecasters and classifiers, "
                   "then calibrates into fail / unsure / success. PR-AUC over 15 success "
                   "definitions; random guessing scores 0.16.",
                   X2, y + 0.10, COLW, S_CAP)
        y = P.found(X2, y + 0.30, COLW)
        y = P.para("<b>Fig. 3.</b> Successes found among 9 in unseen 2024 launches. Month 3 "
                   "“likely fail” calls are 98% right; month 6 confident calls 95%.",
                   X2, y, COLW, S_CAP)

        y = P.heading(6, "What Else Matters", X2, y + SEC, COLW)
        y = P.qa_list(X2, y + 0.02, COLW, [
            ("Press before launch (p < 0.001)", "45% vs 12%", "of apps last, with vs. without"),
            ("After the Terra crash, May 2022", "33% → 19%",
             "size’s share of model weight"),
            ("Same period", "17% → 33%", "stickiness’s share of weight"),
            ("After Dencun, Mar 2024 (cheaper layer-2)", "21% → 30%",
             "market context’s share of weight"),
        ], sw=3.75)
        y = P.para("Audits, open source and verified contracts show no link (p &gt; 0.3); "
                   "news tone added accuracy only within noise.", X2, y + 0.12, COLW, S_CAP)

        y = P.heading(7, "Conclusions", X2, y + SEC, COLW)
        y = P.bullets([
            "<b>Apps that start big last;</b> early size predicts best.",
            "<b>Judge at month 6:</b> month 3 misses half the winners.",
            "<b>Watch who comes back</b>, especially after shocks.",
            "<b>Off-chain adds little;</b> only pre-launch press helps.",
        ], X2, y, COLW, gap=0.08)
        log["right bottom"] = round(y, 2)

        log["slack left/right"] = (round(BOTTOM - log["left bottom"], 2),
                                   round(BOTTOM - log["right bottom"], 2))
        self.c.showPage(); self.c.save()
        return log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default="MDS 09", help='team number, e.g. "MDS 09"')
    ap.add_argument("--netid", default="UCINETID", help="UCI username for the file name")
    ap.add_argument("--out", default=os.path.join(ROOT, "poster"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, f"{a.netid}@uci.edu-24x36.pdf")
    log = Poster(path, a.team).build()
    for k, v in log.items():
        print(f"{k}: {v}")
    print("wrote", path)


if __name__ == "__main__":
    main()
