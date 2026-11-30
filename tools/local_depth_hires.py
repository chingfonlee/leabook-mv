#!/usr/bin/env python3
"""Local (RTX 3050) depth + 1080p DepthFlow clips from the S8 UPSCALED images (timeline_hires.json), no Colab.

Run with the DepthFlow venv:
  tools/.venv-depthflow/Scripts/python -X utf8 tools/local_depth_hires.py <book> [--only 0,2,7] [--max-dur 4]
        [--camera 02-mv/<book>/camera_script.json] [--height 1080] [--fps 30] [--ssaa 1.5] [--outdir DIR] [--redo]

Reads   02-mv/<book>/timeline_hires.json  (make it with tools/pipeline/make_hires_timeline.py <book>)
        <hires_dir>/<page_id>.webp        (S8 output, already cropped; no page crops here)
        02-mv/<book>/camera_script.json   (tools/camera_planner.py [+ camera_stretch_check.py --apply])
        02-mv/<book>/timeline.json        (camera_profile: depth model; timeline_hires.json may predate it)
Writes  <outdir>/shot_XX.mp4 (default 02-mv/<book>/depth_local1080; same names render_mv.py --depth-dir reads),
        <outdir>/_work/{shots,depth*}, <outdir>/report.json (per shot: image/clip size, frames, depth-map shape, seconds).
Never overwrites another folder; clips that already exist are skipped unless --redo. Exit code 1 if any check fails.
Depth maps are ~518 px on the short side (Depth Anything V2 resizes its input), whatever the image size.
"""
import argparse, json, subprocess, sys, time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "colab_setup"))
import camera_render_local as crl  # noqa: E402  (prep, depth_maps, DEPTH, profile)

PY = sys.executable


def rel(p, book_dir):
    p = Path(p)
    return p if p.is_absolute() else (ROOT / p)


T0 = time.time()


def stamp(msg):
    print(f"[{time.strftime('%H:%M:%S')} +{(time.time() - T0) / 60:4.1f}min] {msg}", flush=True)


def probe(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height,nb_read_frames", "-of", "json", str(f)],
                       capture_output=True, text=True)
    s = json.loads(r.stdout or "{}").get("streams", [{}])[0]
    return int(s.get("width", 0)), int(s.get("height", 0)), int(s.get("nb_read_frames", 0))


