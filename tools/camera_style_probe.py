"""Style probe: evidence for choosing a book's camera_profile (depth model / method, stretch limit). Local GPU, ~5 min/book.

  tools/.venv-depthflow/Scripts/python -X utf8 tools/camera_style_probe.py <book> [--pages p03,p09,p12]
  -> 02-mv/<book>/preview/camera_style_probe/  report.json, depth_sheet.png, edges_zoom.png, ladder.png

1. pages  : every upscaled page (_hires_stage/<book>/out/p*.webp) at 480p -> depth -> picks 3 test pages automatically:
            most depth-edge pixels (complex silhouettes), largest depth range (deep scene), median (typical page)
2. depth  : those 3 at 1080 with depthflow/small, depthflow/large, fusion/small -> depth_sheet.png; the same exaggerated
            drift rendered with each, cropped at the page's strongest depth edge -> edges_zoom.png (jagged/doubled
            outlines show up here; that is how fusion failed on ink art)
3. stretch: strong drift (intensity 0.85, parallax 0.25) stepped down like camera_stretch_check.py (x0.75 / x0.85),
            worst-frame stretched-pixel % (inpaint limit 2) for small and large depth, plus 720p crops of each step's
            worst frame around the stretched area -> ladder.png. Pick stretch_max = the largest % that still looks clean.
4. rule   : camera_style_features.py adds objective style features + a rule-based camera_profile proposal to report.json
            and writes recommendation.json (skip with --no-features; re-run alone on an existing probe in ~20 s).
Numbers are the evidence; the rule is the first proposal, the decision is confirmed by looking at the sheets
(CAMERA-NARRATIVE.md §9 records it; skill leabook-camera-style has the procedure). timeline.json is never written.
"""
import argparse, json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import sobel, uniform_filter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE / "colab_setup"))
PY = sys.executable
FONT = ImageFont.truetype("C:/Windows/Fonts/msjh.ttc", 20)
STRONG = {"move": "drift", "intensity": 0.85, "parallax": 0.25, "dir": [1, 0], "easing": "linear", "fx": {}}
HARD = {"move": "drift", "intensity": 1.0, "parallax": 0.30, "dir": [1, 0], "easing": "linear", "fx": {}}


def resize_h(im, h):
    s = h / im.height
    return im.resize((int(round(im.width * s / 2)) * 2, h), Image.LANCZOS)


def depth_dir(src, dst, model="small"):
    env = dict(os.environ, DF_DEPTH_MODEL=model, DEPTHMAP_CACHE_SIZE_MB="0")
    r = subprocess.run([PY, "-X", "utf8", str(HERE / "colab_setup" / "depthflow_depth.py"), str(src), str(dst)],
                       capture_output=True, text=True, env=env)
    if r.returncode:
        raise SystemExit(r.stderr[-800:])


def render(png, npy, spec, out, dur, fps, ssaa=1.0):
    tmp = Path(tempfile.mkdtemp()) / "s.json"; tmp.write_text(json.dumps(spec), encoding="utf-8")
    r = subprocess.run([PY, "-X", "utf8", str(HERE / "colab_setup" / "depthflow_choreo_shot.py"), str(png), str(out),
                        f"{dur}", f"{fps}", str(tmp), str(ssaa), str(npy)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-500:])


def frames(mp4, w, h):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def green(a):
    a = a.astype(np.int16)
    return (a[..., 1] > 180) & (a[..., 0] < 90) & (a[..., 2] < 90)


