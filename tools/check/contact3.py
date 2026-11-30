"""成片檢查：每個鏡頭取開頭／中段／結尾三格拼成一張（看有沒有切臉、文字殘留、破圖）。
用法：python -X utf8 tools/check/contact3.py 02-mv/<book>/timeline.json <mv.mp4> out.jpg"""
import io, json, subprocess, sys
from PIL import Image, ImageDraw

T = json.load(open(sys.argv[1], encoding="utf-8"))
video, out = sys.argv[2], sys.argv[3]
sh = T["shots"]
OFF = float(T.get("book_cover", {}).get("intro", 0)) if len(sys.argv) < 5 or sys.argv[4] != "--no-cover" else 0.0  # 片頭封面讓影片時間往後移
starts = [s[0] for s in sh]
ends = starts[1:] + [T["end"]]
tiles = []
for i, (st, key) in enumerate(sh):
    en = ends[i]
    for t in (st + 0.6, (st + en) / 2, en - 0.6):
        b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t + OFF:.2f}", "-i", video, "-frames:v", "1",
                            "-vf", "scale=240:-1", "-f", "image2pipe", "-c:v", "png", "-"],
                           capture_output=True).stdout
        if not b:
            sys.exit(f"contact3: no frame at {t + OFF:.1f}s in {video} - it needs the FULL-length video "
                     "(not a --from/--to clip) and the right intro offset (--no-cover if it has no cover).")
        im = Image.open(io.BytesIO(b)).convert("RGB")
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 90, 12), fill=0)
        d.text((2, 1), f"#{i:02d} {key} {t:.0f}s", fill=(255, 255, 0))
        tiles.append(im)
w, h = tiles[0].size
cols = 9
rows = (len(tiles) + cols - 1) // cols
sheet = Image.new("RGB", (cols * (w + 3), rows * (h + 3)), (30, 30, 30))
for j, t in enumerate(tiles):
    sheet.paste(t, ((j % cols) * (w + 3), (j // cols) * (h + 3)))
sheet.save(out, quality=85)
print(out, sheet.size)
