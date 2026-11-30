"""One DepthFlow clip driven by a camera spec (camera_moves.py vocabulary). One image per process (a 2nd scene breaks GLSL).
usage: depthflow_choreo_shot.py IMG OUT.mp4 DUR FPS SPEC.json [SSAA=2.0] [DEPTH.npy]
  SPEC.json = the "camera" object of one camera_script.json shot, e.g. {"move": "push_in", "intensity": 0.6, ...}."""
import json, sys
from pathlib import Path

import numpy as np
from attrs import define, field
from PIL import Image
from depthflow.scene import DepthScene, DepthState

sys.path.insert(0, str(Path(__file__).resolve().parent))
import camera_moves as cm  # noqa: E402

img_path, out, dur, fps = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
spec = json.loads(Path(sys.argv[5]).read_text(encoding="utf-8"))
ssaa = float(sys.argv[6]) if len(sys.argv) > 6 else 2.0
depth_path = sys.argv[7] if len(sys.argv) > 7 and sys.argv[7] else None


@define
class Choreo(DepthScene):
    spec: dict = field(factory=dict)

    def update(self):
        cm.apply(self.state, self.spec, self.time, self.runtime)


img = Image.open(img_path).convert("RGB"); w, h = img.size
scene = Choreo(backend="headless")
scene.spec = spec
scene.ffmpeg.h264(preset="veryfast")
scene.state = DepthState()
scene.input(image=img, depth=np.load(depth_path) if depth_path else None)
scene.main(output=out, width=w, height=h, fps=fps, time=dur, ssaa=ssaa)
print("SHOT_OK", out, w, h, dur, spec.get("move"))
