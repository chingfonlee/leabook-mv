"""One DepthFlow clip (same Drift camera as tools/depth_clips.py). One image per process: a 2nd scene in one process breaks GLSL.
usage: depthflow_shot.py IMG OUT.mp4 DUR FPS DX DY ZIN [SSAA=2.0] [STRENGTH=1.0] [DEPTH.npy]
  DX,DY = sweep direction (0/1/-1), ZIN = 1 dolly-in / 0 dolly-out. Clip size = image size. Needs the GPU EGL (egl_nvidia.sh) to be fast."""
import sys
import numpy as np
from attrs import define
from PIL import Image
from depthflow.scene import DepthScene, DepthState

img_path, out, dur, fps = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
dx, dy, zin = float(sys.argv[5]), float(sys.argv[6]), sys.argv[7] == "1"
ssaa = float(sys.argv[8]) if len(sys.argv) > 8 else 2.0
strength = float(sys.argv[9]) if len(sys.argv) > 9 else 1.0
depth_path = sys.argv[10] if len(sys.argv) > 10 else None   # from depthflow_depth.py: no model load here


@define
class Drift(DepthScene):
    """Slow one-way parallax sweep from -amp to +amp with a light dolly."""
    def update(self):
        u = min(max(self.time / self.runtime, 0.0), 1.0)
        p = -1.0 + 2.0 * u
        self.state.height = 0.18 * strength
        self.state.steady = 0.30
        self.state.focus = 0.30
        self.state.isometric = 0.55
        self.state.offset = (0.6 * p * dx, 0.6 * p * dy)
        self.state.zoom = 1.0 - (0.04 * u if zin else 0.04 * (1 - u))


img = Image.open(img_path).convert("RGB"); w, h = img.size
scene = Drift(backend="headless")
scene.ffmpeg.h264(preset="veryfast")
scene.state = DepthState()
scene.input(image=img, depth=np.load(depth_path) if depth_path else None)
scene.main(output=out, width=w, height=h, fps=fps, time=dur, ssaa=ssaa)
print("SHOT_OK", out, w, h, dur, "ssaa", ssaa)
