"""S3 timeline.json (read-only).

Required fields, crop boxes inside the real page image, shot times ascending, every shot key in 'crops'
(and its page file present), cover-layout shots with crop aspect < FOCUS_ASPECT_MAX need a 'focus'
entry (layouts[key]=='fit' is the exception, as in render_mv.py), book_cover set with page present,
end/fade_out consistent with song duration (ffprobe).
Page of a key = page-NN.webp with NN = key[1:3] (same as render_mv.page()).
"""
import json
import re
import shutil
import subprocess
from pathlib import Path
import config
from . import _media as M

_KEY = re.compile(r"^[pc](\d\d)[a-z]?$")   # cNN = clean-art pages (bouncing-jumping-me)


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _song_duration(path):
    if not shutil.which("ffprobe"):
        return None, "ffprobe not on PATH"
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip()), None
    except ValueError:
        return None, r.stderr.strip()[:100] or "no duration"


def check(book_dir):
    from PIL import Image
    book_dir = Path(book_dir)
    book = book_dir.name
    tl_p = book_dir / config.timeline_name(book)
    if not tl_p.exists():
        return [("ERROR", "S3_NO_TIMELINE", "timeline.json missing")]
    try:
        tl = json.loads(tl_p.read_text(encoding="utf-8"))
    except Exception as e:
        return [("ERROR", "S3_TIMELINE_UNREADABLE", f"timeline.json: {e}")]
    out = []
    for k in config.TIMELINE_REQUIRED:
        if k not in tl or tl[k] in (None, "", [], {}):
            out.append(("ERROR", "S3_FIELD_MISSING", f"required field '{k}' missing or empty"))
    crops = tl.get("crops") if isinstance(tl.get("crops"), dict) else {}
    shots = tl.get("shots") if isinstance(tl.get("shots"), list) else []
    layouts = tl.get("layouts") if isinstance(tl.get("layouts"), dict) else {}
    focus = tl.get("focus") if isinstance(tl.get("focus"), dict) else {}

    pd = tl.get("pages_dir")
    pages = config.ROOT / pd if isinstance(pd, str) and pd else config.SRC_BOOKS / book
    if not pages.is_dir():
        out.append(("ERROR", "S3_PAGES_DIR", "pages_dir not found: " + str(pages)))
    sizes = {}

    def page_size(n):
        if n not in sizes:
            try:
                with Image.open(pages / ("page-" + n + ".webp")) as im:
                    sizes[n] = im.size
            except Exception:
                sizes[n] = None
        return sizes[n]

    for key, box in crops.items():
        m = _KEY.match(key)
        if not m:
            out.append(("ERROR", "S3_BAD_KEY", "crop key '%s' is not pNN[letter]" % key))
            continue
        if not (isinstance(box, list) and len(box) == 4 and all(_num(v) for v in box)):
            out.append(("ERROR", "S3_BAD_CROP", "crop '%s' is not [x0,y0,x1,y1]: %.40r" % (key, box)))
            continue
        sz = page_size(m.group(1))
        if sz is None:
            out.append(("ERROR", "S3_PAGE_MISSING",
                        "crop '%s': page-%s.webp missing/unreadable" % (key, m.group(1))))
            continue
        x0, y0, x1, y1 = box
        if x0 < 0 or y0 < 0 or x1 > sz[0] or y1 > sz[1] or x1 <= x0 or y1 <= y0:
            out.append(("ERROR", "S3_CROP_OUT_OF_BOUNDS",
                        "crop '%s' %s not inside page %s (%dx%d)" % (key, box, m.group(1), sz[0], sz[1])))
    for key, v in layouts.items():
        if v not in config.LAYOUT_VALUES:
            out.append(("ERROR", "S3_BAD_LAYOUT",
                        "layouts['%s']=%r, want one of %s" % (key, v, config.LAYOUT_VALUES)))
    for key, v in focus.items():
        if not _num(v) or not 0 <= v <= 1:
            out.append(("ERROR", "S3_BAD_FOCUS", "focus['%s']=%r, want number in 0..1" % (key, v)))
        if key not in crops:
            out.append(("WARN", "S3_FOCUS_UNUSED", "focus key '%s' has no crop" % key))

    prev = None
    flagged = set()
    for i, sh in enumerate(shots):
        if not (isinstance(sh, list) and len(sh) == 2 and _num(sh[0]) and isinstance(sh[1], str)):
            out.append(("ERROR", "S3_BAD_SHOT", "shot #%d is not [start, key]: %.50r" % (i, sh)))
            continue
        t, key = sh
        if prev is not None and t <= prev + config.TIME_EPS:
            out.append(("ERROR", "S3_SHOTS_NOT_ASCENDING",
                        "shot #%d at %ss not after previous %ss" % (i, t, prev)))
        prev = t
        if i == 0 and t > config.TIME_EPS:
            out.append(("WARN", "S3_FIRST_SHOT_LATE", "first shot starts at %ss, not 0" % t))
        if _num(tl.get("end")) and t >= tl["end"]:
            out.append(("ERROR", "S3_SHOT_AFTER_END", "shot #%d '%s' starts %ss >= end %s" % (i, key, t, tl["end"])))
        if key not in crops:
            out.append(("ERROR", "S3_KEY_UNRESOLVED", "shot #%d key '%s' has no entry in crops" % (i, key)))
            continue
        box = crops[key]
        if not (isinstance(box, list) and len(box) == 4 and all(_num(v) for v in box)):
            continue
        w, h = box[2] - box[0], box[3] - box[1]
        if h > 0 and layouts.get(key) != "fit" and w / h < config.FOCUS_ASPECT_MAX \
                and key not in focus and key not in flagged:
            flagged.add(key)
            out.append(("ERROR", "S3_FOCUS_MISSING",
                        "cover-layout shot '%s' crop is %sx%s (w/h %.2f < %s) but has no focus entry "
                        "(add focus, or layouts '%s': 'fit')" % (key, w, h, w / h, config.FOCUS_ASPECT_MAX, key)))

    bc = tl.get("book_cover")
    if isinstance(bc, dict):
        for k in config.BOOK_COVER_REQUIRED:
            if k not in bc:
                out.append(("ERROR", "S3_BOOK_COVER_FIELD", "book_cover.%s missing" % k))
        for k in ("intro", "outro", "xfade"):
            if k in bc and not (_num(bc[k]) and bc[k] >= 0):
                out.append(("ERROR", "S3_BOOK_COVER_FIELD", "book_cover.%s=%r not a number >= 0" % (k, bc[k])))
        pg = bc.get("page")
        if isinstance(pg, str) and not (pages / pg).is_file():
            out.append(("ERROR", "S3_BOOK_COVER_PAGE", "book_cover page file missing: " + str(pages / pg)))
    elif "book_cover" in tl:
        out.append(("ERROR", "S3_BOOK_COVER_FIELD", "book_cover is not an object"))

    end, fo = tl.get("end"), tl.get("fade_out")
    if _num(end) and _num(fo):
        if end <= 0 or fo < 0 or fo > end:
            out.append(("ERROR", "S3_END_FADE", "end=%s, fade_out=%s inconsistent" % (end, fo)))
        song = tl.get("song")
        sp = config.ROOT / song if isinstance(song, str) and song else None
        if sp is None or not sp.exists():
            out.append(("WARN", "S3_SONG_UNCHECKED", "song file not found, end not compared (%s)" % sp))
        else:
            D, err = _song_duration(sp)
            if D is None:
                out.append(("WARN", "S3_SONG_UNCHECKED", "cannot read song duration: %s" % err))
            else:
                tol = config.SONG_END_TOL_S
                # render fades audio over [end-fade_out, end]; accept end ~ song, or end+fade_out ~ song
                if end > D + tol:
                    out.append(("ERROR", "S3_END_PAST_SONG",
                                "end %ss is %.1fs beyond song length %.2fs" % (end, end - D, D)))
                elif abs(end - D) <= tol or abs(end + fo - D) <= tol:
                    out.append(("INFO", "S3_END_OK", "end %s / fade_out %s vs song %.2fs" % (end, fo, D)))
                else:
                    out.append(("WARN", "S3_END_SHORT",
                                "end %ss (+fade %s) vs song %.2fs: song cut %.1fs early; intended?"
                                % (end, fo, D, D - end)))
    # beat + transition (2026-11-30, user approved): tools/beat_grid.py -> beats.json, tools/beat_snap.py --in-place
    xf = tl.get("shot_xfade")
    if xf is not None:
        if not isinstance(xf, list) or len(xf) != max(0, len(shots) - 1):
            out.append(("ERROR", "S3_XFADE_COUNT", "shot_xfade needs one value per shot change (%d), has %s"
                        % (max(0, len(shots) - 1), len(xf) if isinstance(xf, list) else type(xf).__name__)))
        else:
            bad = [i + 1 for i, v in enumerate(xf) if not isinstance(v, (int, float)) or not 0.3 <= v <= 1.6]
            if bad:
                out.append(("ERROR", "S3_XFADE_RANGE", "shot_xfade outside 0.3-1.6 s for changes into shots %s" % bad[:10]))
    if book not in config.LEGACY_S5_BOOKS:
        if not (book_dir / "beats.json").exists():
            out.append(("WARN", "S3_NO_BEATS", "no beats.json: run tools/beat_grid.py <song> --json 02-mv/<book>/beats.json, "
                        "then tools/beat_snap.py <timeline> <beats> --in-place"))
        elif xf is None:
            out.append(("WARN", "S3_NOT_BEAT_SNAPPED", "beats.json exists but timeline has no shot_xfade: "
                        "run tools/beat_snap.py ... --in-place"))
    ex = config.exc(book)
    if "book_cover" in ex.get("skip", ()):
        out = [(("INFO", "LEGACY_EXCEPTION", f"{c} skipped ({ex.get('note', '')}): {m}")
                if lv == "ERROR" and ((c == "S3_FIELD_MISSING" and "'book_cover'" in m) or c.startswith("S3_BOOK_COVER"))
                else (lv, c, m)) for lv, c, m in out]
    out = M.downgrade(book_dir, out, {"S3_FOCUS_MISSING": "focus"})
    if not any(lv == "ERROR" for lv, _, _ in out):
        out.append(("INFO", "S3_OK", "%d shots, %d crops checked" % (len(shots), len(crops))))
    return out
