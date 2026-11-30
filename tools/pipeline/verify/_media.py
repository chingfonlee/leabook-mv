"""Read-only media helpers shared by g1/s5/g2/s7 (ffprobe/ffmpeg-to-pipe, Pillow, hashlib).

Nothing here writes a file. ffmpeg is only used to decode frames to stdout (G2).
"""
import hashlib
import json
import re
import subprocess
from pathlib import Path
import config


def load_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return None


def probe(path):
    """ffprobe -show_format -show_streams as dict, or None if unreadable."""
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                        str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def duration(info):
    try:
        return float(info["format"]["duration"])
    except Exception:
        return None


def video_stream(info):
    """First real (non attached_pic) video stream."""
    for s in info.get("streams", []):
        if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic"):
            return s
    return None


def fps_of(stream):
    for k in ("r_frame_rate", "avg_frame_rate"):
        m = re.match(r"^(\d+)/(\d+)$", stream.get(k, "") or "")
        if m and int(m.group(2)):
            return int(m.group(1)) / int(m.group(2))
    return None


def shot_lengths(tl):
    """Shot length = next shot start - start; last = timeline end - start. shots = [[start, key], ...]."""
    sh = tl.get("shots", [])
    end = float(tl.get("end", 0))
    return [float((sh[i + 1][0] if i + 1 < len(sh) else end)) - float(sh[i][0]) for i in range(len(sh))]


def mtime(p):
    return Path(p).stat().st_mtime


def timeline_path(book_dir):
    """Real timeline for the book (config.BOOK_EXCEPTIONS may name e.g. timeline_clean.json)."""
    book_dir = Path(book_dir)
    return book_dir / config.timeline_name(book_dir.name)


def downgrade(book_dir, results, rules):
    """ERROR rows whose code is in rules{code: rule_name} and whose rule is skipped for this book
    become INFO LEGACY_EXCEPTION rows (so the report shows why)."""
    ex = config.exc(Path(book_dir).name)
    out = []
    for lv, code, msg in results:
        if lv == "ERROR" and code in rules and rules[code] in ex.get("skip", ()):
            out.append(("INFO", "LEGACY_EXCEPTION", f"{code} skipped ({ex.get('note', 'per-book exception')}): {msg}"))
        else:
            out.append((lv, code, msg))
    return out


def status_json(book_dir):
    return load_json(Path(book_dir) / "status.json") or {}


def expected_durations(book_dir, tl):
    """(candidates, extra, notes): acceptable final-video lengths.

    Base is the timeline 'end' (what the renderer uses) or the song file length (either may match;
    e.g. bouncing-jumping-me renders to end=160.4 while the song is 162.96). extra = COVER_EXTRA_S when
    book_cover is set; status.json 'expected_extra_s' overrides.
    """
    st = status_json(book_dir)
    extra = st.get("expected_extra_s")
    if extra is None:
        extra = config.COVER_EXTRA_S if tl.get("book_cover") else 0
    bases = {"timeline end": float(tl.get("end", 0))}
    song = tl.get("song")
    if song and (config.ROOT / song).exists():
        d = duration(probe(config.ROOT / song) or {})
        if d:
            bases["song"] = d
    return [(n, b + extra) for n, b in bases.items()], extra


def check_duration(code, label, actual, book_dir, tl):
    ex = config.exc(Path(book_dir).name)
    if code.startswith("G2") and ex.get("final_duration"):
        v, tol = ex["final_duration"], ex.get("final_duration_tol", config.DURATION_TOL_S)
        if abs(actual - v) <= tol:
            return [("INFO", "LEGACY_EXCEPTION", f"{label} {actual:.2f}s matches legacy expected {v}s (+-{tol}s); "
                     f"{ex.get('note', '')}")]
        return [("ERROR", code, f"{label} is {actual:.2f}s, expected legacy {v}s (+-{tol}s)")]
    cands, extra = expected_durations(book_dir, tl)
    if any(abs(actual - v) <= config.DURATION_TOL_S for _, v in cands):
        return [("INFO", code + "_OK", f"{label} {actual:.2f}s matches expected (+{extra}s cover)")]
    exp = ", ".join(f"{n}+{extra}={v:.2f}" for n, v in cands)
    return [("ERROR", code, f"{label} is {actual:.2f}s, expected {exp} (+-{config.DURATION_TOL_S}s)")]


def final_mv_path(book_dir):
    """G2 source: status.json 'final_mv' > config.FINAL_MV_OVERRIDES > default. Relative to preview/ (or book dir)."""
    book_dir = Path(book_dir)
    name = status_json(book_dir).get("final_mv") or config.exc(book_dir.name).get("final_mv") \
        or config.FINAL_MV_OVERRIDES.get(book_dir.name) or config.FINAL_MV_DEFAULT
    p = Path(name)
    if p.is_absolute():
        return p
    pv = book_dir / "preview" / name
    return pv if pv.exists() or not (book_dir / name).exists() else book_dir / name


def depth_input_hash(tl):
    """sha256 of the depth-relevant timeline parts: crops, shots (so shot count/length), end.

    Lyrics, focus and layouts are NOT included (they only affect re-rendering, not depth clips).
    If pipeline/status code records this under status.json stages.S5.depth_input_hash after a
    successful depth run, s5_depth uses it to tell real STALE from lyrics-only mtime bumps.
    """
    payload = json.dumps({"crops": tl.get("crops"), "shots": tl.get("shots"), "end": tl.get("end")},
                         sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def sha256_file(p, chunk=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def loudness(path):
    """(integrated LUFS, true peak dBTP) of the file's audio via ffmpeg ebur128, or None"""
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-map", "0:a", "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    i = [float(l.split()[1]) for l in tail.splitlines() if l.strip().startswith("I:")]
    pk = [float(l.split()[1]) for l in tail.splitlines() if l.strip().startswith("Peak:")]
    return (i[0], pk[0]) if i and pk else None


def loudness_rows(code, path, book):
    """WARN <code> when a new book's MV is off the loudness target; legacy books are skipped (INFO)."""
    if book in config.LEGACY_S5_BOOKS:
        return []
    m = loudness(path)
    if m is None:
        return [("WARN", code, f"could not measure loudness of {Path(path).name}")]
    i, tp = m
    msg = f"{Path(path).name} {i:.1f} LUFS, true peak {tp:.1f} dBTP (target {config.LOUDNESS_TARGET})"
    if abs(i - config.LOUDNESS_TARGET) > config.LOUDNESS_TOL:
        return [("WARN", code, msg + "; compose with render_mv.py --loudness -16")]
    return [("INFO", code + "_OK", msg)]
