"""S2 lyrics + timing (read-only).

lyrics.txt content lines (blank lines and [Section] markers skipped) and timeline.json 'lyrics'
([start, end, text]) must both be <= MAX_LYRIC_CHARS (ERROR; spaces count), same line count,
times strictly ascending and non-overlapping, last line inside 'end'.
WARN only: line start far (> LYRIC_DRIFT_WARN_S) from any transcript2.json word/segment start,
or same-count lines whose text differs from lyrics.txt.
"""
import json
import re
import unicodedata
from pathlib import Path
import config
from . import _media as M

_SECTION = re.compile(r"^\s*[\[\(（【].*[\]\)）】]\s*$")


def _norm(s):
    s = unicodedata.normalize("NFKC", s)
    return re.sub(r"[\s\W_]+", "", s)


def _txt_lines(p):
    out = []
    for raw in p.read_text(encoding="utf-8-sig").splitlines():
        s = raw.strip()
        if s and not _SECTION.match(s):
            out.append(s)
    return out


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def check(book_dir):
    book_dir = Path(book_dir)
    out = []
    tl_p, txt_p, tr_p = (book_dir / n for n in (config.timeline_name(book_dir.name), "lyrics.txt", "transcript2.json"))
    from_tl = bool(config.exc(book_dir.name).get("lyrics_from_timeline"))
    if not tl_p.exists():
        return [("ERROR", "S2_NO_TIMELINE", f"missing {tl_p.name}")]
    try:
        tl = json.loads(tl_p.read_text(encoding="utf-8"))
    except Exception as e:
        return [("ERROR", "S2_TIMELINE_UNREADABLE", f"{tl_p.name}: {e}")]
    lyr = tl.get("lyrics")
    if not isinstance(lyr, list) or not lyr:
        return [("ERROR", "S2_NO_LYRICS_IN_TIMELINE", "timeline 'lyrics' missing or empty")]

    # --- timeline lines: shape, length, ordering
    rows = []
    for i, x in enumerate(lyr, 1):
        if not (isinstance(x, (list, tuple)) and len(x) == 3 and _num(x[0]) and _num(x[1]) and isinstance(x[2], str)):
            out.append(("ERROR", "S2_BAD_LINE_SHAPE", f"timeline lyric #{i} is not [start, end, text]: {x!r:.60}"))
            continue
        rows.append((i, float(x[0]), float(x[1]), x[2]))
    for i, s, e, t in rows:
        n = len(t)
        if n == 0 or not t.strip():
            out.append(("ERROR", "S2_EMPTY_LINE", f"timeline lyric #{i} is empty"))
        if n > config.MAX_LYRIC_CHARS:
            out.append(("ERROR", "S2_LINE_TOO_LONG",
                        f"timeline lyric #{i} has {n} chars (max {config.MAX_LYRIC_CHARS}): {t}"))
        if s < -config.TIME_EPS:
            out.append(("ERROR", "S2_NEGATIVE_TIME", f"timeline lyric #{i} starts at {s}"))
        if e <= s + config.TIME_EPS:
            out.append(("ERROR", "S2_BAD_SPAN", f"timeline lyric #{i} end {e} <= start {s}"))
    for (i, s, e, t), (j, s2, e2, t2) in zip(rows, rows[1:]):
        if s2 <= s + config.TIME_EPS:
            out.append(("ERROR", "S2_NOT_ASCENDING", f"lyric #{j} start {s2} not after #{i} start {s}"))
        elif s2 < e - config.TIME_EPS:
            out.append(("ERROR", "S2_OVERLAP", f"lyric #{i} ends {e} but #{j} starts {s2}"))
    end = tl.get("end")
    if rows and _num(end):
        last = rows[-1]
        if last[2] > float(end) + config.TIME_EPS:
            out.append(("ERROR", "S2_PAST_END", f"last lyric #{last[0]} ends {last[2]} after timeline end {end}"))
    elif rows:
        out.append(("ERROR", "S2_NO_END", "timeline 'end' missing or not a number"))

    # --- lyrics.txt
    txt = None
    if from_tl:
        out.append(("INFO", "LEGACY_EXCEPTION", "lyrics taken from timeline 'lyrics' only; lyrics.txt layout and "
                    f"line count not checked ({config.exc(book_dir.name).get('note', '')})"))
    elif not txt_p.exists():
        out.append(("ERROR", "S2_NO_LYRICS_TXT", "lyrics.txt missing"))
    else:
        try:
            txt = _txt_lines(txt_p)
        except Exception as e:
            out.append(("ERROR", "S2_LYRICS_TXT_UNREADABLE", f"lyrics.txt: {e}"))
    if txt is not None:
        for k, line in enumerate(txt, 1):
            if len(line) > config.MAX_LYRIC_CHARS:
                out.append(("ERROR", "S2_TXT_LINE_TOO_LONG",
                            f"lyrics.txt content line #{k} has {len(line)} chars (max {config.MAX_LYRIC_CHARS}): {line}"))
        if len(txt) != len(lyr):
            out.append(("ERROR", "S2_LINE_COUNT",
                        f"lyrics.txt has {len(txt)} content lines, timeline has {len(lyr)}"))
        else:
            for k, (line, r) in enumerate(zip(txt, rows), 1):
                if _norm(line) != _norm(r[3]):
                    out.append(("WARN", "S2_TEXT_DIFF", f"line #{k}: lyrics.txt '{line}' vs timeline '{r[3]}'"))

    # --- transcript drift (WARN only)
    if not tr_p.exists():
        out.append(("ERROR", "S2_NO_TRANSCRIPT", "transcript2.json missing"))
    else:
        try:
            tr = json.loads(tr_p.read_text(encoding="utf-8"))
            segs = tr["segments"] if isinstance(tr, dict) else tr
            starts = [w[0] for g in segs for w in (g.get("words") or []) if _num(w[0])]
            if not starts:
                starts = [g["start"] for g in segs if _num(g.get("start"))]
        except Exception as e:
            starts = []
            out.append(("ERROR", "S2_TRANSCRIPT_UNREADABLE", f"transcript2.json: {e}"))
        if starts:
            for i, s, e, t in rows:
                d = min(abs(s - w) for w in starts)
                if d > config.LYRIC_DRIFT_WARN_S:
                    out.append(("WARN", "S2_DRIFT",
                                f"lyric #{i} '{t}' starts {s}s, nearest transcript start is {d:.1f}s away"))
        elif tr_p.exists() and not any(c == "S2_TRANSCRIPT_UNREADABLE" for _, c, _ in out):
            out.append(("WARN", "S2_TRANSCRIPT_EMPTY", "transcript2.json has no word or segment times"))
    out = M.downgrade(book_dir, out, {"S2_LINE_TOO_LONG": "long_lines", "S2_TXT_LINE_TOO_LONG": "long_lines",
                                      "S2_LINE_COUNT": "lyrics_count"})
    if not any(l == "ERROR" for l, _, _ in out):
        out.append(("INFO", "S2_OK", f"{len(rows)} lyric lines checked"))
    return out
