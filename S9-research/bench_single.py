"""Single large hires image -> N frames of 1080p pan+zoom (same maths as render_mv.render_shot, cover layout, no focus).
usage: python -X utf8 bench_single.py <image.webp> <tag> [N=120] [repeats=3]
Outputs: s9v/bench_<tag>/ (json, sample PNGs, side-by-side crop sheet).  Read-only on the project."""
import sys, time, json, hashlib, statistics, subprocess, re, os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

src, tag = sys.argv[1], sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 120; REP = int(sys.argv[4]) if len(sys.argv) > 4 else 3
W, H = 1920, 1080
out = Path(__file__).resolve().parent / "s9v" / f"bench_{tag}"; out.mkdir(parents=True, exist_ok=True)
t = time.perf_counter(); img = Image.open(src).convert("RGB"); dec = time.perf_counter() - t
bw, bh = img.size; print(f"{src} {bw}x{bh} ({bw*bh/1e6:.1f} MP) decode {dec:.2f}s", flush=True)

def make_boxes():
    ar = W / H; fw, fh = (bw, bw / ar) if bw / bh <= ar else (bh * ar, bh); fw, fh = min(fw, bw), min(fh, bh)
    axis = "y" if bh - fh > bw - fw else "x"; bx = []
    for i in range(N):
        u = i / (N - 1); z = 1.0 + 0.06 * u; p = -0.85 + 1.7 * u
        ww, wh = fw / z, fh / z; rx, ry = (bw - ww) / 2, (bh - wh) / 2; cx, cy = bw / 2, bh / 2
        if axis == "y": cy += p * ry
        else: cx += p * rx
        bx.append((cx - ww / 2, cy - wh / 2, cx + ww / 2, cy + wh / 2))
    return bx, axis
BOX, axis = make_boxes()
red = img.reduce(2); BOX2 = [tuple(v / 2 for v in b) for b in BOX]

M = {   # name -> (func(i)->PIL image)
 "a_transform_bicubic": lambda i: img.transform((W, H), Image.EXTENT, BOX[i], Image.BICUBIC),
 "d1_resize_bicubic_box": lambda i: img.resize((W, H), Image.BICUBIC, box=BOX[i]),
 "d2_resize_lanczos_box": lambda i: img.resize((W, H), Image.LANCZOS, box=BOX[i]),
 "d3_transform_bilinear": lambda i: img.transform((W, H), Image.EXTENT, BOX[i], Image.BILINEAR),
 "d4_reduce2_then_transform_bicubic": lambda i: red.transform((W, H), Image.EXTENT, BOX2[i], Image.BICUBIC),
}
res = {"image": src, "size": [bw, bh], "N": N, "axis": axis, "methods": {}}

def seq_time(fn):
    ts = []
    for i in range(N):
        a = time.perf_counter(); fr = fn(i); b = fr.tobytes(); ts.append(time.perf_counter() - a)
    return ts

# (a) reference, sequential, REP times
ref = [None] * N; a_walls, a_med = [], []
for r in range(REP):
    ts = [];
    for i in range(N):
        a = time.perf_counter(); fr = M["a_transform_bicubic"](i); b = fr.tobytes(); ts.append(time.perf_counter() - a)
        if r == 0: ref[i] = b
    a_walls.append(sum(ts)); a_med.append(statistics.median(ts)); print(f"a rep{r}: wall {sum(ts):.1f}s median/frame {statistics.median(ts)*1000:.0f} ms", flush=True)
res["methods"]["a_transform_bicubic"] = dict(ms_per_frame=statistics.median(a_walls) / N * 1000, ms_frame_median=statistics.median(a_med) * 1000, walls=a_walls, md5_equal="ref", psnr_mean="inf")

def psnr(x, y):
    d = np.frombuffer(x, np.uint8).astype(np.int16) - np.frombuffer(y, np.uint8).astype(np.int16); mse = float((d.astype(np.float64) ** 2).mean())
    return float("inf") if mse == 0 else 10 * np.log10(255 ** 2 / mse)

# (b) threads
for jobs in (4, 8, 14):
    walls = []
    for r in range(REP):
        t0 = time.perf_counter()
        with ThreadPoolExecutor(jobs) as ex: outb = list(ex.map(lambda i: M["a_transform_bicubic"](i).tobytes(), range(N)))
        walls.append(time.perf_counter() - t0)
        if r == 0: eq = sum(hashlib.md5(o).digest() == hashlib.md5(q).digest() for o, q in zip(outb, ref))
        del outb
    res["methods"][f"b_threads_{jobs}"] = dict(ms_per_frame=statistics.median(walls) / N * 1000, walls=walls, md5_equal=f"{eq}/{N}", psnr_mean="inf" if eq == N else "n/a")
    print(f"b jobs={jobs}: median wall {statistics.median(walls):.1f}s => {statistics.median(walls)/N*1000:.0f} ms/frame, md5 equal {eq}/{N}", flush=True)

# (d) other resamplers (sequential, REP=1 timing over all frames; quality vs a)
SAMP = [0, N // 3, 2 * N // 3, N - 1]
for name, fn in M.items():
    if name == "a_transform_bicubic": continue
    ts, ps, eq, sm = [], [], 0, {}
    for i in range(N):
        a = time.perf_counter(); fr = fn(i); b = fr.tobytes(); ts.append(time.perf_counter() - a)
        ps.append(psnr(b, ref[i])); eq += (b == ref[i])
        if i in SAMP: sm[i] = fr
    ssims = []
    for i in SAMP:
        Image.frombytes("RGB", (W, H), ref[i]).save(out / f"ref_{i}.png"); sm[i].save(out / f"{name}_{i}.png")
        r_ = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out / f"ref_{i}.png"), "-i", str(out / f"{name}_{i}.png"), "-lavfi", "ssim", "-f", "null", "-"], capture_output=True, text=True)
        m = re.findall(r"All:(\S+)", r_.stderr); ssims.append(float(m[-1]) if m else None)
    res["methods"][name] = dict(ms_per_frame=sum(ts) / N * 1000, ms_frame_median=statistics.median(ts) * 1000, md5_equal=f"{eq}/{N}", psnr_mean=float(np.mean([p for p in ps])), psnr_min=float(min(ps)), ssim_samples=ssims)
    print(f"{name}: {sum(ts)/N*1000:.0f} ms/frame, PSNR mean {np.mean(ps):.1f} min {min(ps):.1f}, SSIM {ssims}, md5 equal {eq}/{N}", flush=True)

# side-by-side crop sheet for human judgement (frame N//2): 480x270 region from centre, 2x nearest
i = N // 2; names = ["a_transform_bicubic", "d1_resize_bicubic_box", "d2_resize_lanczos_box", "d4_reduce2_then_transform_bicubic"]
crops = []
for nm in names:
    fr = M[nm](i); c = fr.crop((W // 2 - 240, H // 2 - 135, W // 2 + 240, H // 2 + 135)).resize((720, 405), Image.NEAREST)
    d = ImageDraw.Draw(c); d.rectangle((0, 0, 330, 16), fill=(0, 0, 0)); d.text((2, 2), nm, fill=(255, 255, 0)); crops.append(c)
sheet = Image.new("RGB", (1440, 810)); [sheet.paste(c, ((k % 2) * 720, (k // 2) * 405)) for k, c in enumerate(crops)]
sheet.save(out / "compare_sheet.png"); res["compare_sheet"] = str(out / "compare_sheet.png")
(out / "results.json").write_text(json.dumps(res, indent=1)); print("saved", out)
