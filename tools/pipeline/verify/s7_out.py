"""S7 final: 03-mv-out/<book>_480p.mp4 identical to the G2 source, with an attached_pic stream.

Strict spec = sha256 equal. But attaching the cover picture necessarily changes the file bytes, so a file that
differs only by the attached picture would always fail. Therefore: sha256 equal -> INFO; else compare the md5 of
the copied video+audio streams (ffmpeg -map 0:V -map 0:a -c copy -f md5, stdout only): equal -> WARN
S7_REMUXED (only container/attached pic differ); different -> ERROR S7_NOT_IDENTICAL.
"""
import subprocess
from pathlib import Path
import config
from . import _media as M


def _stream_md5(p):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-map", "0:V", "-map", "0:a?", "-c", "copy",
                        "-f", "md5", "-"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def check(book_dir):
    book_dir = Path(book_dir)
    book = book_dir.name
    src = M.final_mv_path(book_dir)
    dst = config.OUT_DIR / f"{book}_480p.mp4"
    out = []
    if not src.exists():
        return [("ERROR", "S7_SOURCE_MISSING", f"G2 source {src} missing")]
    if not dst.exists():
        return [("ERROR", "S7_OUT_MISSING", f"{dst} missing")]
    if src.stat().st_size != dst.stat().st_size or M.sha256_file(src) != M.sha256_file(dst):
        a, b = _stream_md5(src), _stream_md5(dst)
        if a and a == b:
            out.append(("WARN", "S7_REMUXED", f"{dst.name} bytes differ from {src.name} but video+audio streams "
                        "are identical (cover picture attached)"))
        else:
            out.append(("ERROR", "S7_NOT_IDENTICAL", f"{dst.name} differs from {src.name} (sha256 and stream md5)"))
    else:
        out.append(("INFO", "S7_IDENTICAL", f"{dst.name} == {src.name}"))
    info = M.probe(dst)
    if not info:
        out.append(("ERROR", "S7_UNREADABLE", f"ffprobe cannot read {dst.name}"))
    elif not any(s.get("disposition", {}).get("attached_pic") for s in info.get("streams", [])):
        out.append(("ERROR", "S7_NO_COVER_PIC", f"{dst.name} has no attached_pic stream"))
    return out
