import json, sys
from pathlib import Path
from PIL import Image, ImageDraw
pages, crops_f, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
C = json.load(open(crops_f, encoding="utf-8"))
th = 300; tiles = []
for k, (x0, y0, x1, y1) in C.items():
    im = Image.open(pages / f"page-{k[1:3]}.webp").convert("RGB").crop((x0, y0, x1, y1))
    im = im.resize((max(1, int(im.width * th / im.height)), th))
    t = Image.new("RGB", (im.width + 4, th + 4), (255, 0, 255)); t.paste(im, (2, 2))
    d = ImageDraw.Draw(t); d.rectangle((2, 2, 60, 16), fill=0); d.text((5, 4), k, fill=(255, 255, 0))
    tiles.append(t)
W = 1400; rows = []; cur = []; w = 0
for t in tiles:
    if w + t.width > W and cur: rows.append(cur); cur = []; w = 0
    cur.append(t); w += t.width + 6
rows.append(cur)
sheet = Image.new("RGB", (W, len(rows) * (th + 10)), (40, 40, 40))
for r, row in enumerate(rows):
    x = 0
    for t in row: sheet.paste(t, (x, r * (th + 10))); x += t.width + 6
sheet.save(out, quality=90); print(sheet.size)
