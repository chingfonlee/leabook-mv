"""DepthFlow for the task-3 comparison: same Drift camera as tools/depth_clips.py (vertical sweep, light dolly-in).
usage: compare_depthflow.py IMG OUT.mp4 SEC FPS [SSAA=2.0]   (one image per process: a 2nd scene in one process breaks GLSL)"""
import sys
from attrs import define
from PIL import Image
from depthflow.scene import DepthScene, DepthState

img_path, out, sec, fps = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
ssaa = float(sys.argv[5]) if len(sys.argv) > 5 else 2.0


@define
class Drift(DepthScene):
    def update(self):
        u = min(max(self.time / self.runtime, 0.0), 1.0)
        self.state.height = 0.18
        self.state.steady = 0.30
        self.state.focus = 0.30
        self.state.isometric = 0.55
        self.state.offset = (0.0, 0.6 * (-1.0 + 2.0 * u))
        self.state.zoom = 1.0 - 0.04 * u


img = Image.open(img_path).convert("RGB"); w, h = img.size
scene = Drift(backend="headless")
scene.ffmpeg.h264(preset="veryfast")
scene.state = DepthState()
assert scene.estimator.model.value == "small", "expected Depth Anything V2 Small (Apache 2.0)"
scene.input(image=img)
scene.main(output=out, width=w, height=h, fps=fps, time=sec, ssaa=ssaa)
print("DEPTHFLOW_OK", out, w, h, sec, "ssaa", ssaa)
