#!/usr/bin/env python3
"""S9 helper: derive 02-mv/<book>/timeline_hires.json from timeline.json + the S8 upscaled images.

  python -X utf8 tools/pipeline/make_hires_timeline.py <book> [--force] [--check]

timeline_hires.json = timeline.json copied as is (shots, lyrics, focus, layouts, end, fade_out, book_cover, crops ...)
plus two fields:  hires_dir   (relative to the project root, e.g. _hires_stage/<book>/out)
                  hires_scale (4 or 2, from config.BOOK_UPSCALE: 4x -> 4, 2blend -> 2)
render_mv.py / colab_depthflow_book.py then read <hires_dir>/<key>.webp (and cover.webp) instead of cropping pages.
timeline.json is never modified. Checks before writing (any failure -> nothing written):
  every shot key has out/<key>.webp, size = manifest size * scale (aspect also equals the timeline crop's), cover.webp when book_cover.
  --check  run the checks only.   --force  replace an existing timeline_hires.json (old one renamed timeline_hires.json.bak-<time>).
bouncing-jumping-me is refused (needs the original timeline.json with a provisional c18; handled separately).
"""
import argparse, json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import config  # noqa: E402

SCALE = {"4x": 4, "2blend": 2}
REFUSED = {"bouncing-jumping-me": "needs the ORIGINAL timeline.json (not timeline_clean.json) with a provisional c18; not handled by this tool yet"}


def build(book, mv_dir=None, stage_root=None):
    """Return (timeline_dict, errors). Reads only."""
    from PIL import Image
    errs = []
    if book in REFUSED:
        return None, [f"{book} refused: {REFUSED[book]}"]
    cfg = config.BOOK_UPSCALE.get(book)
    if cfg is None:
        return None, [f"{book} is not in config.BOOK_UPSCALE (S8 not decided)"]
    if cfg.get("mode") not in SCALE:
        return None, [f"BOOK_UPSCALE mode {cfg.get('mode')!r} not in {sorted(SCALE)}"]
    scale = SCALE[cfg["mode"]]
    bdir = Path(mv_dir or config.MV_DIR) / book
    tl_path = bdir / cfg.get("timeline", config.timeline_name(book))
    if tl_path.name != "timeline.json":
        return None, [f"{tl_path.name}: only timeline.json is supported"]
    stage = Path(stage_root or config.HIRES_STAGE) / book
    try:
        T = json.loads(tl_path.read_text(encoding="utf-8"))
        man = json.loads((stage / "manifest.json").read_text(encoding="utf-8"))
    except Exception as e:
        return None, [f"cannot read timeline/manifest: {e}"]
    out = stage / "out"
    keys = sorted({k for _, k in T["shots"]})
    if T.get("book_cover"):
        keys.append("cover")
    for k in keys:
        f = out / f"{k}.webp"
        if k not in man:
            errs.append(f"{k}: not in manifest.json"); continue
        if not f.exists() or f.stat().st_size == 0:
            errs.append(f"{k}: {f} missing or empty"); continue
        try:
            with Image.open(f) as im:
                im.load(); got = im.size
        except Exception as e:
            errs.append(f"{k}: unreadable ({e})"); continue
        want = (man[k]["size"][0] * scale, man[k]["size"][1] * scale)
        if got != want:
            errs.append(f"{k}: size {got} != manifest size * {scale} = {want}")
        if k != "cover":
            x0, y0, x1, y1 = T["crops"][k]
            if abs(got[0] / got[1] - (x1 - x0) / (y1 - y0)) > 0.01 * got[0] / got[1]:
                errs.append(f"{k}: aspect {got[0]/got[1]:.4f} != timeline crop {(x1-x0)/(y1-y0):.4f}")
    if errs:
        return None, errs
    try:
        hires_dir = out.relative_to(config.ROOT).as_posix()
    except ValueError:
        hires_dir = str(out)
    H = dict(T)
    H["hires_dir"] = hires_dir
    H["hires_scale"] = scale
    return H, []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("book")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mv-dir", default=None, help="scratch override of 02-mv (tests)")
    ap.add_argument("--stage-root", default=None, help="scratch override of _hires_stage (tests)")
    a = ap.parse_args()
    H, errs = build(a.book, a.mv_dir, a.stage_root)
    if errs:
        print(f"REFUSED {a.book}:"); [print("  -", e) for e in errs]
        return 1
    dst = Path(a.mv_dir or config.MV_DIR) / a.book / "timeline_hires.json"
    print(f"{a.book}: checks OK ({len({k for _, k in H['shots']})} shot keys{' + cover' if H.get('book_cover') else ''}, x{H['hires_scale']}, hires_dir={H['hires_dir']})")
    if a.check:
        return 0
    if dst.exists():
        if not a.force:
            print(f"REFUSED: {dst} already exists (use --force; the old file is kept as .bak-<time>)")
            return 1
        bak = dst.with_name(f"{dst.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        dst.rename(bak)
        print("old file kept:", bak)
    dst.write_text(json.dumps(H, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wrote", dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
