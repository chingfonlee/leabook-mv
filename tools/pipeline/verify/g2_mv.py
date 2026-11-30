"""G2 composite 480p: length, cover first/last frame, no long black run, fresh, sharp (WARN).

Source file: status.json 'final_mv' > config.FINAL_MV_OVERRIDES > config.FINAL_MV_DEFAULT (see _media.final_mv_path).
Read-only: ffmpeg only decodes frames to stdout. Sharpness metric = tools/check/sharp.py (mean |laplacian| of
the top 60% of the frame at native res, plus frame-to-frame swing), sampled in SHARP_WINDOWS 0.5 s windows
inside the non-cover body of the video.
"""
import subprocess
from pathlib import Path
import numpy as np
import config
from . import _media as M

CW, CH = 96, 54   # cover-compare thumbnail


def _frames_gray(path, w, h, vf_extra="", ss=None, t=None, n=None):
    cmd = ["ffmpeg", "-v", "error"]
    if ss is not None:
        cmd += ["-ss", f"{ss:.3f}"]
    cmd += ["-i", str(path)]
    if t is not None:
        cmd += ["-t", f"{t:.3f}"]
    if n is not None:
        cmd += ["-frames:v", str(n)]
    cmd += ["-an", "-vf", f"{vf_extra}format=gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w)


def _cover_ref(book, tl=None):
    """page-01 fitted (letterboxed, centred) into a CWxCH gray thumbnail."""
    from PIL import Image
    pd = (tl or {}).get("pages_dir")
    pg = ((tl or {}).get("book_cover") or {}).get("page")
    p = config.ROOT / pd / pg if pd and pg else config.SRC_BOOKS / book / config.PAGE_PATTERN.format(1)
    if not p.exists():
        return None
    with Image.open(p) as im:
        im = im.convert("L")
        s = CW / im.width
        im = im.resize((CW, max(1, round(im.height * s))))
    canvas = Image.new("L", (CW, CH), 0)
    canvas.paste(im, (0, (CH - im.height) // 2))
    return np.asarray(canvas, np.float32)


def _ncc(a, b):
    a = a.astype(np.float32).ravel() - a.mean()
    b = b.astype(np.float32).ravel() - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 0 else 0.0


def _sharp(path, ss, W, H):
    h2 = int(H * 0.6)
    f = _frames_gray(path, W, h2, f"crop={W}:{h2}:0:0,", ss=ss, t=0.5).astype(np.float32)
    if len(f) < 3:
        return None
    lap = np.abs(4 * f[:, 1:-1, 1:-1] - f[:, :-2, 1:-1] - f[:, 2:, 1:-1] - f[:, 1:-1, :-2] - f[:, 1:-1, 2:]).mean(axis=(1, 2))
    return float(lap.mean()), float(100 * np.abs(np.diff(lap)).mean() / lap.mean()) if lap.mean() else 0.0


def check(book_dir):
    book_dir = Path(book_dir)
    book = book_dir.name
    tlp = M.timeline_path(book_dir)
    tl = M.load_json(tlp)
    if tl is None:
        return [("ERROR", "G2_NO_TIMELINE", "timeline.json missing or unreadable")]
    f = M.final_mv_path(book_dir)
    if not f.exists():
        return [("ERROR", "G2_MV_MISSING", f"{f} missing")]
    info = M.probe(f)
    d = M.duration(info) if info else None
    vs = M.video_stream(info) if info else None
    if not d or not vs:
        return [("ERROR", "G2_MV_UNREADABLE", f"ffprobe cannot read {f.name}")]
    W, H = int(vs["width"]), int(vs["height"])
    out = M.check_duration("G2_DURATION", f.name, d, book_dir, tl)

    # freshness
    fm = M.mtime(f)
    if fm < M.mtime(tlp):
        out.append(("ERROR", "STALE", f"{f.name} older than {tlp.name}; re-render"))
    ddir = book_dir / config.s5_depth_dir_name(book)
    clips = list(ddir.glob("shot_*.mp4")) if ddir.is_dir() else []
    if clips and fm < max(M.mtime(p) for p in clips):
        out.append(("ERROR", "STALE_DEPTH", f"{f.name} older than newest {ddir.name} clip; re-render"))

    # cover similarity: first/last frame vs page-01 (WARN only: crossfades)
    ref = _cover_ref(book, tl) if tl.get("book_cover") else None
    if not tl.get("book_cover"):
        out.append(("INFO", "G2_NO_COVER_SET", "no book_cover in timeline; cover similarity skipped"))
    elif ref is None:
        out.append(("WARN", "G2_NO_PAGE01", "page-01.webp missing; cover similarity skipped"))
    else:
        def best(times):
            sims = []
            for t in times:
                fr = _frames_gray(f, CW, CH, f"scale={CW}:{CH},", ss=max(0.0, t), n=1)
                if len(fr):
                    sims.append(_ncc(fr[0], ref))
            return max(sims) if sims else 0.0
        s0 = best([0.2, 0.8])
        s1 = best([d - 1.2, d - 0.5])
        for name, s in (("first", s0), ("last", s1)):
            if s < config.COVER_SIM_MIN:
                out.append(("WARN", "G2_COVER_MISMATCH", f"{name} frame vs page-01 similarity {s:.2f} < {config.COVER_SIM_MIN}"))
            else:
                out.append(("INFO", "G2_COVER_OK", f"{name} frame vs page-01 similarity {s:.2f}"))

    # black run
    fr = _frames_gray(f, 32, 18, f"fps={config.BLACK_SAMPLE_FPS},scale=32:18,")
    means = fr.reshape(len(fr), -1).mean(axis=1) if len(fr) else np.array([])
    run = best_run = 0
    for m in means:
        run = run + 1 if m <= config.BLACK_MEAN_MAX else 0
        best_run = max(best_run, run)
    black_s = best_run / config.BLACK_SAMPLE_FPS
    if black_s > config.BLACK_FRAME_MAX_S:
        out.append(("ERROR", "G2_BLACK", f"all-black stretch of ~{black_s:.1f}s > {config.BLACK_FRAME_MAX_S}s"))
    else:
        out.append(("INFO", "G2_NO_BLACK", f"longest black run ~{black_s:.1f}s"))

    # sharpness (WARN)
    cb = tl.get("book_cover") or {}
    lo = float(cb.get("intro", 0)) + 1.0
    hi = d - float(cb.get("outro", 0)) - 2.0
    if hi > lo:
        res = [r for r in (_sharp(f, lo + (hi - lo) * (i + 0.5) / config.SHARP_WINDOWS, W, H)
                           for i in range(config.SHARP_WINDOWS)) if r]
        if res:
            mean = float(np.mean([r[0] for r in res]))
            swing = float(np.mean([r[1] for r in res]))
            msg = f"sharpness mean|lap| {mean:.2f}, swing {swing:.1f}%"
            if mean < config.SHARPNESS_MIN:
                out.append(("WARN", "G2_SOFT", f"{msg} < {config.SHARPNESS_MIN}"))
            elif swing > config.SHARP_SWING_MAX_PCT:
                out.append(("WARN", "G2_PULSING", f"{msg} > {config.SHARP_SWING_MAX_PCT}% (shimmer)"))
            else:
                out.append(("INFO", "G2_SHARP", msg))
    out += M.loudness_rows("G2_LOUDNESS", f, book)
    return out
