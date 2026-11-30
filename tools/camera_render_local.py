"""Render camera_script.json shots (or a camera-emotion gallery) on THIS machine's GPU with DepthFlow. Preview res only.

Run with the DepthFlow venv:
  tools/.venv-depthflow/Scripts/python -X utf8 tools/camera_render_local.py 02-mv/<book>/camera_script.json [--only 0,3] [--max-dur 6]
      -> 02-mv/<book>/depth_choreo480/shot_XX.mp4  (+ grid.mp4 of the rendered shots with their labels)
  tools/.venv-depthflow/Scripts/python -X utf8 tools/camera_render_local.py --gallery IMG [--emotion longing] [--dur 5] [--out DIR]
      no --emotion: one clip per emotion (its signature move) = "how does each feeling move?"
      --emotion X : one clip per candidate move of X        = "how many ways can the camera say X?"
      -> DIR/clip_NN.mp4, DIR/grid.mp4 (labelled), DIR/index.html
"""
import argparse, json, math, os, subprocess, sys, tempfile, time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "colab_setup"))
import camera_planner as cp  # noqa: E402

PY = sys.executable
FONT = next((f for f in ("C:/Windows/Fonts/msjh.ttc", "C:/Windows/Fonts/mingliu.ttc", "C:/Windows/Fonts/arial.ttf")
             if Path(f).exists()), None)


def prep(img, height):
    s = height / img.height
    w, h = int(round(img.width * s / 2)) * 2, int(round(img.height * s / 2)) * 2
    return img.resize((w, h), Image.LANCZOS)


DEPTH = {"method": "depthflow", "model": "small"}       # set from --depth-method / --depth-model


def depth_maps(shots_dir, depth_dir):
    """depthflow = DepthFlow's own 518-px estimator (same as Colab); df518/guided/hires/fusion = depth_hires.py, full size."""
    env = None
    if DEPTH["method"] == "depthflow":
        if DEPTH["model"] != "small":
            depth_dir = Path(str(depth_dir) + f"_{DEPTH['model']}")
        cmd = [PY, "-X", "utf8", str(HERE / "colab_setup" / "depthflow_depth.py"), str(shots_dir), str(depth_dir)]
        env = dict(os.environ, DF_DEPTH_MODEL=DEPTH["model"])
    else:
        depth_dir = Path(str(depth_dir) + f"_{DEPTH['method']}_{DEPTH['model']}")
        cmd = [PY, "-X", "utf8", str(HERE / "colab_setup" / "depth_hires.py"), str(shots_dir), str(depth_dir),
               "--method", DEPTH["method"], "--model", DEPTH["model"]]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    print((r.stdout or r.stderr).strip().splitlines()[-1], flush=True)
    if r.returncode:
        raise SystemExit(r.stderr[-800:])
    return Path(depth_dir)


def render(png, out, dur, fps, spec, ssaa, npy):
    tmp = Path(tempfile.mkdtemp()) / "spec.json"
    tmp.write_text(json.dumps(spec), encoding="utf-8")
    r = subprocess.run([PY, "-X", "utf8", str(HERE / "colab_setup" / "depthflow_choreo_shot.py"), str(png), str(out),
                        f"{dur:.3f}", str(fps), str(tmp), str(ssaa), str(npy)], capture_output=True, text=True)
    if r.returncode or not Path(out).exists():
        raise SystemExit(f"render failed {out}:\n{(r.stderr or r.stdout)[-1200:]}")
    print(f"  ok {Path(out).name} {spec['move']} {dur:.1f}s", flush=True)


def label_png(text, sub, w, path):
    h = 54
    im = Image.new("RGB", (w, h), (18, 18, 22))
    d = ImageDraw.Draw(im)
    f1 = ImageFont.truetype(FONT, 22) if FONT else ImageFont.load_default()
    f2 = ImageFont.truetype(FONT, 15) if FONT else ImageFont.load_default()
    d.text((10, 4), text, font=f1, fill=(240, 240, 240))
    d.text((10, 32), sub, font=f2, fill=(170, 170, 180))
    im.save(path)


