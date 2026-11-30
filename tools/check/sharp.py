"""Per-frame sharpness (mean |laplacian|) at native res: pulsing = sub-pixel resampling shimmer."""
import subprocess, sys
import numpy as np
path, ss, dur = sys.argv[1], sys.argv[2], sys.argv[3]
info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                       "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().split(",")
W, H = int(info[0]), int(info[1]); h2 = int(H * 0.6)
raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", ss, "-t", dur, "-i", path, "-vf", f"crop={W}:{h2}:0:0,format=gray",
                      "-f", "rawvideo", "-"], capture_output=True).stdout
f = np.frombuffer(raw, np.uint8).reshape(-1, h2, W).astype(np.float32)
lap = np.abs(4 * f[:, 1:-1, 1:-1] - f[:, :-2, 1:-1] - f[:, 2:, 1:-1] - f[:, 1:-1, :-2] - f[:, 1:-1, 2:]).mean(axis=(1, 2))
print(" ".join(f"{v:.2f}" for v in lap[:48]))
d = np.diff(lap)
print(f"mean {lap.mean():.2f}  frame-to-frame swing {np.abs(d).mean():.3f} ({100*np.abs(d).mean()/lap.mean():.1f}%)  range {lap.min():.2f}-{lap.max():.2f}")
