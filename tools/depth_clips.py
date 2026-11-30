"""DepthFlow 2.5D：把 timeline.json 每個鏡頭的插畫（裁切後）做成一段有景深視差的短片。

用 tools/.venv-depthflow 的 Python 跑（PYTHONUTF8=1）：
  depth_clips.py 02-mv/<book>/timeline.json [--only 3,4] [--fps 60] [--xfade 1.6] [--height 720]
輸出：02-mv/<book>/depth/shot_XX.mp4（原圖比例），render_mv.py --depth 會拿來當畫面來源，
再照常做全畫面平移、交叉淡化、歌詞與配樂。
"""
import argparse, json, math, sys
from pathlib import Path

from attrs import define
from PIL import Image
from depthflow.scene import DepthScene, DepthState

ap = argparse.ArgumentParser()
ap.add_argument("timeline")
ap.add_argument("--only", default=None)
ap.add_argument("--fps", type=float, default=60)
ap.add_argument("--xfade", type=float, default=1.6)
ap.add_argument("--height", type=int, default=720, help="clip height (source res is ~777 px)")
ap.add_argument("--strength", type=float, default=1.0)
a = ap.parse_args()

T = json.load(open(a.timeline, encoding="utf-8"))
out_dir = Path(a.timeline).parent / "depth"
out_dir.mkdir(exist_ok=True)


@define
class Drift(DepthScene):
    """Slow one-way camera drift: parallax offset sweeps from -amp to +amp, light dolly-in."""
    dir_x: float = 1.0
    dir_y: float = 0.0
    amp: float = 0.6
    zin: bool = True

    def update(self):
        u = min(max(self.time / self.runtime, 0.0), 1.0)
        p = -1.0 + 2.0 * u
        self.state.height = 0.18 * a.strength
        self.state.steady = 0.30
        self.state.focus = 0.30
        self.state.isometric = 0.55
        self.state.offset = (self.amp * p * self.dir_x, self.amp * p * self.dir_y)
        self.state.zoom = 1.0 - (0.04 * u if self.zin else 0.04 * (1 - u))   # <1 = slightly closer


scene = Drift(backend="headless")
scene.ffmpeg.h264(preset="veryfast")
only = {int(x) for x in a.only.split(",")} if a.only else None
END = float(T["end"])
for i, (start, key) in enumerate(T["shots"]):
    if only is not None and i not in only:
        continue
    end = T["shots"][i + 1][0] if i + 1 < len(T["shots"]) else END
    dur = (end - start) + a.xfade
    x0, y0, x1, y1 = T["crops"][key]
    img = Image.open(Path(T["pages_dir"]) / f"page-{key[1:3]}.webp").convert("RGB").crop((x0, y0, x1, y1))
    s = a.height / img.height
    w, h = int(round(img.width * s / 2)) * 2, int(round(img.height * s / 2)) * 2
    img = img.resize((w, h), Image.LANCZOS)
    vertical = img.width / img.height <= 16 / 9      # same rule as render_mv.py cover: pan along the spare axis
    scene.state = DepthState()
    scene.dir_x, scene.dir_y = (0.0, 1.0) if vertical else (1.0, 0.0)
    if (i // 2) % 2:
        scene.dir_x, scene.dir_y = -scene.dir_x, -scene.dir_y
    scene.zin = i % 2 == 0
    scene.input(image=img)
    out = out_dir / f"shot_{i:02d}.mp4"
    scene.main(output=out, width=w, height=h, fps=a.fps, time=dur, ssaa=1.5)
    print(f"shot {i:02d} {key} {w}x{h} {dur:.1f}s -> {out}", flush=True)
