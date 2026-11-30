"""每張裁切圖畫上 10% 高度格線，用來決定 timeline.json 的 focus（臉的高度 0~1）。
用法：python -X utf8 tools/check/focus_grid.py 02-mv/<book>/timeline.json out.jpg   （在專案根目錄執行）"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw

T = json.load(open(sys.argv[1], encoding="utf-8"))
out = sys.argv[2]
pd = Path(T["pages_dir"])
lay = T.get("layouts", {})
tiles, th = [], 380
for k, (x0, y0, x1, y1) in T["crops"].items():
    if lay.get(k, "cover") != "cover":
        continue
    im = Image.open(pd / f"page-{k[1:3]}.webp").convert("RGB").crop((x0, y0, x1, y1))
    im = im.resize((int(im.width * th / im.height), th))
    d = ImageDraw.Draw(im)
    for f in range(1, 10):
        y = int(th * f / 10)
        d.line((0, y, im.width, y), fill=(255, 0, 0) if f == 5 else (255, 90, 90))
        d.rectangle((0, y - 9, 22, y + 1), fill=0)
        d.text((2, y - 9), str(f), fill=(255, 255, 0))
    d.rectangle((im.width - 50, 0, im.width, 14), fill=0)
    d.text((im.width - 48, 2), k, fill=(0, 255, 0))
    tiles.append(im)
W = 1500
x = y = 0
sheet = Image.new("RGB", (W, (len(tiles) + 1) * (th + 6)), (40, 40, 40))
for t in tiles:
    if x + t.width > W:
        x, y = 0, y + th + 6
    sheet.paste(t, (x, y))
    x += t.width + 6
sheet.crop((0, 0, W, y + th)).save(out, quality=88)
print(out)
