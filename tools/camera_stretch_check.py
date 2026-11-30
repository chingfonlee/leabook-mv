"""Stretch QA for camera_script.json: measure how much of each shot's frame shows stretched background (DepthFlow's
steep-surface mask) and turn down moves that stretch too much. Single-layer 2.5D cannot show what is behind the subject,
so edges smear when the camera travels far; finer depth maps barely change that (tested 2026-11-28), limiting the move does.

Run with the DepthFlow venv:
  tools/.venv-depthflow/Scripts/python -X utf8 tools/camera_stretch_check.py 02-mv/<book>/camera_script.json
        [--limit 2.0] [--max-green 1.5] [--height 360] [--frames 8] [--only 3,8] [--apply]
  --limit     DepthFlow inpaint threshold: pixels whose ray hits a depth wall steeper than this are counted (2.0 marks the
              visible smears on hat/sleeve/finger edges; 0.5 flags almost every outline, 8 only the worst)
  --max-green worst-frame % of stretched pixels allowed (per book: "camera_stretch_max" in timeline.json; tested 2026-11-28:
              soft pencil on plain backgrounds 1.5, detailed ink/watercolour with deep scenes 3.0 — 1.5 froze its crowd shot); above it the move is scaled down (intensity x0.75, parallax x0.85)
              and re-measured, up to 4 times
  --apply     write the adjusted moves back (original kept as camera_script.before_stretch.json); every shot gets
              a "stretch" record either way in the report printed here
"""
import argparse, json, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import camera_render_local as crl  # noqa: E402

PY = sys.executable


def probe(png, npy, spec, dur, frames, limit, w, h):
    """Worst-frame % of green (stretched) pixels over `frames` evenly spaced frames of the shot."""
    tmp = Path(tempfile.mkdtemp())
    s = json.loads(json.dumps(spec)); s.setdefault("fx", {})
    s["fx"] = {"inpaint": limit}                         # grade off: only geometry matters here
    (tmp / "spec.json").write_text(json.dumps(s), encoding="utf-8")
    fps = frames / dur
    r = subprocess.run([PY, "-X", "utf8", str(HERE / "colab_setup" / "depthflow_choreo_shot.py"), str(png), str(tmp / "p.mp4"),
                        f"{dur:.3f}", f"{fps:.4f}", str(tmp / "spec.json"), "1.0", str(npy)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout)[-600:])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp / "p.mp4"), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(np.int16)
    g = (a[..., 1] > 180) & (a[..., 0] < 90) & (a[..., 2] < 90)
    shutil.rmtree(tmp, ignore_errors=True)
    per = g.reshape(len(a), -1).mean(1) * 100
    return float(per.max()), int(per.argmax())


