"""Pages with a 100px coordinate grid, N per image, for planning crops."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw
d = Path(sys.argv[1]); out = Path(sys.argv[2]); pages = [int(x) for x in sys.argv[3].split(",")]
sc = float(sys.argv[4]) if len(sys.argv) > 4 else 0.6
ims = []
for n in pages:
    im = Image.open(d / f"page-{n:02d}.webp").convert("RGB")
    dr = ImageDraw.Draw(im)
    for x in range(0, im.width, 100):
        dr.line((x, 0, x, im.height), fill=(255, 0, 0) if x % 500 == 0 else (255, 120, 120), width=1)
        dr.text((x + 2, 2), str(x), fill=(255, 0, 0))
    for y in range(0, im.height, 100):
        dr.line((0, y, im.width, y), fill=(0, 0, 255) if y % 500 == 0 else (120, 120, 255), width=1)
        dr.text((2, y + 2), str(y), fill=(0, 0, 255))
    dr.rectangle((700, 0, 900, 30), fill=(0, 0, 0)); dr.text((710, 8), f"page-{n:02d}", fill=(255, 255, 0))
    ims.append(im.resize((int(im.width * sc), int(im.height * sc))))
W = ims[0].width; H = sum(i.height + 6 for i in ims)
sheet = Image.new("RGB", (W, H), (30, 30, 30)); y = 0
for i in ims:
    sheet.paste(i, (0, y)); y += i.height + 6
sheet.save(out, quality=90); print(out, sheet.size)
