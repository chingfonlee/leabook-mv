"""S5 depth clips: one shot_XX.mp4 per shot, 60 fps, long enough, fresh.

Two modes (config.s5_mode): 'legacy' (the six finished books) = Colab clips in depth_gpu480 (or the per-book
depth_dir) + a log with BOOK_DEPTH_OK; 'camera' (new books) = local narrative-camera clips from
tools/camera_render_local.py in depth_choreo480, which needs timeline camera_profile + camera_script.json
(shot count must match, clips 480 high and newer than camera_script.json); no log marker is required there.

Staleness: if status.json stages.S5.depth_input_hash exists (see _media.depth_input_hash) it decides
(ERROR STALE when crops/shots/end changed). Otherwise falls back to mtime vs timeline.json, as WARN only,
because lyrics-only edits also bump the timeline mtime.
The 'colab sessions' check is intentionally NOT done here (no Colab calls from verify).
"""
import re
from pathlib import Path
import config
from . import _media as M

FPS_TOL = 0.5
LEN_TOL = 0.05   # clip may be a hair shorter than the shot due to frame rounding


def check(book_dir):
    book_dir = Path(book_dir)
    tlp = M.timeline_path(book_dir)
    ex = config.exc(book_dir.name)
    tl = M.load_json(tlp)
    if tl is None:
        return [("ERROR", "S5_NO_TIMELINE", "timeline.json missing or unreadable")]
    out = []
    mode = config.s5_mode(book_dir.name)
    cs_path = book_dir / "camera_script.json"
    if mode == "camera":
        if not tl.get("camera_profile"):
            out.append(("ERROR", "S5_NO_CAMERA_PROFILE", "timeline has no camera_profile; run skill leabook-camera-style first"))
        cs = M.load_json(cs_path)
        if cs is None:
            out.append(("ERROR", "S5_NO_CAMERA_SCRIPT", "camera_script.json missing; run camera_planner.py + camera_stretch_check.py --apply"))
        elif len(cs.get("shots", [])) != len(tl.get("shots", [])):
            out.append(("ERROR", "S5_CAMERA_SHOTS", f"camera_script has {len(cs.get('shots', []))} shots, timeline has "
                        f"{len(tl.get('shots', []))}; re-plan (camera_planner + camera_stretch_check)"))
        else:
            out.append(("INFO", "S5_CAMERA_SCRIPT_OK", f"camera_script.json {len(cs['shots'])} shots"))
    ddir = book_dir / config.s5_depth_dir_name(book_dir.name)
    if not ddir.is_dir():
        return out + [("ERROR", "S5_NO_DEPTH_DIR", f"{ddir} missing")]
    lens = M.shot_lengths(tl)
    clips = {int(m.group(1)): p for p in ddir.iterdir() if (m := re.fullmatch(r"shot_(\d+)\.mp4", p.name))}
    if len(clips) != len(lens):
        out.append(("ERROR", "S5_CLIP_COUNT", f"{len(clips)} clips in {ddir.name}, timeline has {len(lens)} shots"))
    for i, ln in enumerate(lens):
        p = clips.get(i)
        if p is None:
            out.append(("ERROR", "S5_CLIP_MISSING", f"shot_{i:02d}.mp4 missing"))
            continue
        info = M.probe(p)
        vs = M.video_stream(info) if info else None
        if not vs:
            out.append(("ERROR", "S5_CLIP_UNREADABLE", f"{p.name} not readable by ffprobe"))
            continue
        if mode == "camera" and vs.get("height") != config.S5_CAMERA_HEIGHT:
            out.append(("ERROR", "S5_CLIP_SIZE", f"{p.name} is {vs.get('height')} high, want {config.S5_CAMERA_HEIGHT}"))
        fps = M.fps_of(vs)
        if fps is None or abs(fps - config.FPS) > FPS_TOL:
            out.append(("ERROR", "S5_CLIP_FPS", f"{p.name} is {fps} fps, want {config.FPS}"))
        d = M.duration(info)
        if d is None or d < ln - LEN_TOL:
            out.append(("ERROR", "S5_CLIP_SHORT", f"{p.name} {d}s < shot length {ln:.2f}s"))
    extra = sorted(set(clips) - set(range(len(lens))))
    if extra:
        out.append(("WARN", "S5_EXTRA_CLIPS", f"clips beyond shot count: {extra}"))

    # freshness
    st = M.status_json(book_dir)
    rec = (st.get("stages", {}).get("S5") or {}).get("depth_input_hash")
    cur = M.depth_input_hash(tl)
    tlm = M.mtime(tlp)
    if rec:
        if rec != cur:
            out.append(("ERROR", "STALE", "crops/shots/end changed since depth was recorded (hash differs); re-run depth"))
        else:
            out.append(("INFO", "S5_HASH_OK", "depth_input_hash matches current timeline"))
    elif clips:
        oldest = min(M.mtime(p) for p in clips.values())
        if oldest < tlm:
            out.append(("WARN", "STALE", "oldest depth clip is older than timeline.json (no recorded hash, so a "
                        "lyrics-only edit cannot be ruled out); check crops/shots vs depth"))

    if mode == "camera":
        if clips and cs_path.exists() and min(M.mtime(p) for p in clips.values()) < M.mtime(cs_path):
            out.append(("ERROR", "STALE_CAMERA", "a depth clip is older than camera_script.json; re-render with "
                        "camera_render_local.py --height 480 --fps 60 --redo"))
        out.append(("INFO", "S5_LOG_SKIPPED", "camera mode: camera_render_local.py writes no BOOK_DEPTH_OK marker; "
                    "clip checks above replace it"))
        out.append(("INFO", "S5_COLAB_SKIPPED", "'colab sessions' check not performed (verify never calls Colab)"))
        return out

    # log (legacy Colab books)
    ln = ex.get("depth_log", "depth_run.log")
    logs = [p for p in (book_dir / "preview" / ln, book_dir / ln) if p.exists()]
    if not logs:
        out.append(("INFO" if ex.get("depth_log_optional") else "WARN", "S5_LOG_MISSING",
                    f"preview/{ln} not found" + (" (legacy book, per-book exception)" if ex.get("depth_log_optional") else "")))
    else:
        txt = logs[0].read_text(encoding="utf-8", errors="replace")
        if config.DEPTH_LOG_OK not in txt:
            out.append(("ERROR", "S5_LOG_NOT_OK", f"{logs[0].name} lacks {config.DEPTH_LOG_OK}"))
        else:
            out.append(("INFO", "S5_LOG_OK", f"{logs[0]} has {config.DEPTH_LOG_OK}"))
    out.append(("INFO", "S5_COLAB_SKIPPED", "'colab sessions' check not performed (verify never calls Colab)"))
    return out
