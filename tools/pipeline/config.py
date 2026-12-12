"""Pipeline constants. Change thresholds here only."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]      # leabook-MV/
MV_DIR = ROOT / "02-mv"
SRC_BOOKS = ROOT / "01-src" / "books"
SONGS_DIR = SRC_BOOKS / "_songs"
OUT_DIR = ROOT / "03-mv-out"

MAX_LYRIC_CHARS = 14        # strict; over = ERROR
COVER_EXTRA_S = 8           # 3s intro + 5s outro when book_cover is set
FPS = 60
PAGE_W, PAGE_H = 1600, 777
PAGE_COUNT = 18
PAGE_PATTERN = "page-{:02d}.webp"

# thresholds (used by later stage modules)
DURATION_TOL_S = 0.5            # video length vs expected
SONG_END_TOL_S = 1.5            # timeline end+fade_out vs song length
LYRIC_DRIFT_WARN_S = 1.0        # lyric time vs transcript
COVER_SIM_MIN = 0.80            # first/last frame vs page-01 similarity
BLACK_FRAME_MAX_S = 1.0         # longest allowed all-black run
SHARPNESS_MIN = 1.5             # sharp.py mean|laplacian| (WARN); six real books measure 2.2-7.3

STAGES = ["S1", "S2", "S3", "G1", "S5", "G2", "S7", "S9", "G3"]
CORE_STAGES = ["S1", "S2", "S3", "G1", "S5", "G2", "S7"]    # plain `verify <book>` (no --stage) runs only these (480p flow)
UNIMPLEMENTED_STAGES = ["S8"]
GATES = ["G1", "G2", "G3"]
STAGE_MODULES = {
    "S1": "s1_sources", "S2": "s2_lyrics", "S3": "s3_timeline",
    "G1": "g1_draft", "S5": "s5_depth", "G2": "g2_mv", "S7": "s7_out",
    "S9": "s9_1080p", "G3": "g3_1080p",
}
# S8 (image upscale) is NOT in STAGES: optional, ungated, never recorded in status.json (finished books keep S8
# 'unimplemented' there). Run tools/pipeline/upscale_book.py; check with `pipeline.py verify <book> --stage S8` (read-only).
SIDE_STAGE_MODULES = {"S8": "s8_upscale"}
STAGE_TITLES = {
    "S1": "sources", "S2": "lyrics+timing", "S3": "timeline", "G1": "flat draft (USER gate)",
    "S5": "Colab depth", "G2": "480p composite (USER gate)", "S7": "final out",
    "S8": "upscale", "S9": "1080p local depth + composite", "G3": "1080p final (USER gate)",
}

# --- S9 1080p (tools/local_depth_hires.py + tools/render_mv.py on timeline_hires.json; verify/s9_1080p.py, g3_1080p.py) ---
S9_HEIGHT = 1080
S9_DEPTH_DIR_NAME = "depth_local1080"           # inside 02-mv/<book>/ : shot_XX.mp4 (1080 high, 60 fps) + report.json
S9_MV_NAME = "mv_local_depth_1080p.mp4"         # inside 02-mv/<book>/preview/ : the composed 1080p MV (video+audio)
S9_FINAL_SUFFIX = "_1080p.mp4"                  # 03-mv-out/<book>_1080p.mp4 (make_final.py --p1080)
# per-book S9 overrides: depth_dir / mv (file names inside 02-mv/<book>/ and .../preview/)
BOOK_S9 = {
    # the first full-book test left two identical runs; full42b (with progress lines) is the one that was composed
    "the-place-i-want-to-go-back-to-isnt-called-home": {"depth_dir": "depth_local1080_full42b"},
}
LEVELS = ("ERROR", "WARN", "INFO")
# loudness (2026-11-30, user approved -16): new books compose with render_mv.py --loudness -16; G2/S9 WARN when the MV's
# integrated loudness is more than LOUDNESS_TOL LU off (books in LEGACY_S5_BOOKS are not checked: finished before this)
LOUDNESS_TARGET = -16.0
LOUDNESS_TOL = 1.0

# --- S2/S3 (text stages) ---
TIME_EPS = 1e-6                 # float slack when comparing timeline times
FOCUS_ASPECT_MAX = 1.5          # cover-layout crop with w/h below this needs a 'focus' entry
                                # (real books: all cover crops < 1.5 have focus; landscape ones >= 1.59 may too)
LAYOUT_VALUES = ("card", "fit", "cover")
TIMELINE_REQUIRED = ("title", "pages_dir", "song", "end", "fade_out", "crops", "shots", "lyrics", "book_cover")
BOOK_COVER_REQUIRED = ("page", "intro", "outro", "xfade")

# --- video stages (g1/s5/g2/s7) ---
DRAFT_NAME = "draft_flat_480p.mp4"
FINAL_MV_DEFAULT = "mv_cover_depth_gpu_480p_cover.mp4"
# per-book G2 source file (inside 02-mv/<book>/preview/) when it differs from the default.
# status.json top-level "final_mv" wins over this map.
FINAL_MV_OVERRIDES = {
    "dear-xiao-yangtao": "mv_cover_depth_gpu_480p_face_cover.mp4",
    "bouncing-jumping-me": "mv_clean_depth_gpu_480p_cover.mp4",
    "if-normals-story": "mv_cover_depth_gpu_480p_fade.mp4",
}
DEPTH_DIR_NAME = "depth_gpu480"
DEPTH_LOG_OK = "BOOK_DEPTH_OK"
# S5 has two modes (2026-11-30, user approved):
#   legacy = the six books finished before the narrative-camera flow: Colab Drift clips in DEPTH_DIR_NAME (or the
#            per-book depth_dir exception) + depth_run.log with BOOK_DEPTH_OK. Unchanged.
#   camera = every other (new) book: local narrative-camera clips from
#            tools/camera_render_local.py 02-mv/<book>/camera_script.json --height 480 --fps 60  ->  S5_CAMERA_DIR_NAME/
#            (the command the six books' depth_choreo480 batch used, CHOREO480-20261128.md; ssaa default 1.5)
#            needs timeline camera_profile + camera_script.json (skill leabook-camera-style); no log marker required.
S5_CAMERA_DIR_NAME = "depth_choreo480"
S5_CAMERA_HEIGHT = 480
LEGACY_S5_BOOKS = {
    "if-normals-story", "dear-xiao-yangtao", "leap-like-a-fish", "bouncing-jumping-me",
    "the-people-i-love-the-songs-i-love", "the-place-i-want-to-go-back-to-isnt-called-home",
}
BLACK_MEAN_MAX = 12             # gray mean (0-255) at or below = black frame
BLACK_SAMPLE_FPS = 2            # G2 black scan sampling rate
SHARP_WINDOWS = 6               # G2 sharpness: number of 0.5 s windows sampled
SHARP_SWING_MAX_PCT = 25.0      # WARN if mean frame-to-frame swing exceeds this % of mean laplacian

# --- per-book exceptions (PIPELINE-PLAN.md section "已決定的例外") ---
# Keys inside an entry (all optional):
#   timeline        real timeline file name inside 02-mv/<book>/ (default timeline.json)
#   depth_dir       depth clip dir (default DEPTH_DIR_NAME); depth_log: log file name in book dir or preview/
#   depth_log_optional  True = missing depth log is INFO (S5_LOG_MISSING), not WARN
#   draft           G1 draft file name (default DRAFT_NAME)
#   g1_required     False = no G1 draft needed (legacy book)
#   lyrics_from_timeline  S2 uses timeline 'lyrics' only; lyrics.txt layout/line count not checked
#   skip            set of rule names whose ERRORs are downgraded to INFO LEGACY_EXCEPTION:
#                   book_cover (S3 field/book_cover), focus (S3_FOCUS_MISSING),
#                   lyrics_count (S2_LINE_COUNT), long_lines (S2 14-char errors)
#   final_mv / final_duration / final_duration_tol   G2 source file and exact expected length
#   note            reason shown in the report
BOOK_EXCEPTIONS = {
    "if-normals-story": {
        "skip": {"book_cover", "focus", "lyrics_count", "long_lines"},
        "g1_required": False,
        "final_mv": "mv_cover_depth_gpu_480p_fade.mp4",
        "final_duration": 185.08,
        "final_duration_tol": 1.0,
        # PROGRESS.md: selected MV was composed from depth_gpu480_full (26 clips = 26 shots, 480p/60fps;
        # depth_gpu480 is an older 26-clip run). That Colab run left no BOOK_DEPTH_OK log.
        "depth_dir": "depth_gpu480_full",
        "depth_log_optional": True,
        "note": "legacy book finished before the book_cover/focus/14-char conventions; user accepted the _fade MV",
    },
    "bouncing-jumping-me": {
        # 2026-11-29 user: add c18 (no focus, marked provisional) to the exception table; only c18 triggers this rule
        "skip": {"focus"},
        "timeline": "timeline_clean.json",
        "depth_dir": "depth_clean480",
        "depth_log": "depth_clean_run.log",
        "draft": "draft_clean_flat_480p.mp4",
        "lyrics_from_timeline": True,
        "final_mv": "mv_clean_depth_gpu_480p_cover.mp4",
        "note": "final MV is the clean-art version (timeline_clean.json); lyrics.txt is the original layout",
    },
}
# Books whose G1 was already approved before the +8 s cover convention / stale-draft rule.
# status.json stages.G1.approved == True also counts. Draft length/STALE errors become INFO for these.
G1_APPROVED_BOOKS = {
    "if-normals-story", "dear-xiao-yangtao", "leap-like-a-fish", "bouncing-jumping-me",
    "the-people-i-love-the-songs-i-love", "the-place-i-want-to-go-back-to-isnt-called-home",
}


def exc(book):
    return BOOK_EXCEPTIONS.get(book, {})


def timeline_name(book):
    return exc(book).get("timeline", "timeline.json")


def s5_mode(book):
    return "legacy" if book in LEGACY_S5_BOOKS else "camera"


def s5_depth_dir_name(book):
    """S5 clip folder inside 02-mv/<book>/ (also used by G2's STALE_DEPTH check)."""
    if "depth_dir" in exc(book):
        return exc(book)["depth_dir"]
    return DEPTH_DIR_NAME if s5_mode(book) == "legacy" else S5_CAMERA_DIR_NAME


# --- S8 upscale (tools/pipeline/upscale_book.py, verify/s8_upscale.py) ---
HIRES_STAGE = ROOT / "_hires_stage"
# mode '4x'     = model RealESRGAN_x4plus_anime_6B 4x, lossless webp (clean line/watercolor art)
# mode '2blend' = model 4x downscaled to 2x, then 50/50 blend with bicubic 2x of the original crop (keeps crayon/pencil grain)
# optional keys: timeline (file in 02-mv/<book>/); source_dir + source_pattern ({nn} = page number) when crops are NOT cut
# from 01-src/books/<pages_dir>/page-NN.webp (boxes are scaled by actual page size / PAGE_W x PAGE_H; "box_scale": False = boxes are real pixels, no scaling).
# A book missing here is "new": run upscale_book.py <book> --probe, show the sheet to the user, the USER picks 4x or 2blend.
BOOK_UPSCALE = {
    "if-normals-story": {"mode": "4x"},
    "the-people-i-love-the-songs-i-love": {"mode": "4x"},
    "leap-like-a-fish": {"mode": "4x"},
    "the-place-i-want-to-go-back-to-isnt-called-home": {"mode": "4x"},
    "dear-xiao-yangtao": {"mode": "2blend"},
    "singing-in-the-sunshine": {"mode": "2blend"},
    "singing-in-the-sunshine-v2": {"mode": "2blend", "box_scale": False},  # crops are real pixels of the 1672x941 art pages (no PAGE_W x PAGE_H scaling)
    "bouncing-jumping-me": {
        "mode": "2blend", "timeline": "timeline.json",
        "source_dir": r"C:\Users\user\claudecode\LeaBook\01_source\06-蹦蹦跳跳的我",
        "source_pattern": "06-蹦蹦跳跳的我-{nn}.png",
    },
}
UPSCALE_MODEL = "RealESRGAN_x4plus_anime_6B.pth"
UPSCALE_MODEL_SHA256 = "f872d837d3c90ed2e05227bed711af5671a6fd1c9f7d7e91c911a61f155e99da"
