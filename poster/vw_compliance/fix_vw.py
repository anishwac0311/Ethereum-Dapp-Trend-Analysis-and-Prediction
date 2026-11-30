"""Make the team's VW_v3 poster compliant with the MDS / print-shop / design-guide rules while keeping
its design: same panels, colours, charts, figures and wording (typos and placeholders fixed).

Input is the group-flattened copy (flat.pptx) so every shape has absolute slide coordinates.
"""
import copy, os, sys
import segno
from lxml import etree
from PIL import ImageFont
from pptx import Presentation
from pptx.util import Emu, Inches

SRC, OUT, QR_PNG = sys.argv[1], sys.argv[2], sys.argv[3]
E = 914400
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
q = lambda t: "{%s}%s" % (A, t)

prs = Presentation(SRC)
slide = prs.slides[0]
S = {sh.shape_id: sh for sh in slide.shapes}
log = []


def geo(i, x=None, y=None, w=None, h=None):
    sh = S[i]
    if x is not None: sh.left = Emu(round(x * E))
    if y is not None: sh.top = Emu(round(y * E))
    if w is not None: sh.width = Emu(round(w * E))
    if h is not None: sh.height = Emu(round(h * E))


def box(i):
    sh = S[i]
    return sh.left / E, sh.top / E, sh.width / E, sh.height / E


def ids_in(lo, hi):
    return [i for i in S if lo <= i <= hi]


def move(ids, dx=0.0, dy=0.0):
    for i in ids:
        x, y, _, _ = box(i)
        geo(i, x + dx, y + dy)


def top_of(ids):
    return min(box(i)[1] for i in ids)


def bottom_of(ids):
    return max(box(i)[1] + box(i)[3] for i in ids)


def rprs(sh):
    el = sh._element
    return list(el.iter(q("rPr"))) + list(el.iter(q("endParaRPr"))) + list(el.iter(q("defRPr")))


def set_size(i, pt, only=None):
    for r in rprs(S[i]):
        if only is None or (r.get("sz") and int(r.get("sz")) in only):
            r.set("sz", str(int(pt * 100)))


FONT_MAP = {"Arial Black": "Arial", "Cambria Math": "Georgia", "+mj-lt": "Arial", "Dubai Light": "Georgia",
            "Times New Roman": "Georgia"}


def fix_fonts(sh):
    for tag in ("latin", "ea", "cs", "sym"):
        for f in sh._element.iter(q(tag)):
            t = f.get("typeface")
            if t in FONT_MAP:
                f.set("typeface", FONT_MAP[t])
                for a in ("panose", "pitchFamily", "charset"):
                    if a in f.attrib: del f.attrib[a]


def set_paras(i, paras, size=None, keep_first_ppr=True):
    """Replace the text of shape i. paras: list of lists of (text, bold) runs. Run/paragraph
    formatting is cloned from the shape's first run and paragraph so the look is unchanged."""
    sh = S[i]
    body = sh._element.find(".//" + "{%s}txBody" % P)
    ps = body.findall(q("p"))
    ppr_t = ps[0].find(q("pPr"))
    r0 = sh._element.find(".//" + q("r"))
    rpr_t = r0.find(q("rPr"))
    for p in ps: body.remove(p)
    for runs in paras:
        p = etree.SubElement(body, q("p"))
        if ppr_t is not None: p.append(copy.deepcopy(ppr_t))
        for item in runs:
            if item == "BR":
                p.append(etree.Element(q("br"))); p[-1].append(copy.deepcopy(rpr_t)); continue
            t, b = item
            r = etree.SubElement(p, q("r"))
            rp = copy.deepcopy(rpr_t)
            for a in ("err", "dirty"):
                if a in rp.attrib: del rp.attrib[a]
            rp.set("b", "1" if b else "0")
            if size: rp.set("sz", str(int(size * 100)))
            r.append(rp)
            etree.SubElement(r, q("t")).text = t


