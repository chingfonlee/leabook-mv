"""S9 1080p: local 1080p depth clips (tools/local_depth_hires.py) + the composed 1080p MV (tools/render_mv.py on
timeline_hires.json). Read-only (ffprobe only).

Checks
- timeline_hires.json exists, has hires_dir (an existing folder) and shots.
- <depth_dir> (default config.S9_DEPTH_DIR_NAME, config.BOOK_S9 override) has one shot_XX.mp4 per shot: readable,
  config.S9_HEIGHT high, config.FPS fps, at least as long as the shot. report.json (written by local_depth_hires.py)
  must have an empty 'errors' list (WARN when missing).
- preview/<S9_MV_NAME>: readable, 1920x1080-class (height S9_HEIGHT), config.FPS, has audio, length = timeline end
  (+ config.COVER_EXTRA_S when book_cover is set) within DURATION_TOL_S.
- Fresh: the MV must not be older than the newest depth clip or timeline_hires.json (ERROR STALE_DEPTH / STALE).
"""
import re
from pathlib import Path
import config
from . import _media as M

FPS_TOL = 0.5
LEN_TOL = 0.05


def s9_paths(book_dir):
    book_dir = Path(book_dir)
    o = config.BOOK_S9.get(book_dir.name, {})
    return (book_dir / "timeline_hires.json", book_dir / o.get("depth_dir", config.S9_DEPTH_DIR_NAME),
            book_dir / "preview" / o.get("mv", config.S9_MV_NAME))


def check(book_dir):
    book_dir = Path(book_dir)
    tlp, ddir, mv = s9_paths(book_dir)
    tl = M.load_json(tlp)
    if tl is None:
        return [("ERROR", "S9_NO_TIMELINE_HIRES", f"{tlp.name} missing or unreadable (tools/pipeline/make_hires_timeline.py <book>)")]
    out = []
    hd = tl.get("hires_dir")
    if not hd:
        out.append(("ERROR", "S9_NO_HIRES_DIR", f"{tlp.name} has no hires_dir"))
    elif not (Path(hd) if Path(hd).is_absolute() else config.ROOT / hd).is_dir():
        out.append(("ERROR", "S9_HIRES_DIR_MISSING", f"hires_dir {hd} not found"))
    if not tl.get("shots"):
        return out + [("ERROR", "S9_NO_SHOTS", f"{tlp.name} has no shots")]

    # --- depth clips ---
    clips = {}
    if not ddir.is_dir():
        out.append(("ERROR", "S9_NO_DEPTH_DIR", f"{ddir} missing (tools/local_depth_hires.py <book> --fps 60 --ssaa 2.0)"))
    else:
        lens = M.shot_lengths(tl)
        clips = {int(m.group(1)): p for p in ddir.iterdir() if (m := re.fullmatch(r"shot_(\d+)\.mp4", p.name))}
        if len(clips) != len(lens):
            out.append(("ERROR", "S9_CLIP_COUNT", f"{len(clips)} clips in {ddir.name}, timeline_hires has {len(lens)} shots"))
        for i, ln in enumerate(lens):
            p = clips.get(i)
            if p is None:
                out.append(("ERROR", "S9_CLIP_MISSING", f"shot_{i:02d}.mp4 missing"))
                continue
            info = M.probe(p)
            vs = M.video_stream(info) if info else None
            if not vs:
                out.append(("ERROR", "S9_CLIP_UNREADABLE", f"{p.name} not readable by ffprobe"))
                continue
            if int(vs.get("height", 0)) != config.S9_HEIGHT:
                out.append(("ERROR", "S9_CLIP_SIZE", f"{p.name} is {vs.get('width')}x{vs.get('height')}, want height {config.S9_HEIGHT}"))
            fps = M.fps_of(vs)
            if fps is None or abs(fps - config.FPS) > FPS_TOL:
                out.append(("ERROR", "S9_CLIP_FPS", f"{p.name} is {fps} fps, want {config.FPS}"))
            d = M.duration(info)
            if d is None or d < ln - LEN_TOL:
                out.append(("ERROR", "S9_CLIP_SHORT", f"{p.name} {d}s < shot length {ln:.2f}s"))
        extra = sorted(set(clips) - set(range(len(lens))))
        if extra:
            out.append(("WARN", "S9_EXTRA_CLIPS", f"clips beyond shot count: {extra}"))
        rep = M.load_json(ddir / "report.json")
        if rep is None:
            out.append(("WARN", "S9_NO_REPORT", f"{ddir.name}/report.json missing or unreadable"))
        elif rep.get("errors"):
            out.append(("ERROR", "S9_REPORT_ERRORS", f"{ddir.name}/report.json lists {len(rep['errors'])} error(s)"))
        else:
            out.append(("INFO", "S9_REPORT_OK", f"report.json: {len(rep.get('shots', []))} shots, depth model "
                        f"{rep.get('depth_model')}, {rep.get('fps')} fps, ssaa {rep.get('ssaa')}, no errors"))

    # --- composed MV ---
    if not mv.exists():
        out.append(("ERROR", "S9_MV_MISSING", f"{mv} missing (tools/render_mv.py <book>/timeline_hires.json --height 1080 --depth-dir ...)"))
        return out
    info = M.probe(mv)
    vs = M.video_stream(info) if info else None
    if not vs:
        return out + [("ERROR", "S9_MV_UNREADABLE", f"ffprobe cannot read {mv.name}")]
    if int(vs.get("height", 0)) != config.S9_HEIGHT:
        out.append(("ERROR", "S9_MV_SIZE", f"{mv.name} is {vs.get('width')}x{vs.get('height')}, want height {config.S9_HEIGHT}"))
    fps = M.fps_of(vs)
    if fps is None or abs(fps - config.FPS) > FPS_TOL:
        out.append(("ERROR", "S9_MV_FPS", f"{mv.name} is {fps} fps, want {config.FPS}"))
    if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
        out.append(("ERROR", "S9_MV_NO_AUDIO", f"{mv.name} has no audio stream"))
    d = M.duration(info)
    want = float(tl.get("end", 0)) + (config.COVER_EXTRA_S if tl.get("book_cover") else 0)
    if d is None or abs(d - want) > config.DURATION_TOL_S:
        out.append(("ERROR", "S9_MV_DURATION", f"{mv.name} is {d}s, expected {want:.2f}s (+-{config.DURATION_TOL_S}s)"))
    else:
        out.append(("INFO", "S9_MV_DURATION_OK", f"{mv.name} {d:.2f}s matches expected {want:.2f}s"))
    mt = M.mtime(mv)
    if mt < M.mtime(tlp):
        out.append(("ERROR", "STALE", f"{mv.name} older than {tlp.name}; re-compose"))
    if clips and mt < max(M.mtime(p) for p in clips.values()):
        out.append(("ERROR", "STALE_DEPTH", f"{mv.name} older than the newest clip in {ddir.name}; re-compose"))
    out += M.loudness_rows("S9_LOUDNESS", mv, book_dir.name)
    return out
