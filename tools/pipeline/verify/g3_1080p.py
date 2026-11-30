"""G3 1080p final (human gate): everything S9 checks, plus first/last frame = cover, no long black run, and the
final file 03-mv-out/<book>_1080p.mp4 (when built) carries exactly the S9 MV's video+audio plus an attached_pic.

The gate itself is only recorded by `pipeline.py approve <book> G3 --user-approved --note "<the user's own OK words>"`.
Read-only. A missing final file is a WARN (build it with tools/pipeline/make_final.py <book> --p1080), not an ERROR,
so the user can approve before the copy exists; an existing but different final file is an ERROR.
"""
from pathlib import Path
import numpy as np
import config
from . import _media as M
from . import s9_1080p
from .g2_mv import CH, CW, _cover_ref, _frames_gray, _ncc
from .s7_out import _stream_md5


def check(book_dir):
    book_dir = Path(book_dir)
    book = book_dir.name
    out = list(s9_1080p.check(book_dir))
    tlp, _, mv = s9_1080p.s9_paths(book_dir)
    if any(lv == "ERROR" for lv, _, _ in out) or not mv.exists():
        return out                                    # S9 problems first; the rest needs a readable MV
    tl = M.load_json(tlp)
    d = M.duration(M.probe(mv))

    # cover on first / last frame (WARN only: crossfades)
    ref = _cover_ref(book, tl) if tl.get("book_cover") else None
    if ref is None:
        out.append(("INFO", "G3_COVER_SKIPPED", "no book_cover / page-01 reference; cover similarity skipped"))
    else:
        def best(times):
            sims = []
            for t in times:
                fr = _frames_gray(mv, CW, CH, f"scale={CW}:{CH},", ss=max(0.0, t), n=1)
                if len(fr):
                    sims.append(_ncc(fr[0], ref))
            return max(sims) if sims else 0.0
        for name, s in (("first", best([0.2, 0.8])), ("last", best([d - 1.2, d - 0.5]))):
            if s < config.COVER_SIM_MIN:
                out.append(("WARN", "G3_COVER_MISMATCH", f"{name} frame vs page-01 similarity {s:.2f} < {config.COVER_SIM_MIN}"))
            else:
                out.append(("INFO", "G3_COVER_OK", f"{name} frame vs page-01 similarity {s:.2f}"))

    # black run
    fr = _frames_gray(mv, 32, 18, f"fps={config.BLACK_SAMPLE_FPS},scale=32:18,")
    means = fr.reshape(len(fr), -1).mean(axis=1) if len(fr) else np.array([])
    run = best_run = 0
    for m in means:
        run = run + 1 if m <= config.BLACK_MEAN_MAX else 0
        best_run = max(best_run, run)
    black_s = best_run / config.BLACK_SAMPLE_FPS
    if black_s > config.BLACK_FRAME_MAX_S:
        out.append(("ERROR", "G3_BLACK", f"all-black stretch of ~{black_s:.1f}s > {config.BLACK_FRAME_MAX_S}s"))
    else:
        out.append(("INFO", "G3_NO_BLACK", f"longest black run ~{black_s:.1f}s"))

    # final copy in 03-mv-out
    dst = config.OUT_DIR / f"{book}{config.S9_FINAL_SUFFIX}"
    if not dst.exists():
        out.append(("WARN", "G3_FINAL_NOT_BUILT", f"{dst.name} not built yet (make_final.py {book} --p1080)"))
    else:
        info = M.probe(dst)
        if not info:
            out.append(("ERROR", "G3_FINAL_UNREADABLE", f"ffprobe cannot read {dst.name}"))
        else:
            a, b = _stream_md5(mv), _stream_md5(dst)
            if a and a == b:
                out.append(("INFO", "G3_FINAL_IDENTICAL", f"{dst.name} video+audio streams identical to {mv.name}"))
            else:
                out.append(("ERROR", "G3_FINAL_NOT_IDENTICAL", f"{dst.name} streams differ from {mv.name}"))
            if not any(s.get("disposition", {}).get("attached_pic") for s in info.get("streams", [])):
                out.append(("ERROR", "G3_FINAL_NO_COVER_PIC", f"{dst.name} has no attached_pic stream"))
    return out