def para_runs_bulleted(i):
    """Return the shape's paragraphs as [(pPr, [(text, bold)])]."""
    out = []
    for p in S[i]._element.iter(q("p")):
        runs = [(r.find(q("t")).text or "", r.find(q("rPr")).get("b") == "1") for r in p.findall(q("r"))]
        out.append(runs)
    return out


# ---------- text measurement (PowerPoint wraps on word boundaries; line = size * k * lnSpc)
FD = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
FF = {("Georgia", 0): "georgia.ttf", ("Georgia", 1): "georgiab.ttf", ("Arial", 0): "arial.ttf",
      ("Arial", 1): "arialbd.ttf"}
LH = {"Georgia": 1.136, "Arial": 1.15}


def text_h(paras, face, pt, width, lnspc=1.0, spc_after_pt=0.0, indent=0.0):
    fonts = {b: ImageFont.truetype(os.path.join(FD, FF[(face, b)]), int(pt * 10)) for b in (0, 1)}
    lines = 0
    for runs in paras:
        words = []
        for t, b in runs:
            for k, w in enumerate(t.split(" ")):
                if w: words.append((w, int(b)))
        x, n = 0.0, 1
        space = fonts[0].getlength(" ") / 10 / 72
        for w, b in words:
            ww = fonts[b].getlength(w) / 10 / 72
            if x > 0 and x + space + ww > width - indent:
                n += 1; x = ww
            else:
                x += (space if x > 0 else 0) + ww
        lines += n
    return lines * pt * LH[face] * lnspc / 72 + len(paras) * spc_after_pt / 72


# ============================================================ page-wide fixes
# 1. no background: hide the template's master graphics (side strips, footer template text)
slide._element.set("showMasterSp", "0")
# 2. two typefaces only (Georgia + Arial): Arial Black, Cambria Math, theme-major -> Arial / Georgia
for sh in slide.shapes:
    fix_fonts(sh)
# 3. duplicate, hidden "Fig. 4" caption behind the weights chart
dup = S.pop(731)._element; dup.getparent().remove(dup)

# ============================================================ header (title band)
HB = 5.0                                         # band height = team box height
geo(61, 0, 0, 36, HB)
# UC seal fully on the page (was cut off by the top edge): 4.0 in, 200 dpi
geo(97, 0.75, (HB - 4.0) / 2, 4.0, 4.0)
# MDS team box: exactly 5 in, top-right corner; border (3 pt) drawn inside the page edge
half = 1.5 / 72
geo(12, 36 - 5 + half, half, 5 - 2 * half, 5 - 2 * half)
bp = S[12]._element.find(".//" + q("bodyPr"))
for a, v in (("lIns", "0"), ("rIns", "0"), ("tIns", "0"), ("bIns", "0"), ("anchor", "ctr")):
    bp.set(a, v)
# title: Georgia bold 54 pt (was Cambria Math), at least 0.5 in from the top edge
for sb in S[62]._element.iter(q("spcBef")):
    sb.getparent().remove(sb)
geo(62, 4.95, 0.62, 26.0, 1.05)
# authors 48 pt (two balanced lines), advisor line unchanged
set_paras_auth = [[("Anishwar Chakraborty, Austin Lee, Ting-Yu Kao,", False), "BR",
                   ("William Chen, Ved Mistry, Victor Wu", False)]]
auth = S[20]._element
ps = auth.findall(".//" + q("p"))
adv_p = copy.deepcopy(ps[1])
set_paras(20, set_paras_auth, size=48)
auth.find(".//" + "{%s}txBody" % P).append(adv_p)
geo(20, 4.95, 1.72, 26.0, 2.75)

# ============================================================ body columns
TOP, BOT = HB + 0.3, 24 - 0.55                   # 0.5 in print-safe margin + half the 3 pt border
COLX = [(0.55, 8.85), (9.6, 17.7), (27.5, 7.95)] # 0.55 in side margins, 0.2 in gutters
TAB = 1.0


