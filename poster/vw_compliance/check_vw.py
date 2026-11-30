import sys, collections, pymupdf, numpy as np, cv2
d = pymupdf.open(sys.argv[1]); p = d[0]; W, H = p.rect.width / 72, p.rect.height / 72
print(f"page {W:.2f} x {H:.2f} in, {len(d)} page(s)")
fonts = collections.Counter(); sizes = collections.Counter(); small = []
for b in p.get_text("dict")["blocks"]:
    for l in b.get("lines", []):
        for s in l["spans"]:
            t = s["text"].strip()
            if not t: continue
            fonts[s["font"].split("+")[-1]] += len(t); sizes[round(s["size"])] += len(t)
            if s["size"] < 19.5: small.append((round(s["size"], 1), t[:30]))
print("fonts:", dict(fonts))
print("sizes:", sorted(sizes.items()))
print("text under 20 pt:", small[:10] or "none")
# ink distance from paper edge, ignoring full-bleed header band and team box which touch the edge by design
pix = p.get_pixmap(dpi=100); a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3].astype(int)
# body area below header: any non-white within 0.5 in of left/right/bottom edges?
hb = int(5.0 * 100) + 5
nonwhite = (a.min(2) < 245)
m = 50
print("non-white ink within 0.5 in of left/right/bottom edges (below header):",
      int(nonwhite[hb:, :m].sum() + nonwhite[hb:, -m:].sum() + nonwhite[-m:, :].sum()), "px")
# text inside header/team box: minimum distance of any glyph to the paper edge
md = min(min(s["bbox"][0], s["bbox"][1], p.rect.width - s["bbox"][2], p.rect.height - s["bbox"][3]) / 72
         for b in p.get_text("rawdict")["blocks"] for l in b.get("lines", []) for s in l["spans"]
         for c in s["chars"] if c["c"].strip() for _ in [0])
print(f"closest text box to edge: {md:.2f} in")
for img in p.get_images(full=True):
    info = d.extract_image(img[0])
    for r in p.get_image_rects(img[0]):
        print(f"image {info['width']}x{info['height']} {info['colorspace']}ch on {r.width/72:.2f} in -> {info['width']/(r.width/72):.0f} dpi")
