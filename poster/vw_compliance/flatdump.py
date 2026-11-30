"""Flatten the groups of the VW poster into absolute slide coordinates and dump every shape."""
import sys
from pptx import Presentation
from pptx.util import Emu

E = 914400
src, out = sys.argv[1], sys.argv[2]
prs = Presentation(src)
slide = prs.slides[0]
tree = slide.shapes._spTree
NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p": "http://schemas.openxmlformats.org/presentationml/2006/main"}


def flatten(grp):
    x = grp.find("p:grpSpPr/a:xfrm", NS)
    off, ext = x.find("a:off", NS), x.find("a:ext", NS)
    choff, chext = x.find("a:chOff", NS), x.find("a:chExt", NS)
    ox, oy = int(off.get("x")), int(off.get("y"))
    ex, ey = int(ext.get("cx")), int(ext.get("cy"))
    cx0, cy0 = int(choff.get("x")), int(choff.get("y"))
    cw, ch = int(chext.get("cx")), int(chext.get("cy"))
    sx, sy = ex / cw, ey / ch
    idx = list(tree).index(grp)
    kids = [k for k in grp if k.tag.split("}")[1] in ("sp", "pic", "graphicFrame", "grpSp", "cxnSp")]
    for k in kids:
        kx = k.find("p:spPr/a:xfrm", NS)
        if kx is None:
            kx = k.find("p:xfrm", NS)
        assert kx is not None and not k.tag.endswith("grpSp"), k.tag
        o, e = kx.find("a:off", NS), kx.find("a:ext", NS)
        nx = ox + (int(o.get("x")) - cx0) * sx
        ny = oy + (int(o.get("y")) - cy0) * sy
        o.set("x", str(round(nx))); o.set("y", str(round(ny)))
        e.set("cx", str(round(int(e.get("cx")) * sx))); e.set("cy", str(round(int(e.get("cy")) * sy)))
        # text in a scaled group renders scaled; bake the (vertical) scale into the font sizes
        for r in k.iter("{%s}rPr" % NS["a"], "{%s}endParaRPr" % NS["a"], "{%s}defRPr" % NS["a"]):
            if r.get("sz"):
                r.set("sz", str(int(round(int(r.get("sz")) * min(sx, sy) / 100.0) * 100)))
        tree.insert(idx, k); idx += 1
    tree.remove(grp)


for g in [c for c in tree if c.tag.endswith("}grpSp")]:
    flatten(g)
prs.save(out)

for sh in slide.shapes:
    sizes = sorted({int(r.get("sz")) // 100 for r in sh._element.iter("{%s}rPr" % NS["a"]) if r.get("sz")})
    fonts = sorted({l.get("typeface") for l in sh._element.iter("{%s}latin" % NS["a"])})
    t = sh.text_frame.text[:60].replace("\n", " / ") if sh.has_text_frame else ""
    print(f"{sh.shape_id:>4} {sh.name[:26]:26} x{sh.left / E:6.2f} y{sh.top / E:6.2f} w{sh.width / E:6.2f} "
          f"h{sh.height / E:6.2f} {sizes} {fonts} {t!r}")