def panel(bg, tab, x, y, w, h):
    geo(bg, x, y, w, h)
    geo(tab, x, y, w, TAB)
    set_size(tab, 48)
    for r in rprs(S[tab]):
        r.set("b", "1")              # typeface kept as designed (Arial Black was mapped to Arial above)


# ---------------- column 1: Introduction + Methods
x1, w1 = COLX[0]
dx1 = x1 - 0.23
intro = [[("Ethereum is a major cryptocurrency worth over $200 billion. Users spend it in "
           "decentralized applications (DApps) that offer services and games. Every transaction is on "
           "a public ledger, so an app’s success can be followed from launch to its end. We explore "
           "which DApps survive and whether we can predict an app’s users a year after launch.", False)]]
methods = [[("We collected 1,816 apps from DeFiLlama, kept those active in our time frame, added "
             "sentiment from 7,075 app mentions in 87,330 news articles, and tested 15 success "
             "definitions with lookback training.", False)]]
set_paras(25, intro, size=30)
set_paras(597, methods, size=30)
tw = w1 - 0.5
# line counts measured on the PowerPoint render (8 and 5 lines; 30 pt Georgia at 110 % = 0.535 in/line)
hi = 8 * 0.535 + 0.15
hm = 5 * 0.535 + 0.15

y = TOP
ti = y + TAB + 0.12
geo(25, x1 + 0.25, ti, tw, hi)
ib = ti + hi + 0.12
panel(70, 2, x1, y, w1, ib - y)

y = ib + 0.22
mt = y + TAB + 0.12
geo(597, x1 + 0.25, mt, tw, hm)
# ---------- figure captions: each directly under its own figure, one style for all
# (Georgia 20 pt like the body, bold "Fig. N."); the separate "Fig. N" labels above figures go
from pptx.dml.color import RGBColor
CAP_LH = 0.335                                   # 20 pt Georgia line in PowerPoint
fg = ImageFont.truetype(os.path.join(FD, "georgia.ttf"), 200)
fgb = ImageFont.truetype(os.path.join(FD, "georgiab.ttf"), 200)
CAPS = {1: "Filtering to obtain apps that we can train on complete data.",
        2: "Defining “success” as wallets at months 10–12 × share of early peak. "
           "Main definition used is colored dark blue.",
        3: "Train on earlier years (light), test on the next (dark). “R1” represents a training round.",
        4: "27 on-chain, 16 news and 4 project-flag features from the first 3 or 6 months feed the final model.",
        5: "Median wallets by month since launch, 170 apps that reached 1,000 wallets.",
        6: "Scored for tone and impact, using only articles before the prediction date. "
           "Tone tracks ETH returns (r = 0.36).",
        7: "PR-AUC over 15 success definitions: early size alone is hard to beat.",
        8: "Share of model weight: after Terra (May 2022) stickiness beats size; after Dencun "
           "(Mar 2024) market context rises."}


def cap_h(num, w):
    words = [(t, fgb) for t in f"Fig. {num}.".split()] + [(t, fg) for t in CAPS[num].split()]
    sp = fg.getlength(" ") / 10 / 72
    x, n = 0.0, 1
    for t, f in words:
        ww = f.getlength(t) / 10 / 72
        if x > 0 and x + sp + ww > w * 0.95:
            n += 1; x = ww
        else:
            x += (sp if x > 0 else 0) + ww
    return n * CAP_LH + 0.04


def caption(num, x, y, w):
    h = cap_h(num, w)
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tb.name = f"Caption Fig. {num}"
    tf = tb.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    for t, bold in ((f"Fig. {num}.", True), (" " + CAPS[num], False)):
        r = p.add_run(); r.text = t
        r.font.name = "Georgia"; r.font.size = Emu(20 * 12700); r.font.bold = bold
        r.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    return y + h


def drop(i):
    el = S.pop(i)._element; el.getparent().remove(el)


for i in (591, 593, 595, 683, 794, 796, 798, 802, 560, 605, 735):   # old labels + caption blocks
    drop(i)