def check(r, png, npy, a):
    w, h = Image.open(png).size
    cam = dict(r["camera"])
    hist = []
    for step in range(5):
        pct, at = probe(png, npy, cam, r["duration"], a.frames, a.limit, w, h)
        hist.append({"intensity": cam.get("intensity"), "parallax": cam.get("parallax"), "green_pct": round(pct, 2)})
        if pct <= a.max_green or step == 4:
            break
        cam["intensity"] = round(cam.get("intensity", 0.5) * 0.75, 3)
        cam["parallax"] = round(cam.get("parallax", 0.18) * 0.85, 3)
    # Thin structures (nets, fences, rackets) make every strand a depth wall: lateral travel warps the mesh at any size.
    # Switch to a push-in: tested 2026-11-28 on a volleyball net, a push-in on the ORIGINAL depth looked clean although the
    # mask still read ~4% (strand walls count as "steep" under any perspective change, so the % overstates the damage here;
    # flattening the net out of the depth map made it worse). Accept it and flag the shot for a look.
    if hist[-1]["green_pct"] > a.max_green and cam["move"] not in ("push_in", "pull_out", "breathing", "hold"):
        cam = dict(cam, move="push_in", intensity=0.45, parallax=0.15, easing="smootherstep")
        pct, at = probe(png, npy, cam, r["duration"], a.frames, a.limit, w, h)
        hist.append({"move": "push_in", "intensity": 0.45, "parallax": 0.15, "green_pct": round(pct, 2), "accepted": "thin-structure fallback"})
    return cam, hist


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("--limit", type=float, default=2.0)
    ap.add_argument("--max-green", type=float, default=None,
                    help="default: timeline.json camera_profile.stretch_max, else 1.5 (soft pencil art; ink/high-contrast art ~3.0)")
    ap.add_argument("--height", type=int, default=360)
    ap.add_argument("--frames", type=int, default=8)
    ap.add_argument("--only", default=None)
    ap.add_argument("--par", type=int, default=3)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    sp = Path(a.script)
    doc = json.load(open(sp, encoding="utf-8"))
    tl = Path(doc["timeline"]); T = json.load(open(tl, encoding="utf-8")); book = tl.parent
    a.depth_method = a.depth_model = None
    prof = crl.use_profile(T, a)                         # per-book: art style decides depth model + visible stretch
    if a.max_green is None:
        a.max_green = float(prof["stretch_max"])
    print(f"profile: {prof.get('style', '(none)')}  depth {crl.DEPTH['method']}/{crl.DEPTH['model']}  max {a.max_green}%", flush=True)
    pages = Path(T["pages_dir"])
    if not pages.is_absolute() and not pages.exists():
        pages = book.parent.parent / pages
    work = book / f"_stretch{a.height}"; (work / "shots").mkdir(parents=True, exist_ok=True)
    only = {int(x) for x in a.only.split(",")} if a.only else None
    sel = [r for r in doc["shots"] if only is None or r["index"] in only]
    for r in sel:
        png = work / "shots" / f"shot_{r['index']:02d}.png"
        if not png.exists():
            x0, y0, x1, y1 = T["crops"][r["page_id"]]
            crl.prep(Image.open(pages / f"page-{r['page_id'][1:3]}.webp").convert("RGB").crop((x0, y0, x1, y1)),
                     a.height).save(png)
    ddir = crl.depth_maps(work / "shots", work / "depth")

    def job(r):
        i = r["index"]
        return r, check(r, work / "shots" / f"shot_{i:02d}.png", ddir / f"shot_{i:02d}.npy", a)

    changed = 0
    with ThreadPoolExecutor(a.par) as ex:
        for r, (cam, hist) in ex.map(job, sel):
            first, last = hist[0]["green_pct"], hist[-1]["green_pct"]
            adj = len(hist) > 1
            changed += adj
            thin = hist[-1].get("accepted") == "thin-structure fallback"
            flag = "OK " if not adj else ("FIX" if last <= a.max_green else ("THN" if thin else "!! "))
            swapped = cam["move"] != r["camera"]["move"]
            print(f"{flag} {r['shot_id']} {r['page_id']:<5} {r['camera']['move']:<13} stretch {first:5.2f}%"
                  + (f" -> {last:5.2f}%  " + (f"move -> {cam['move']} (thin structures: nets/fences — look at it) " if swapped else "")
                     + f"intensity {hist[0]['intensity']}->{cam['intensity']} parallax {hist[0]['parallax']}->{cam['parallax']}"
                     if adj else ""), flush=True)
            r["stretch"] = {"limit": a.limit, "max_green": a.max_green, "steps": hist}
            if adj:
                r["camera"] = cam
                r["reason"] = r.get("reason", "") + (f"；破圖檢查：拉伸 {first:.1f}%→{last:.1f}%，"
                                                     + (f"橫移仍破圖（細網／欄杆類），改用 {cam['move']}" if swapped else "已降低強度"))
    print(f"{changed}/{len(sel)} shots turned down (limit {a.limit}, max {a.max_green}% stretched pixels in the worst frame)")
    if a.apply:
        bak = sp.with_name(sp.stem + ".before_stretch.json")
        if not bak.exists():
            shutil.copy2(sp, bak)
        sp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        print("updated", sp, "(backup", bak.name + ")")


if __name__ == "__main__":
    main()
