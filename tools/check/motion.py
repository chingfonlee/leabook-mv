"""Per-frame motion analysis: mean abs diff + phase-correlation shift between consecutive frames."""
import subprocess, sys
import numpy as np

path = sys.argv[1]; ss = sys.argv[2] if len(sys.argv) > 2 else "0"; dur = sys.argv[3] if len(sys.argv) > 3 else "4"
crop = sys.argv[4] if len(sys.argv) > 4 else None   # e.g. "iw:ih*0.6:0:0" to skip lyrics
W, H = 320, 180
vf = (f"crop={crop}," if crop else "") + f"scale={W}:{H},format=gray"
raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", ss, "-t", dur, "-i", path, "-vf", vf,
                      "-f", "rawvideo", "-"], capture_output=True).stdout
f = np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)
win = np.outer(np.hanning(H), np.hanning(W))
def shift(a, b):
    A = np.fft.fft2(a * win); B = np.fft.fft2(b * win)
    R = A * np.conj(B); R /= np.abs(R) + 1e-9
    r = np.fft.ifft2(R).real
    y, x = np.unravel_index(np.argmax(r), r.shape)
    # subpixel via parabola
    def sp(c, m, p): d = c - 2 * m + p if False else (p - c) / (2 * (2 * m - c - p) + 1e-9); return d
    yy = sp(r[(y - 1) % H, x], r[y, x], r[(y + 1) % H, x]); xx = sp(r[y, (x - 1) % W], r[y, x], r[y, (x + 1) % W])
    y = y + yy; x = x + xx
    if y > H / 2: y -= H
    if x > W / 2: x -= W
    return x, y
print(f"{len(f)} frames")
d = []; sx = []
for i in range(1, len(f)):
    d.append(np.abs(f[i] - f[i - 1]).mean())
    sx.append(shift(f[i], f[i - 1]))
d = np.array(d)
print("diff:", " ".join(f"{v:.2f}" for v in d[:60]))
print("dx  :", " ".join(f"{v[0]:+.2f}" for v in sx[:60]))
print("dy  :", " ".join(f"{v[1]:+.2f}" for v in sx[:60]))
print(f"near-duplicate frames (diff<0.05): {(d < 0.05).sum()} / {len(d)}")