# ---------------- column 1 figures
fig1 = ids_in(414, 452)
r0 = min(box(i)[1] for i in fig1 if S[i].name.startswith("Text")) - 0.05
for i in fig1:
    kk = int((box(i)[1] - r0) // 0.56)          # row index: rows a little closer (0.56 -> 0.50 in)
    geo(i, y=box(i)[1] - kk * 0.06)
shift24 = box(522)[1] - box(514)[1]              # '24 cells sit one row lower than '20-'23
geo(510, y=box(502)[1])                          # '24 header in line with '20
for i in (522, 534, 546, 558):                   # its four cells -> rows R1-R4 (dark one in R4)
    geo(i, y=box(i)[1] - shift24)
fig2 = [13] + ids_in(456, 500)
fig3 = ids_in(502, 558)
fig23 = fig2 + fig3
move(fig1, dx1, 0); move(fig23, dx1 - 0.07, 0)
cx1, cr1 = x1 + 0.25, x1 + w1 - 0.25
c2x, c3x = cx1, 5.15
h1, h2, h3 = cap_h(1, cr1 - cx1), cap_h(2, 4.88 - c2x), cap_h(3, cr1 - c3x)
f1h = bottom_of(fig1) - top_of(fig1)
off2 = bottom_of(fig2) - top_of(fig23); off3 = bottom_of(fig3) - top_of(fig23)
used = hm + 0.1 + f1h + 0.08 + h1 + 0.25 + max(off2, off3) + 0.08 + max(h2, h3)
spare = (BOT - 0.2) - mt - used
print(f"intro bottom {ib:.2f}; methods spare {spare:.2f} in")
g = max(spare, 0) / 3
yy = mt + hm + 0.1 + g
move(fig1, 0, yy - top_of(fig1))
yy = caption(1, cx1, bottom_of(fig1) + 0.08, cr1 - cx1) + 0.25 + g
move(fig23, 0, yy - top_of(fig23))
yc = max(bottom_of(fig2), bottom_of(fig3)) + 0.08     # Fig. 2 and Fig. 3 captions on one line-up
caption(2, c2x, yc, 4.88 - c2x)
caption(3, c3x, yc, cr1 - c3x)
panel(73, 3, x1, y, w1, BOT - y)

# ---------------- column 2: Results
x2, w2 = COLX[1]
dx2 = x2 - 9.44
panel(76, 10, x2, TOP, w2, BOT - TOP)
cx2, cr2 = x2 + 0.3, x2 + w2 - 0.3
flow = ids_in(709, 729)
rowB = [603, 655] + ids_in(659, 679)
rowC = [733, 805] + ids_in(737, 785)
H5, H7, H8 = 4.3, 4.1, 3.4
geo(603, h=H5); geo(733, h=H7); geo(787, h=H8)
for blk in (flow, rowB, rowC, [787]):
    move(blk, dx2, 0)
hl = ids_in(659, 679)
# heights of each row (figure + caption) to share the spare space evenly
tx_, _, tw_, _ = box(603); hx_, _, hw_, _ = box(659)
pxl, _, pw_, _ = box(733); wx_, _, ww_, _ = box(787)
hA = (bottom_of(flow) - top_of(flow)) + 0.1 + cap_h(4, cr2 - cx2)
hB = (max(bottom_of([603]), bottom_of(hl)) - top_of(rowB)) + 0.1 + max(cap_h(5, tw_), cap_h(6, hw_))
hC = max(bottom_of([733]) + 0.1 + cap_h(7, pw_ + 1.3), bottom_of(rowC)) - top_of(rowC)
hD = H8 + 0.1 + cap_h(8, ww_)
y0 = TOP + TAB + 0.15
spare2 = (BOT - 0.2) - y0 - (hA + hB + hC + hD)
print(f"results spare {spare2:.2f} in")
g2 = max(spare2, 0) / 3
move(flow, 0, y0 - top_of(flow))
yy = caption(4, cx2, bottom_of(flow) + 0.1, cr2 - cx2) + g2
move(rowB, 0, yy - top_of(rowB))
cy_ = max(bottom_of([603]), bottom_of(hl)) + 0.1
yy = max(caption(5, tx_, cy_, tw_), caption(6, hx_, cy_, hw_)) + g2
move(rowC, 0, yy - top_of(rowC))
ax, ay, aw, ah = box(805); cx, cy, cw, ch = box(733)
geo(805, y=cy + ch / 2 - ah / 2)                 # arrow stays centred on the PR-AUC chart
yy = max(caption(7, pxl, bottom_of([733]) + 0.1, pw_ + 1.3), bottom_of(rowC)) + g2
geo(787, y=yy)
caption(8, wx_, yy + H8 + 0.1, ww_)
# headline chips: 18 pt -> 20 pt, chips widened to fit the larger text
chips = [(665, 667), (669, 671), (673, 675), (677, 679)]
fa = ImageFont.truetype(os.path.join(FD, "arialbd.ttf"), 200)
cx0 = box(665)[0]
for bg, tx in chips:
    set_size(tx, 20)
    txt = S[tx].text_frame.text
    cw_ = fa.getlength(txt) / 10 / 72 + 0.34
    bx, by, _, bh = box(bg)
    geo(bg, cx0, by, cw_, 0.46)
    geo(tx, cx0, by + 0.04, cw_, 0.38)
    tb = S[tx]._element.find(".//" + q("bodyPr"))
    for a in ("lIns", "rIns", "tIns", "bIns"): tb.set(a, "0")
    cx0 += cw_ + 0.12
log.append(f"chips end at x={cx0 - 0.12:.2f} (headline box ends {box(659)[0] + box(659)[2]:.2f})")

# ---------------- column 3: Conclusions + References (+ QR)
x3, w3 = COLX[2]
paras = para_runs_bulleted(599)
for r in rprs(S[599]):
    if r.get("sz"): r.set("sz", "3000")
ct = TOP + TAB + 0.12
cw3 = w3 - 0.3
hc = text_h(paras, "Georgia", 30, cw3 - 0.2 - 0.31, 1.0, 6) + 0.25
geo(599, x3 + 0.15, ct, cw3, hc)
cb = ct + hc + 0.15
panel(80, 4, x3, TOP, w3, cb - TOP)

ry = cb + 0.25
panel(106, 9, x3, ry, w3, BOT - ry)
for t in S[9]._element.iter(q("t")):
    t.text = "References"
# references go into the old Contributions panel's own text body (Georgia, dark grey)
refs = [[("[1] Szabo & Huberman (2010). ", False), ("Communications of the ACM", False), (" 53(8).", False)],
        [("[2] Wu et al. (2019). arXiv:1902.04969.", False)],
        [("[3] B\u00e4rtl (2023). Frontiers in Blockchain.", False)],
        [("[4] Arvanitou et al. (2024). Information and Software Technology.", False)],
        [("Data: ", True), ("DeFiLlama, AWS Public Blockchain Data, Cointelegraph, The Block, "
                            "Ethereum Foundation blog.", False)]]
set_paras(106, refs, size=24)
bp = S[106]._element.find(".//" + q("bodyPr"))
bp.set("tIns", str(round((TAB + 0.15) * E))); bp.set("lIns", str(round(0.25 * E))); bp.set("rIns", str(round(0.25 * E)))
for ppr in S[106]._element.iter(q("pPr")):
    ppr.set("marL", str(round(0.42 * E))); ppr.set("indent", str(round(-0.42 * E)))
    for s in ppr.findall(q("spcBef")) + ppr.findall(q("spcAft")):
        s.find(q("spcPts")).set("val", "300")
hr = text_h(refs, "Georgia", 24, w3 - 0.5 - 0.42, 1.0, 10)
log.append(f"references text height {hr:.2f}")

# bottom of the References panel: QR code on the left, team photos (3 x 2) on the right
from pptx.dml.color import RGBColor
BLUE_ = RGBColor(0x00, 0x66, 0xA9)
zb = BOT - 0.15                                  # bottom of the usable panel area
qs = 2.5
segno.make("https://ethereum-dapp-trends.vercel.app/", error="m").save(QR_PNG, scale=18, border=2)
cap_hq = 0.80                                    # two lines of 24 pt
qx, qy = x3 + 0.25, zb - cap_hq - 0.08 - qs
pic = slide.shapes.add_picture(QR_PNG, Inches(qx), Inches(qy), Inches(qs), Inches(qs))
pic.name = "QR code: live dashboard"
pic._element.find(".//" + "{%s}cNvPr" % P).set("descr", "QR code linking to the live dashboard at ethereum-dapp-trends.vercel.app")
cap = slide.shapes.add_textbox(Inches(qx - 0.15), Inches(qy + qs + 0.08), Inches(qs + 0.3), Inches(cap_hq))
cap.name = "QR caption"
tf = cap.text_frame; tf.word_wrap = True
tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
p = tf.paragraphs[0]; p.alignment = 2  # centre
r = p.add_run(); r.text = "Scan for the live dashboard"
r.font.size = Emu(24 * 12700); r.font.bold = True; r.font.name = "Georgia"; r.font.color.rgb = BLUE_

TEAM_DIR = os.environ.get("TEAM_DIR")
if TEAM_DIR:
    from PIL import Image as _Im
    team = ["Anishwar", "Austin", "Ting-Yu", "William", "Ved", "Victor"]
    d_, name_h = 1.2, 0.33                       # photo diameter; one line of 20 pt
    pitch = d_ + 0.05 + name_h + 0.12
    gx0, gx1 = qx + qs + 0.35, x3 + w3 - 0.25
    gap = (gx1 - gx0 - 3 * d_) / 2
    gy0 = zb - (2 * pitch - 0.12)
    tmp = os.path.dirname(QR_PNG)
    for k, nm in enumerate(team):
        im = _Im.open(os.path.join(TEAM_DIR, nm + ".png")).convert("RGB")
        mx = round(d_ * 240)                     # keep every photo at or under 240 dpi
        if im.width > mx: im = im.resize((mx, mx), _Im.LANCZOS)
        fp = os.path.join(tmp, f"team_{nm}.png"); im.save(fp)
        row, col = divmod(k, 3)
        px, py = gx0 + col * (d_ + gap), gy0 + row * pitch
        ph = slide.shapes.add_picture(fp, Inches(px), Inches(py), Inches(d_), Inches(d_))
        ph.name = f"Photo: {nm}"
        ph._element.find(".//" + "{%s}cNvPr" % P).set("descr", f"Photo of {nm}")
        ph._element.spPr.find(q("prstGeom")).set("prst", "ellipse")
        ph.line.color.rgb = BLUE_; ph.line.width = Emu(2 * 12700)
        tb = slide.shapes.add_textbox(Inches(px - gap / 2), Inches(py + d_ + 0.05), Inches(d_ + gap), Inches(name_h))
        tb.name = f"Name: {nm}"
        tf = tb.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        pp = tf.paragraphs[0]; pp.alignment = 2
        rr = pp.add_run(); rr.text = nm
        rr.font.name = "Georgia"; rr.font.size = Emu(20 * 12700); rr.font.color.rgb = RGBColor(0x22, 0x22, 0x22)
    log.append(f"team grid top {gy0:.2f}, QR top {qy:.2f} (references text starts {ry + TAB + 0.15:.2f})")
log.append(f"intro panel {TOP:.2f}-{ib:.2f}; conclusions panel {TOP:.2f}-{cb:.2f}")

for sh in slide.shapes:
    if sh.has_chart:
        cs = sh.chart._chartSpace
        for el in cs.iter():
            if el.get("sz") in ("1600", "1800"):
                el.set("sz", "2000")
prs.save(OUT)
print("\n".join(log))
