"""S7: build 03-mv-out/<book>_480p.mp4 from the G2 final MV + the book cover as an attached_pic (-c copy).

  python -X utf8 tools/pipeline/make_final.py <book> [--out-dir DIR] [--mv-dir DIR] [--force] [--dry-run] [--p1080]

--p1080: S9 variant. Source = the composed 1080p MV (02-mv/<book>/preview/<S9_MV_NAME>, config.BOOK_S9 override) and
target = 03-mv-out/<book>_1080p.mp4. Same rules otherwise (cover attached_pic, -c copy, never overwrite).

- G2 source is resolved exactly like `verify` does (status.json final_mv > config overrides > default).
- Cover = timeline book_cover.page (default page-01) converted to a JPEG (high quality) and attached with
  `-disposition:v:1 attached_pic`; video and audio are stream-copied (no re-encode).
- Refuses to overwrite an existing target unless --force (then asks nothing: only use --force when the user said
  to replace). Writes to a temp name next to the target, then renames, so a failure never leaves a half file.
- --out-dir (default 03-mv-out) lets you test into a temp dir.
"""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config
from verify import _media as M


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("book")
    ap.add_argument("--out-dir", default=None, help="default: 03-mv-out")
    ap.add_argument("--mv-dir", default=None, help="default: 02-mv")
    ap.add_argument("--force", action="store_true", help="overwrite an existing output (only if the user said replace)")
    ap.add_argument("--dry-run", action="store_true", help="print the plan and the ffmpeg command, write nothing")
    ap.add_argument("--p1080", action="store_true", help="S9: build 03-mv-out/<book>_1080p.mp4 from the composed 1080p MV")
    a = ap.parse_args()

    bd = Path(a.mv_dir or config.MV_DIR) / a.book
    if not bd.is_dir():
        sys.exit(f"no such book dir: {bd}")
    if a.p1080:
        src = bd / "preview" / config.BOOK_S9.get(a.book, {}).get("mv", config.S9_MV_NAME)
    else:
        src = M.final_mv_path(bd)
    if not src.exists():
        sys.exit(f"{'S9' if a.p1080 else 'G2'} source missing: {src}")
    tl = M.load_json(M.timeline_path(bd)) or {}
    pd, pg = tl.get("pages_dir"), (tl.get("book_cover") or {}).get("page")
    cover = config.ROOT / pd / pg if pd and pg else config.SRC_BOOKS / a.book / config.PAGE_PATTERN.format(1)
    if not cover.exists():
        sys.exit(f"cover page missing: {cover}")
    out_dir = Path(a.out_dir) if a.out_dir else config.OUT_DIR
    suffix = config.S9_FINAL_SUFFIX if a.p1080 else "_480p.mp4"
    dst = out_dir / f"{a.book}{suffix}"
    if dst.exists() and not a.force:
        sys.exit(f"REFUSED: {dst} already exists (never overwrite a final output; use a different --out-dir, "
                 "or --force only when the user said to replace it)")
    print(f"source: {src}\ncover:  {cover}\ntarget: {dst}")
    with tempfile.TemporaryDirectory() as td:
        jpg = Path(td) / "cover.jpg"
        tmp = out_dir / f".{a.book}{suffix.replace('.mp4', '')}.partial.mp4"
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-i", str(jpg),
               "-map", "0:v:0", "-map", "0:a:0?", "-map", "1:v:0", "-c", "copy",
               "-disposition:v:1", "attached_pic", "-movflags", "+faststart", str(tmp)]
        print("ffmpeg:", " ".join(cmd))
        if a.dry_run:
            print("(dry-run: nothing written)")
            return 0
        from PIL import Image
        with Image.open(cover) as im:
            im.convert("RGB").save(jpg, "JPEG", quality=92)
        out_dir.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(cmd)
        if r.returncode != 0 or not tmp.exists():
            tmp.unlink(missing_ok=True)
            sys.exit("ffmpeg failed; nothing written")
        tmp.replace(dst)   # --force: replaces the old file only after the new one is complete
    info = M.probe(dst)
    ok = info and any(s.get("disposition", {}).get("attached_pic") for s in info["streams"])
    print(f"wrote {dst} ({dst.stat().st_size} bytes); attached_pic={'yes' if ok else 'NO'}")
    if a.p1080:
        print(f"next: pipeline.py verify {a.book} --stage G3 (checks this file); G3 itself only via approve --user-approved")
    else:
        print(f"next: pipeline.py verify {a.book} --stage S7 ; then record {a.book} S7 --cmd \"make_final.py {a.book}\"")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