def grid(clips, labels, out, cols, cell_w):
    """Labelled side-by-side comparison of clips (all cut to the shortest)."""
    tmpd = Path(tempfile.mkdtemp())
    args, fc, n = ["ffmpeg", "-y", "-v", "error"], [], len(clips)
    for i, (c, (t, s)) in enumerate(zip(clips, labels)):
        lp = tmpd / f"l{i}.png"; label_png(t, s, cell_w, lp)
        args += ["-i", str(c), "-i", str(lp)]
        fc.append(f"[{2*i}:v]scale={cell_w}:{cell_w}:force_original_aspect_ratio=decrease,"
                  f"pad={cell_w}:{cell_w}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[v{i}];[{2*i+1}:v][v{i}]vstack[c{i}]")   # fixed square cell: mixed aspect ratios must not overlap in xstack
    rows = math.ceil(n / cols)
    blank_needed = rows * cols - n
    cells = [f"[c{i}]" for i in range(n)]
    if blank_needed:
        fc.append(f"[c0]split={blank_needed + 1}[c0s]" + "".join(f"[b{j}]" for j in range(blank_needed)))
        cells[0] = "[c0s]"
        for j in range(blank_needed):
            fc.append(f"[b{j}]drawbox=c=black:t=fill[bb{j}]")
            cells.append(f"[bb{j}]")
    # explicit layout: x = col*W, y = row*H, with W/H of the first cell
    layout = "|".join(("+".join(["w0"] * (k % cols)) or "0") + "_" + ("+".join(["h0"] * (k // cols)) or "0")
                      for k in range(rows * cols))
    fc.append("".join(cells) + f"xstack=inputs={rows*cols}:layout={layout}:shortest=1[g]")
    args += ["-filter_complex", ";".join(fc), "-map", "[g]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
             "-pix_fmt", "yuv420p", str(out)]
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("grid failed:\n" + r.stderr[-1500:])
    print("grid ->", out, flush=True)


def html(out_dir, items, title):
    cards = "\n".join(
        f'<figure><video src="{Path(c).name}" autoplay loop muted playsinline></video>'
        f'<figcaption><b>{t}</b><br><small>{s}</small><br><code>{json.dumps(spec, ensure_ascii=False)}</code></figcaption></figure>'
        for c, t, s, spec in items)
    (out_dir / "index.html").write_text(f"""<!doctype html><meta charset="utf-8"><title>{title}</title>
<style>body{{background:#111;color:#ddd;font-family:system-ui,"Microsoft JhengHei";margin:16px}}
main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:14px}}
figure{{margin:0;background:#1b1b20;border-radius:8px;overflow:hidden}}video{{width:100%;display:block}}
figcaption{{padding:8px 10px}}code{{font-size:11px;color:#8a8;word-break:break-all}}</style>
<h2>{title}</h2><main>{cards}</main>""", encoding="utf-8")


def gallery(a):
    img = prep(Image.open(a.gallery).convert("RGB"), a.height)
    out_dir = Path(a.out) if a.out else Path(a.gallery).parent / ("camera_gallery_" + ("moves" if a.all_moves else a.emotion or "all"))
    work = out_dir / "_work"; (work / "shots").mkdir(parents=True, exist_ok=True)
    png = work / "shots" / "shot_00.png"; img.save(png)
    ddir = depth_maps(work / "shots", work / "depth")
    vertical = img.width / img.height <= 16 / 9
    axis = [0.0, 1.0] if vertical else [1.0, 0.0]
    if a.all_moves:                                   # every move once, each with the emotion that uses it most
        jobs = [(max(cp.EMOTIONS, key=lambda n: cp.EMOTIONS[n]["moves"].get(m, 0)), m) for m in cp.cm.MOVES]
        title = f"全部 {len(jobs)} 種運鏡"
    elif a.emotion:
        e = cp.EMOTIONS[a.emotion]
        jobs = [(a.emotion, m) for m in e["moves"]]
        title = f"「{e['zh']}」的 {len(jobs)} 種說法"
    else:
        jobs = [(name, max(e["moves"], key=e["moves"].get)) for name, e in cp.EMOTIONS.items()]
        title = "每種情緒的招牌運鏡"
    items, clips, labels = [], [], []
    for n, (emo, move) in enumerate(jobs):
        e = cp.EMOTIONS[emo]
        d = [0.8, 0.6] if move == "diagonal_push" else axis
        spec = {"move": move, "intensity": round(0.45 + 0.35 * e["a"], 2), "dir": d, "anchor": [0.0, 0.0],
                "parallax": round(0.12 + 0.12 * e["a"] + 0.04, 3),
                "easing": e["easing"] if move not in ("breathing", "float", "tremble", "heartbeat") else "linear",
                "fx": dict(e["fx"]), "bpm": a.bpm}
        out = out_dir / f"clip_{n:02d}.mp4"
        if a.redo or not out.exists():
            t0 = time.time()
            render(png, out, a.dur, a.fps, spec, a.ssaa, ddir / "shot_00.npy")
            print(f"     {time.time() - t0:.1f}s wall", flush=True)
        t = f"{e['zh']} · {move}"
        s = f"{spec['easing']}  強度 {spec['intensity']}  視差 {spec['parallax']}"
        items.append((out, t, s, spec)); clips.append(out); labels.append((t, s))
    html(out_dir, items, title)
    grid(clips, labels, out_dir / "grid.mp4", cols=a.cols, cell_w=a.cell)


def profile(T):
    """Per-book camera settings chosen by art style (timeline.json camera_profile; CAMERA-NARRATIVE.md §9)."""
    p = dict(T.get("camera_profile") or {})
    p.setdefault("depth_model", "small"); p.setdefault("depth_method", "depthflow")
    p.setdefault("stretch_max", float(T.get("camera_stretch_max", 1.5)))
    return p


def use_profile(T, a):
    """CLI flags win; otherwise the book's profile decides the depth estimator."""
    p = profile(T)
    DEPTH.update(method=a.depth_method or p["depth_method"], model=a.depth_model or p["depth_model"])
    return p


def script_mode(a):
    doc = json.load(open(a.script, encoding="utf-8"))
    tl = Path(doc["timeline"])
    T = json.load(open(tl, encoding="utf-8"))
    use_profile(T, a)
    print(f"depth: {DEPTH['method']}/{DEPTH['model']}", flush=True)
    book = tl.parent
    pages = Path(T["pages_dir"])
    if not pages.is_absolute() and not pages.exists():
        pages = book.parent.parent / pages
    out_dir = Path(a.out) if a.out else book / f"depth_choreo{a.height}"
    work = out_dir / "_work"; (work / "shots").mkdir(parents=True, exist_ok=True)
    only = {int(x) for x in a.only.split(",")} if a.only else None
    sel = [r for r in doc["shots"] if only is None or r["index"] in only]
    for r in sel:
        x0, y0, x1, y1 = T["crops"][r["page_id"]]
        png = work / "shots" / f"shot_{r['index']:02d}.png"
        if not png.exists():
            prep(Image.open(pages / f"page-{r['page_id'][1:3]}.webp").convert("RGB").crop((x0, y0, x1, y1)), a.height).save(png)
    ddir = depth_maps(work / "shots", work / "depth")
    clips, labels = [], []
    for r in sel:
        out = out_dir / f"shot_{r['index']:02d}.mp4"
        dur = min(r["duration"], a.max_dur) if a.max_dur else r["duration"]
        if a.redo or not out.exists():
            render(work / "shots" / f"shot_{r['index']:02d}.png", out, dur, a.fps, r["camera"], a.ssaa,
                   ddir / f"shot_{r['index']:02d}.npy")
        e = cp.EMOTIONS[r["emotion"]]["zh"]
        clips.append(out)
        labels.append((f"{r['shot_id']} {r['page_id']} · {e} · {r['camera']['move']}",
                       f"{cp.SECTIONS[r['section']]['zh']}  {r['lyrics'][:22]}"))
    if len(clips) > 1:
        grid(clips, labels, out_dir / "grid.mp4", cols=a.cols, cell_w=a.cell)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script", nargs="?")
    ap.add_argument("--gallery", default=None)
    ap.add_argument("--emotion", default=None, choices=list(cp.EMOTIONS))
    ap.add_argument("--all-moves", action="store_true", help="gallery: one clip per camera move (all 15)")
    ap.add_argument("--only", default=None)
    ap.add_argument("--max-dur", type=float, default=None, help="cap clip length for quick looks")
    ap.add_argument("--dur", type=float, default=5.0)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--ssaa", type=float, default=1.5)
    ap.add_argument("--bpm", type=float, default=90)
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--cell", type=int, default=480, help="grid cell width (px)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--depth-method", default=None, choices=["depthflow", "df518", "guided", "hires", "fusion"],
                    help="default: book camera_profile, else depthflow (same 518-px maps as Colab); others = depth_hires.py")
    ap.add_argument("--depth-model", default=None, choices=["small", "base", "large"], help="default: book camera_profile, else small")
    a = ap.parse_args()
    DEPTH.update(method=a.depth_method or "depthflow", model=a.depth_model or "small")   # gallery mode; script mode reads the profile
    if a.gallery:
        gallery(a)
    elif a.script:
        script_mode(a)
    else:
        ap.error("give camera_script.json or --gallery IMG")


if __name__ == "__main__":
    main()
