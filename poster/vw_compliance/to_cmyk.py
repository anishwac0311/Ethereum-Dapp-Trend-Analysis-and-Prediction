"""Convert a PowerPoint-exported PDF (DeviceRGB / DeviceGray) to DeviceCMYK for the print shop.

PowerPoint only writes RGB. This rewrites every colour operator (rg/RG/g/G -> k/K), converts the
raster images to CMYK and switches the page's transparency group to CMYK. Fonts, vectors and
layout are untouched.
"""
import sys, zlib
import pikepdf
from pikepdf import Operator, PdfImage
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
pdf = pikepdf.open(src)


def cmyk(r, g, b):
    k = 1 - max(r, g, b)
    if k >= 1 - 1e-9:
        return 0.0, 0.0, 0.0, 1.0
    return (1 - r - k) / (1 - k), (1 - g - k) / (1 - k), (1 - b - k) / (1 - k), k


def fix_stream(obj):
    out, n = [], 0
    for operands, op in pikepdf.parse_content_stream(obj):
        o = str(op)
        if o in ("rg", "RG"):
            c = cmyk(*[float(v) for v in operands])
            out.append(([round(v, 4) for v in c], Operator("k" if o == "rg" else "K"))); n += 1
        elif o in ("g", "G"):
            out.append(([0, 0, 0, round(1 - float(operands[0]), 4)], Operator("k" if o == "g" else "K"))); n += 1
        elif o in ("cs", "CS", "sc", "scn", "SC", "SCN", "sh"):
            raise SystemExit(f"unhandled colour operator {o}")
        else:
            out.append((operands, op))
    data = pikepdf.unparse_content_stream(out)
    if isinstance(obj, pikepdf.Page):
        obj.contents_coalesce()
        obj.obj.Contents.write(data)
    else:
        obj.write(data)
    return n


def fix_image(xobj):
    cs = str(xobj.get("/ColorSpace"))
    if cs == "/DeviceCMYK":
        return
    if cs == "/DeviceRGB" and int(xobj.BitsPerComponent) == 8 and str(xobj.get("/Filter")) == "/FlateDecode":
        w, h = int(xobj.Width), int(xobj.Height)
        im = Image.frombytes("RGB", (w, h), xobj.read_bytes())
        sm = xobj.get("/SMask")
        if sm is not None and "/Matte" in sm:
            # PowerPoint pre-multiplies the colour by alpha over a black matte; undo it so the
            # CMYK data is plain colour, then drop /Matte (it would need CMYK components)
            alpha = Image.frombytes("L", (w, h), sm.read_bytes())
            matte = [float(v) for v in sm.Matte]
            px, pa = im.load(), alpha.load()
            for y in range(h):
                for x in range(w):
                    a = pa[x, y] / 255
                    if 0 < a < 1:
                        px[x, y] = tuple(min(255, max(0, round((c / 255 - m * 255 / 255 * (1 - a)) / a * 255)))
                                         for c, m in zip(px[x, y], matte))
            del sm["/Matte"]
    else:
        im = PdfImage(xobj).as_pil_image()
    if im.mode in ("L", "1"):
        im = Image.merge("CMYK", [Image.new("L", im.size, 0)] * 3 + [Image.eval(im.convert("L"), lambda v: 255 - v)])
    else:
        rgb = im.convert("RGB")
        px = rgb.load()
        out = Image.new("CMYK", rgb.size)
        po = out.load()
        for y in range(rgb.size[1]):
            for x in range(rgb.size[0]):
                r, g, b = (v / 255 for v in px[x, y])
                po[x, y] = tuple(round(v * 255) for v in cmyk(r, g, b))
        im = out
    xobj.write(zlib.compress(im.tobytes()), filter=pikepdf.Name.FlateDecode)
    xobj.ColorSpace = pikepdf.Name.DeviceCMYK
    xobj.BitsPerComponent = 8
    for k in ("/DecodeParms", "/Decode"):
        if k in xobj: del xobj[k]


total = 0
for page in pdf.pages:
    total += fix_stream(page)
    res = page.Resources
    for name, xo in res.get("/XObject", {}).items():
        if xo.Subtype == "/Image":
            fix_image(xo)
        elif xo.Subtype == "/Form":
            total += fix_stream(xo)
    for name, gs in res.get("/ExtGState", {}).items():
        if "/SMask" in gs and gs.SMask != pikepdf.Name("/None"):
            raise SystemExit("soft-mask ExtGState not handled")
    if "/Group" in page and "/CS" in page.Group:
        page.Group.CS = pikepdf.Name.DeviceCMYK
pdf.save(dst)
print(f"rewrote {total} colour operators -> {dst}")
