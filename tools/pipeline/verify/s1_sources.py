"""S1 sources: 18 page images 1600x777, song readable by ffprobe, lyrics source exists.

Layout found: pages 01-src/books/<book>/page-NN.webp; song = timeline.json 'song'
(fallback 01-src/books/_songs/<book>.mp3); lyrics source 01-src/books/_songs/<book>.pdf|.txt.
"""
import json
import shutil
import subprocess
from pathlib import Path
import config


def _song_path(book_dir, book):
    tl = book_dir / config.timeline_name(book)
    if tl.exists():
        try:
            s = json.loads(tl.read_text(encoding="utf-8")).get("song")
            if s:
                return config.ROOT / s, tl.name
        except Exception:
            pass
    return config.SONGS_DIR / f"{book}.mp3", "default _songs/"


def check(book_dir):
    from PIL import Image
    book_dir = Path(book_dir)
    book = book_dir.name
    out = []
    pages = config.SRC_BOOKS / book
    if not pages.is_dir():
        return [("ERROR", "S1_NO_PAGES_DIR", f"missing {pages}")]
    for i in range(1, config.PAGE_COUNT + 1):
        f = pages / config.PAGE_PATTERN.format(i)
        if not f.exists():
            out.append(("ERROR", "S1_PAGE_MISSING", f"{f.name} missing"))
            continue
        try:
            with Image.open(f) as im:
                if im.size != (config.PAGE_W, config.PAGE_H):
                    out.append(("ERROR", "S1_PAGE_SIZE",
                                f"{f.name} is {im.size[0]}x{im.size[1]}, want {config.PAGE_W}x{config.PAGE_H}"))
        except Exception as e:
            out.append(("ERROR", "S1_PAGE_UNREADABLE", f"{f.name}: {e}"))
    song, how = _song_path(book_dir, book)
    if not song.exists():
        out.append(("ERROR", "S1_SONG_MISSING", f"song not found: {song} (from {how})"))
    elif not shutil.which("ffprobe"):
        out.append(("WARN", "S1_NO_FFPROBE", "ffprobe not on PATH; song not probed"))
    else:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", str(song)],
                           capture_output=True, text=True)
        try:
            out.append(("INFO", "S1_SONG_OK", f"{song.name} {float(r.stdout.strip()):.2f}s"))
        except ValueError:
            out.append(("ERROR", "S1_SONG_UNREADABLE",
                        f"ffprobe failed on {song.name}: {r.stderr.strip()[:120]}"))
    lyr = [p for p in (config.SONGS_DIR / f"{book}.pdf", config.SONGS_DIR / f"{book}.txt") if p.exists()]
    if not lyr:
        out.append(("ERROR", "S1_LYRICS_SRC_MISSING", f"no {book}.pdf/.txt in {config.SONGS_DIR}"))
    else:
        out.append(("INFO", "S1_LYRICS_SRC_OK", lyr[0].name))
    return out