def render_clip(png, out, dur, fps, spec, ssaa, npy):
    """Same call as camera_render_local.render but returns (ok, nvidia_seen, tail) so the GPU can be asserted."""
    tmp = out.parent / "_work" / f"{out.stem}_spec.json"
    tmp.write_text(json.dumps(spec), encoding="utf-8")
    r = subprocess.run([PY, "-X", "utf8", str(HERE / "colab_setup" / "depthflow_choreo_shot.py"), str(png), str(out),
                        f"{dur:.3f}", str(fps), str(tmp), str(ssaa), str(npy)], capture_output=True, text=True)
    text = (r.stdout or "") + (r.stderr or "")
    gl = [l for l in text.splitlines() if "OpenGL Renderer" in l]
    return r.returncode == 0 and out.exists(), (any("NVIDIA" in l for l in gl) if gl else None), text[-600:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("book")
    ap.add_argument("--camera", default=None)
    ap.add_argument("--only", default=None, help="shot indexes, e.g. 0,2,7")
    ap.add_argument("--max-dur", type=float, default=None, help="cap clip length (quick tests)")
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--ssaa", type=float, default=1.5)
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--redo", action="store_true")
    a = ap.parse_args()

    book = ROOT / "02-mv" / a.book
    th = book / "timeline_hires.json"
    if not th.exists():
        sys.exit(f"{th} missing: python -X utf8 tools/pipeline/make_hires_timeline.py {a.book}")
    H = json.loads(th.read_text(encoding="utf-8"))
    hdir = rel(H["hires_dir"], book)
    if not hdir.is_dir():
        sys.exit(f"hires_dir not found: {hdir}")
    cam_path = Path(a.camera) if a.camera else book / "camera_script.json"
    if not cam_path.exists():
        sys.exit(f"{cam_path} missing: python -X utf8 tools/camera_planner.py 02-mv/{a.book}/timeline.json (then camera_stretch_check.py --apply)")
    doc = json.loads(cam_path.read_text(encoding="utf-8"))
    base = json.loads((book / "timeline.json").read_text(encoding="utf-8"))
    class A: depth_method = None; depth_model = None
    prof = crl.use_profile(base, A)                       # camera_profile of timeline.json (not the older hires copy)
    print(f"book {a.book} | hires_dir {hdir} (x{H.get('hires_scale')}) | depth {crl.DEPTH['method']}/{crl.DEPTH['model']} "
          f"| stretch_max {prof['stretch_max']} | {a.height}p {a.fps:g}fps ssaa {a.ssaa}", flush=True)

    out_dir = Path(a.outdir) if a.outdir else book / "depth_local1080"
    work = out_dir / "_work"; (work / "shots").mkdir(parents=True, exist_ok=True)
    only = {int(x) for x in a.only.split(",")} if a.only else None
    sel = [r for r in doc["shots"] if only is None or r["index"] in only]
    if not sel:
        sys.exit("no shots selected")

    rows, errs, t_all = [], [], time.time()
    N = len(sel)
    stamp(f"[1/3] preparing {N} images ({a.height}p) from the upscaled pages")
    for k, r in enumerate(sel, 1):                         # 1) upscaled image -> height px
        src = hdir / f"{r['page_id']}.webp"
        if not src.exists():
            errs.append(f"shot {r['index']}: {src} missing"); continue
        png = work / "shots" / f"shot_{r['index']:02d}.png"
        if not png.exists():
            crl.prep(Image.open(src).convert("RGB"), a.height).save(png)
        if k % 10 == 0 or k == N:
            stamp(f"      images {k}/{N}")
    if errs:
        sys.exit("\n".join(errs))
    stamp(f"[2/3] depth maps for {N} shots, {crl.DEPTH['model']} model loaded once (no output until done; ~{max(1, round(N * 2.8 / 60))}-{max(2, round(N * 4 / 60))} min for {N} shots incl. ~25 s warm-up)")
    t0 = time.time()
    ddir = crl.depth_maps(work / "shots", work / "depth")  # 2) depth once for all shots (model loaded once)
    t_depth = time.time() - t0
    stamp(f"      depth done in {t_depth:.0f}s")
    stamp(f"[3/3] rendering {N} clips at {a.fps:g}fps ssaa {a.ssaa}")
    for k, r in enumerate(sel, 1):                         # 3) render
        i = r["index"]; png = work / "shots" / f"shot_{i:02d}.png"
        out = out_dir / f"shot_{i:02d}.mp4"
        dur = min(r["duration"], a.max_dur) if a.max_dur else r["duration"]
        row = {"index": i, "page": r["page_id"], "move": r["camera"]["move"], "dur": round(dur, 2)}
        with Image.open(png) as im:
            row["image"] = list(im.size)
        d = np.load(ddir / f"shot_{i:02d}.npy"); row["depth"] = list(d.shape)
        row["depth_range"] = [round(float(d.min()), 3), round(float(d.max()), 3)]
        t1 = time.time()
        if a.redo or not out.exists():
            ok, nv, tail = render_clip(png, out, dur, a.fps, r["camera"], a.ssaa, ddir / f"shot_{i:02d}.npy")
            row["nvidia_gl"] = nv
            if not ok:
                errs.append(f"shot {i}: render failed\n{tail}"); rows.append(row); continue
        row["sec"] = round(time.time() - t1, 1)
        w, h, n = probe(out)
        row["clip"] = [w, h]; row["frames"] = n; row["want_frames"] = int(round(dur * a.fps))
        if [w, h] != row["image"]:
            errs.append(f"shot {i}: clip {w}x{h} != image {row['image']}")
        if abs(n - row["want_frames"]) > 1:
            errs.append(f"shot {i}: {n} frames, wanted {row['want_frames']}")
        if row.get("nvidia_gl") is False:
            errs.append(f"shot {i}: OpenGL renderer is not NVIDIA")
        if not (min(row["depth"]) in range(480, 560)):
            errs.append(f"shot {i}: depth map short side {min(row['depth'])} (expected ~518)")
        rows.append(row)
        eta = (time.time() - t_all - t_depth) / k * (N - k)
        stamp(f"  [{k}/{N}] shot_{i:02d} {row['page']} {row['move']:<14} {w}x{h} {n}f depth {row['depth']} {row['sec']}s  (eta ~{eta / 60:.1f} min)")

    rep = {"book": a.book, "depth_model": crl.DEPTH["model"], "height": a.height, "fps": a.fps, "ssaa": a.ssaa,
           "depth_seconds": round(t_depth, 1), "total_seconds": round(time.time() - t_all, 1),
           "shots": rows, "errors": errs}
    (out_dir / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"depth {t_depth:.1f}s, total {time.time() - t_all:.1f}s -> {out_dir}")
    if errs:
        print("FAIL\n" + "\n".join(errs)); sys.exit(1)
    print(f"LOCAL_DEPTH_1080_OK {len(rows)} shots")


if __name__ == "__main__":
    main()
