"""Stage 1 of the book render: depth maps for every shot with the model loaded ONCE.
usage: depthflow_depth.py IMG_DIR OUT_DIR      (IMG_DIR/shot_XX.png -> OUT_DIR/shot_XX.npy, float32 0..1, near = white)
DepthFlow's estimate() returns the already post-processed map (edge fattening), so the render stage passes it straight to
scene.input(image, depth=...) and gets exactly what a single-process run would. Stage 2 (depthflow_shot.py) never loads the model.
DF_DEPTH_MODEL=small|base|large picks the Depth Anything V2 size (timeline camera_profile.depth_model)."""
import os, sys, time
from pathlib import Path
import numpy as np
from PIL import Image
from depthflow.estimators.anything import DepthAnythingV2

src, dst = Path(sys.argv[1]), Path(sys.argv[2]); dst.mkdir(parents=True, exist_ok=True)
est = DepthAnythingV2(model=os.environ.get("DF_DEPTH_MODEL", "small"))   # per-book camera_profile.depth_model
t0 = time.time(); n = 0
for f in sorted(src.glob("shot_*.png")):
    out = dst / (f.stem + ".npy")
    if out.exists():
        continue
    np.save(out, est.estimate(np.array(Image.open(f).convert("RGB"))).astype(np.float32)); n += 1
print(f"DEPTH_OK {n} maps in {time.time()-t0:.1f}s ({est.model.value})")