def window(mask_or_grad, size):
    """Top-left of the size x size window with the largest sum."""
    m = uniform_filter(mask_or_grad.astype(np.float32), size)
    y, x = np.unravel_index(np.argmax(m), m.shape)
    H, W = m.shape
    return max(0, min(W - size, x - size // 2)), max(0, min(H - size, y - size // 2))


def label(im, text):
    ImageDraw.Draw(im).text((5, 3), text, font=FONT, fill=(255, 40, 40))
    return im


def grid(tiles, cols):
    w, h = tiles[0].size
    s = Image.new("RGB", (w * cols, h * ((len(tiles) + cols - 1) // cols)))
    for k, t in enumerate(tiles):
        s.paste(t, ((k % cols) * w, (k // cols) * h))
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("book")
    ap.add_argument("--pages", default=None, help="override the automatic page pick, e.g. p03,p09,p12")
    ap.add_argument("--no-features", action="store_true", help="skip step 4 (style features + rule recommendation)")
    a = ap.parse_args()
    src = ROOT / "_hires_stage" / a.book / "out"
    out = ROOT / "02-mv" / a.book / "preview" / "camera_style_probe"; work = out / "_work"
    for d in ("p480", "p1080", "p720"):
        (work / d).mkdir(parents=True, exist_ok=True)
    pages = sorted(p for p in src.glob("p*.webp"))
    report = {"book": a.book}

    # 1. page statistics at 480p
    for p in pages:
        f = work / "p480" / f"shot_{p.stem}.png"
        if not f.exists():
            resize_h(Image.open(p).convert("RGB"), 480).save(f)
    depth_dir(work / "p480", work / "d480")
    stats = {}
    for p in pages:
        d = np.load(work / "d480" / f"shot_{p.stem}.npy")
        g = np.hypot(sobel(d, 0), sobel(d, 1))
        stats[p.stem] = {"edge": float((g > 0.25).mean() * 100), "range": float(np.percentile(d, 95) - np.percentile(d, 5))}
    if a.pages:
        pick = a.pages.split(",")
    else:
        by_edge = sorted(stats, key=lambda k: -stats[k]["edge"])
        pick = [by_edge[0]]
        pick += [k for k in sorted(stats, key=lambda k: -stats[k]["range"]) if k not in pick][:1]
        pick += [k for k in by_edge[len(by_edge) // 2:] if k not in pick][:1]
    report["page_stats"] = {k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in stats.items()}
    report["picked"] = pick
    print("picked", pick, {k: stats[k] for k in pick}, flush=True)

    # 2. depth variants at 1080
    for k in pick:
        f = work / "p1080" / f"shot_{k}.png"
        if not f.exists():
            resize_h(Image.open(src / f"{k}.webp").convert("RGB"), 1080).save(f)
    depth_dir(work / "p1080", work / "d1080_small", "small")
    depth_dir(work / "p1080", work / "d1080_large", "large")
    import depth_hires as dh
    (work / "d1080_fusion").mkdir(exist_ok=True)
    for k in pick:
        f = work / "d1080_fusion" / f"shot_{k}.npy"
        if not f.exists():
            np.save(f, dh.estimate(np.array(Image.open(work / "p1080" / f"shot_{k}.png").convert("RGB")), "fusion", "small", 1036))
    variants = ["small", "large", "fusion"]
    sheet, zooms = [], []
    jobs = []
    for k in pick:
        for v in variants:
            jobs.append((k, v))
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda j: render(work / "p1080" / f"shot_{j[0]}.png", work / f"d1080_{j[1]}" / f"shot_{j[0]}.npy", HARD,
                                     work / f"hard_{j[0]}_{j[1]}.mp4", 3, 10, 2.0), jobs))
    for k in pick:
        img = Image.open(work / "p1080" / f"shot_{k}.png").convert("RGB"); W, H = img.size
        sheet.append(label(img.resize((W // 3, H // 3)), f"{k} drawing"))
        ds = np.load(work / "d1080_small" / f"shot_{k}.npy")
        x, y = window(np.hypot(sobel(ds, 0), sobel(ds, 1)), 260)
        for v in variants:
            d = np.load(work / f"d1080_{v}" / f"shot_{k}.npy")
            sheet.append(label(Image.fromarray((d * 255).astype("uint8")).convert("RGB").resize((W // 3, H // 3)), f"{k} {v}"))
            fr = frames(work / f"hard_{k}_{v}.mp4", W, H)
            for idx in (0, len(fr) - 1):
                zooms.append(label(Image.fromarray(fr[idx][y:y + 260, x:x + 260]).resize((390, 390), Image.NEAREST),
                                   f"{k} {v} {'start' if idx == 0 else 'end'}"))
    grid(sheet, 4).save(out / "depth_sheet.png")
    grid(zooms, 6).save(out / "edges_zoom.png")

    # 3. stretch ladder
    for k in pick:
        f = work / "p720" / f"shot_{k}.png"
        if not f.exists():
            resize_h(Image.open(src / f"{k}.webp").convert("RGB"), 720).save(f)
    depth_dir(work / "p720", work / "d720_small", "small")
    depth_dir(work / "p720", work / "d720_large", "large")
    steps = []
    s = dict(STRONG)
    for n in range(4):
        steps.append({"intensity": round(s["intensity"], 3), "parallax": round(s["parallax"], 3)})
        s = dict(s, intensity=s["intensity"] * 0.75, parallax=s["parallax"] * 0.85)
    ladder, table = [], {}
    rjobs = [(k, m, n) for k in pick for m in ("small", "large") for n in range(4)]

    def ladder_job(j):
        k, m, n = j
        sp = dict(STRONG, **steps[n])
        png = work / "p720" / f"shot_{k}.png"; npy = work / f"d720_{m}" / f"shot_{k}.npy"
        render(png, npy, dict(sp, fx={"inpaint": 2.0}), work / f"lad_{k}_{m}_{n}_mask.mp4", 4, 2)   # 8 frames
        if m == "small":
            render(png, npy, sp, work / f"lad_{k}_{m}_{n}.mp4", 4, 2, 2.0)
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(ladder_job, rjobs))
    for k in pick:
        W, H = Image.open(work / "p720" / f"shot_{k}.png").size
        for m in ("small", "large"):
            for n in range(4):
                fm = frames(work / f"lad_{k}_{m}_{n}_mask.mp4", W, H)
                g = green(fm); per = g.reshape(len(fm), -1).mean(1) * 100; worst = int(per.argmax())
                table[f"{k}/{m}/step{n}"] = {**steps[n], "green_pct": round(float(per.max()), 2)}
                if m == "small":
                    fr = frames(work / f"lad_{k}_{m}_{n}.mp4", W, H)
                    x, y = window(g[worst], 240)
                    ladder.append(label(Image.fromarray(fr[worst][y:y + 240, x:x + 240]).resize((360, 360)),
                                        f"{k} i{steps[n]['intensity']:.2f} {per.max():.1f}%"))
    grid(ladder, 4).save(out / "ladder.png")
    report["stretch"] = table
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    for key, v in table.items():
        print(f"{key:<20} i={v['intensity']:.2f} par={v['parallax']:.3f} stretch {v['green_pct']:5.2f}%")
    print("->", out)
    if not a.no_features:                                # 4. objective features + rule proposal (never fatal)
        try:
            sys.path.insert(0, str(HERE))
            import camera_style_features as csf
            csf.run(a.book)
        except Exception as e:                           # the sheets above are still the evidence
            print("style features skipped:", repr(e)[:300])


if __name__ == "__main__":
    main()
