"""繪本 MV 渲染：插畫（只取裁切框）＋緩慢推拉運鏡＋交叉淡化＋歌詞字幕＋原曲。

python tools/render_mv.py 02-mv/<book>/timeline.json [--height 1080] [--fps 30] [--from S --to S] [--out file.mp4]
在專案根目錄執行。畫面用 PIL 逐格產生後 pipe 給 ffmpeg，歌詞以 ASS 字幕燒入。
"""
import argparse, json, math, os, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageFilter, ImageEnhance

ap = argparse.ArgumentParser()
ap.add_argument("timeline")
ap.add_argument("--height", type=int, default=480)   # 先看 480/720 樣片，確認後才 --height 1080
ap.add_argument("--fps", type=int, default=60)
ap.add_argument("--from", dest="t0", type=float, default=0.0)
ap.add_argument("--to", dest="t1", type=float, default=None)
ap.add_argument("--no-book-cover", action="store_true", help="ignore timeline book_cover (intro/outro full cover spread)")
ap.add_argument("--out", default=None)
ap.add_argument("--xfade", type=float, default=1.6)
ap.add_argument("--layout", choices=["card", "fit", "cover"], default="cover")
ap.add_argument("--depth", action="store_true", help="use DepthFlow clips from <book>/depth/shot_XX.mp4 (tools/depth_clips.py)")
ap.add_argument("--lyric-scale", type=float, default=1.5, help="lyric font size multiplier (1.0 = 62px at 1080p; 1.5 chosen 2026-11-26)")
ap.add_argument("--crf", type=int, default=18, help="x264 CRF (18 chosen 2026-11-26; 23 made slow pans pulse)")
ap.add_argument("--x264-params", default="bframes=0", help="-x264-params; bframes=0 stops the 15Hz detail pulsing on slow pans (2026-11-26)")
ap.add_argument("--jobs", type=int, default=8, help="render threads, default 8, allowed 1..16 and jobs*2 < 48 (ClipReader cache window); PIL releases the GIL; output identical to serial (--jobs 1)")
ap.add_argument("--depth-dir", default=None, help="folder with shot_XX.mp4 (default <book>/depth); implies --depth")
ap.add_argument("--loudness", type=float, default=None,
                help="target integrated loudness in LUFS (new books: -16, user approved 2026-11-30). Measures the song part "
                     "used (with its fade) and applies ONE linear gain (no compression); capped so true peak stays <= -1 dBTP. "
                     "Default: no change (output identical to before).")
a = ap.parse_args()
if a.depth_dir: a.depth = True
CLIP_WINDOW = 48      # ClipReader frame cache window; the in-flight render window (jobs*2) must stay below it
if not (1 <= a.jobs <= 16 and a.jobs * 2 < CLIP_WINDOW):
    sys.exit(f"--jobs must be 1..16 and jobs*2 < {CLIP_WINDOW} (got {a.jobs})")

T = json.load(open(a.timeline, encoding="utf-8"))
book_dir = Path(a.timeline).parent
H = a.height; W = (H * 16 // 9) // 2 * 2; S = H / 1080
END = float(T["end"])
t0, t1 = a.t0, (a.t1 if a.t1 is not None else END)
# book_cover：片頭／片尾放完整封面跨頁（無聲），和 MV 之間用交叉淡化，不經過黑畫面（2026-11-26 使用者要求）
BC = None if a.no_book_cover else T.get("book_cover")
INTRO = float(BC.get("intro", 0)) if BC and t0 <= 0 else 0.0
OUTRO = float(BC.get("outro", 0)) if BC and t1 >= END else 0.0
BCX = float(BC.get("xfade", 1.5)) if BC else 0.0
_tag = a.layout + ("_depth" if a.depth else "") + ("_hires" if T.get("hires_dir") else "")
out = Path(a.out) if a.out else book_dir / (f"mv_{_tag}.mp4" if H >= 1080 else f"mv_{_tag}_{H}p.mp4")
if T.get("hires_dir") and out.exists():       # S9 safety: never overwrite an existing hires output (delete it yourself to redo)
    sys.exit(f"refusing to overwrite existing {out}")


class ClipReader:
    """Reads a DepthFlow clip frame by frame (forward only), returns PIL images."""
    def __init__(self, path):
        info = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
                               "-show_entries", "stream=width,height,nb_read_packets,r_frame_rate", "-of", "csv=p=0", str(path)],
                              capture_output=True, text=True, check=True).stdout.strip().split(",")
        self.w, self.h = int(info[0]), int(info[1])
        num, den = info[2].split("/"); self.fps = float(num) / float(den)
        self.n = int(info[3]); self.path = path; self.p = None; self.k = -1; self.img = None
        self.lock = threading.Lock(); self.cache = {}
    def get(self, k):
        with self.lock:
            return self._get(k)
    def _get(self, k):
        k = max(0, min(self.n - 1, k))
        if k in self.cache:
            return self.cache[k]
        if self.p is None:
            self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(self.path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                      stdout=subprocess.PIPE)
        while self.k < k:
            buf = self.p.stdout.read(self.w * self.h * 3)
            if len(buf) < self.w * self.h * 3:
                break
            self.img = Image.frombytes("RGB", (self.w, self.h), buf); self.k += 1
            self.cache[self.k] = self.img
            self.cache.pop(self.k - CLIP_WINDOW, None)
        return self.cache.get(k, self.img)
    def close(self):
        if self.p:
            self.p.kill(); self.p = None
        self.cache.clear()

# ---------- shots ----------
# layout: card ＝插畫卡片＋模糊背景（第一版）；fit ＝插畫撐滿畫面高度；cover ＝插畫鋪滿整個畫面、沿長邊慢慢平移
LAYOUT = a.layout
if LAYOUT == "card":
    CARD_W, CARD_H, CARD_CY = int(1720 * S), int(840 * S), int(470 * S)
else:
    CARD_W, CARD_H, CARD_CY = W, H, H // 2
src_cache = {}
# S9: timeline_hires.json has hires_dir -> read the already-cropped upscaled <hires_dir>/<key>.webp (and cover.webp); no pages_dir/crops cropping.
# Without hires_dir everything below behaves exactly as before.
HIRES = Path(T["hires_dir"]) if T.get("hires_dir") else None
hires_cache = {}
def hires_img(key):
    if key not in hires_cache:
        hires_cache[key] = Image.open(HIRES / f"{key}.webp").convert("RGB")
    return hires_cache[key]
def page(key):
    n = key[1:3]
    if n not in src_cache:
        src_cache[n] = Image.open(Path(T["pages_dir"]) / f"page-{n}.webp").convert("RGB")
    return src_cache[n]

# 歌詞底下的漸層（fit / cover 時歌詞壓在圖上）
grad = None
if LAYOUT != "card":
    g = Image.new("L", (1, H), 0)
    for y in range(H):
        v = (y - H * 0.55) / (H * 0.45)
        g.putpixel((0, y), int(215 * max(0, min(1, v)) ** 1.2))
    grad = g.resize((W, H))
    black = Image.new("RGB", (W, H), 0)

def build_shot(i, start, key):
    end = T["shots"][i + 1][0] if i + 1 < len(T["shots"]) else END
    lay = T.get("layouts", {}).get(key, LAYOUT)   # per-image override, e.g. "fit" for small/tall pictures
    if HIRES:
        img = hires_img(key)                       # same aspect as the crop; bw/bh below use its real (upscaled) size
    else:
        x0, y0, x1, y1 = T["crops"][key]
        img = page(key).crop((x0, y0, x1, y1))
    clip = None
    if a.depth:
        clip = ClipReader((Path(a.depth_dir) if a.depth_dir else book_dir / "depth") / f"shot_{i:02d}.mp4")
        img = img.resize((clip.w, clip.h), Image.LANCZOS)
    bw, bh = img.size
    if lay == "cover":
        cw, ch = W, H
    else:
        s = min(CARD_W / bw, CARD_H / bh)
        cw, ch = int(round(bw * s)), int(round(bh * s))
    # 背景：同張插畫放大鋪滿、模糊、壓暗
    bs = max(W / bw, H / bh) * 1.1
    bg = img.resize((int(bw * bs), int(bh * bs)), Image.BICUBIC)
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
    bg = bg.filter(ImageFilter.GaussianBlur(40 * S))
    bg = ImageEnhance.Brightness(bg).enhance(0.45)
    cx, cy = (W - cw) // 2, CARD_CY - ch // 2
    if lay != "cover":
        sh = Image.new("L", (W, H), 0)
        sh.paste(150, (cx + int(8 * S), cy + int(14 * S), cx + cw + int(8 * S), cy + ch + int(14 * S)))
        sh = sh.filter(ImageFilter.GaussianBlur(22 * S))
        bg = Image.composite(Image.new("RGB", (W, H), 0), bg, sh)
    # 取景窗：和卡片同比例、能放進原圖的最大框
    ar = cw / ch
    fw, fh = (bw, bw / ar) if bw / bh <= ar else (bh * ar, bh)
    fw, fh = min(fw, bw), min(fh, bh)
    zin = i % 2 == 0
    sign = -1 if (i // 2) % 2 else 1
    if lay == "cover":                       # 沿著多出來的那個方向從一端移到另一端
        axis = "y" if bh - fh > bw - fw else "x"
        z0, z1 = (1.0, 1.06) if zin else (1.06, 1.0)
        p0, p1 = -0.85 * sign, 0.85 * sign
    else:
        axis = "x"
        z0, z1 = (1.0, 1.10) if zin else (1.10, 1.0)
        p0, p1 = -0.35 * sign, 0.35 * sign
    # focus：取景框固定在這個高度（0＝裁切框頂、1＝底），只輕微上下漂移，不再整張從上掃到下（避免切臉，2026-11-26）
    fy = T.get("focus", {}).get(key) if lay == "cover" else None
    return (dict(start=start, end=end, img=img, bw=bw, bh=bh, cw=cw, ch=ch, cx=cx, cy=cy, bg=bg,
                      fw=fw, fh=fh, z0=z0, z1=z1, p0=p0, p1=p1, axis=axis, clip=clip, lay=lay, fy=fy, sign=sign))
with ThreadPoolExecutor(max(1, a.jobs)) as _ex:
    shots = list(_ex.map(lambda t: build_shot(t[0], t[1][0], t[1][1]), enumerate(T["shots"])))

def ease(u):
    return 0.5 - 0.5 * math.cos(math.pi * min(max(u, 0), 1))

def render_shot(sh, t):
    pad = a.xfade / 2
    u = (t - (sh["start"] - pad)) / ((sh["end"] + pad) - (sh["start"] - pad))
    u = min(max(u, 0.0), 1.0)                   # 等速運動：交叉淡化時兩張都還在動，不會停頓
    z = sh["z0"] + (sh["z1"] - sh["z0"]) * u
    p = sh["p0"] + (sh["p1"] - sh["p0"]) * u
    ww, wh = sh["fw"] / z, sh["fh"] / z
    rx, ry = (sh["bw"] - ww) / 2, (sh["bh"] - wh) / 2
    cxw, cyw = sh["bw"] / 2, sh["bh"] / 2
    if sh["fy"] is not None:
        cyw = sh["fy"] * sh["bh"] + sh["sign"] * (u - 0.5) * 0.06 * sh["bh"]
        cyw = min(max(cyw, wh / 2), sh["bh"] - wh / 2)
        if sh["axis"] == "x":
            cxw += 0.3 * p * rx
    elif sh["axis"] == "x":
        cxw += p * rx
    else:
        cyw += p * ry
    box = (cxw - ww / 2, cyw - wh / 2, cxw + ww / 2, cyw + wh / 2)
    src = sh["img"]
    if sh["clip"] is not None:
        src = sh["clip"].get(int(round((t - (sh["start"] - pad)) * sh["clip"].fps)))
    card = src.transform((sh["cw"], sh["ch"]), Image.EXTENT, box, Image.BICUBIC)
    if sh["lay"] == "cover":
        return card
    fr = sh["bg"].copy()
    fr.paste(card, (sh["cx"], sh["cy"]))
    return fr

# optional per-change crossfade (timeline "shot_xfade": one length per shot change, tools/beat_snap.py, 2026-11-30).
# Each length is capped at --xfade, because clips and motion still run from start - xfade/2 to end + xfade/2.
# Without the key every change uses --xfade (output identical to before).
XF = T.get("shot_xfade")
if XF is not None and len(XF) != len(shots) - 1:
    sys.exit(f"shot_xfade has {len(XF)} values, need {len(shots) - 1}")
def xf_into(j):
    """crossfade length of the change into shot j (j >= 1)"""
    return a.xfade if XF is None else min(float(XF[j - 1]), a.xfade)

def frame(t):
    idx = max(i for i, s in enumerate(shots) if s["start"] <= t or i == 0)
    cur = render_shot(shots[idx], t)
    if idx + 1 < len(shots) and t > shots[idx + 1]["start"] - xf_into(idx + 1) / 2:
        d = xf_into(idx + 1)
        nxt = render_shot(shots[idx + 1], t)
        cur = Image.blend(cur, nxt, ease((t - (shots[idx + 1]["start"] - d / 2)) / d))
    elif idx > 0 and t < shots[idx]["start"] + xf_into(idx) / 2:
        d = xf_into(idx)
        prv = render_shot(shots[idx - 1], t)
        cur = Image.blend(prv, cur, ease((t - (shots[idx]["start"] - d / 2)) / d))
    if grad is not None:
        cur = Image.composite(black, cur, grad)
    fo = float(T.get("fade_out", 0))
    k = 1.0
    if t < 1.0 and not INTRO:
        k = ease(t / 1.0)
    if fo and t > END - fo and not OUTRO:
        k = min(k, ease((END - t) / fo))
    if k < 1:
        cur = ImageEnhance.Brightness(cur).enhance(k)
    return cur

COVER = None
if BC:
    _ci = Image.open((HIRES / "cover.webp") if HIRES else (Path(T["pages_dir"]) / BC["page"])).convert("RGB")
    _bs = max(W / _ci.width, H / _ci.height) * 1.1
    COVER = _ci.resize((int(_ci.width * _bs), int(_ci.height * _bs)), Image.BICUBIC)
    COVER = COVER.crop(((COVER.width - W) // 2, (COVER.height - H) // 2, (COVER.width - W) // 2 + W, (COVER.height - H) // 2 + H))
    COVER = ImageEnhance.Brightness(COVER.filter(ImageFilter.GaussianBlur(30 * S))).enhance(0.45)
    _s = min(W / _ci.width, H / _ci.height)
    _fg = _ci.resize((round(_ci.width * _s), round(_ci.height * _s)), Image.LANCZOS)
    COVER.paste(_fg, ((W - _fg.width) // 2, (H - _fg.height) // 2))

def frame_out(tau):
    """tau = output time. Intro cover, MV (crossfaded in/out of the cover), outro cover."""
    t = t0 + tau - INTRO
    if t < 0:
        return COVER
    if t >= END and OUTRO:
        return COVER
    cur = frame(min(t, END - 1e-3))
    if INTRO and t < BCX:
        cur = Image.blend(COVER, cur, ease(t / BCX))
    if OUTRO and t > END - BCX:
        cur = Image.blend(cur, COVER, ease((t - (END - BCX)) / BCX))
    return cur

# ---------- lyrics (ASS) ----------
def ts(x):
    x = max(0.0, x - t0) + INTRO
    return f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"

ass = out.with_suffix(".ass")
fs, outl, mv = int(62 * S * a.lyric_scale), max(2, round((3 if LAYOUT == "card" else 5) * S)), int(48 * S)
lines = [
    "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "",
    "[V4+ Styles]",
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
    f"Style: Lyric,Microsoft JhengHei,{fs},&H00FFFFFF,&H00FFFFFF,&H00302010,&H80000000,1,0,0,0,100,100,{int(4*S)},0,1,{outl},{max(1,round(2*S))},2,60,60,{mv},1",
    "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
]
for s, e, txt in T["lyrics"]:
    if e <= t0 or s >= t1:
        continue
    lines.append(f"Dialogue: 0,{ts(s)},{ts(e)},Lyric,,0,0,0,,{{\\fad(250,300)}}{txt}")
ass.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

# ---------- loudness (optional, --loudness) ----------
AFADE = f"afade=t=out:st={max(0, (END - t0) - float(T.get('fade_out', 0)))}:d={T.get('fade_out', 0)}" if t1 >= END else "anull"
TP_MAX = -1.0
GAIN = []
def measure(af):
    """integrated loudness (LUFS) and true peak (dBTP) of the song part used, after af"""
    r = subprocess.run(["ffmpeg", "-nostats", "-ss", str(t0), "-t", str(t1 - t0), "-i", T["song"], "-map", "0:a",
                        "-af", af + ",ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    i = [float(l.split()[1]) for l in tail.splitlines() if l.strip().startswith("I:")]
    pk = [float(l.split()[1]) for l in tail.splitlines() if l.strip().startswith("Peak:")]
    if not i or not pk:
        sys.exit("loudness: could not measure the song (ffmpeg ebur128)")
    return i[0], pk[0]
if a.loudness is not None:
    I0, TP0 = measure(AFADE)
    g = a.loudness - I0
    if TP0 + g > TP_MAX:
        g = TP_MAX - TP0
        if a.loudness - (I0 + g) > 0.1:
            print(f"WARN loudness: gain capped by true peak; result about {I0 + g:.1f} LUFS, not {a.loudness}", flush=True)
    GAIN = [f"volume={g:.2f}dB"]
    print(f"loudness: song part {I0:.1f} LUFS, true peak {TP0:.1f} dBTP -> gain {g:+.2f} dB "
          f"(target {a.loudness} LUFS, peak <= {TP_MAX} dBTP)", flush=True)

# ---------- encode ----------
fonts = "C\\:/Windows/Fonts"
ass_f = str(ass.resolve()).replace("\\", "/").replace(":", "\\:")
cmd = ["ffmpeg", "-v", "error", "-y",
       "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(a.fps), "-i", "-",
       "-ss", str(t0), "-t", str(t1 - t0), "-i", T["song"],
       "-vf", f"subtitles='{ass_f}':fontsdir='{fonts}'",
       "-af", ",".join(GAIN + [AFADE]
                       + ([f"adelay={int(INTRO * 1000)}:all=1"] if INTRO else []) + (["apad"] if INTRO or OUTRO else [])),
       "-c:v", "libx264", "-preset", "medium", "-crf", str(a.crf),
       *(["-x264-params", a.x264_params] if a.x264_params else []), "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-t", f"{t1 - t0 + INTRO + OUTRO:.3f}", "-movflags", "+faststart", str(out)]
p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
n = int(round((t1 - t0 + INTRO + OUTRO) * a.fps))
def work(f):
    return frame_out(f / a.fps).tobytes()
def close_old(f):
    t = t0 + f / a.fps - INTRO
    idx = max([i for i, s in enumerate(shots) if s["start"] <= t] or [0])
    for j in range(max(0, idx - 2)):
        if shots[j]["clip"] is not None:
            shots[j]["clip"].close()
with ThreadPoolExecutor(max(1, a.jobs)) as ex:
    pend = []; nxt_f = 0; WIN = a.jobs * 2
    for f in range(n):
        while nxt_f < n and len(pend) < WIN:
            close_old(nxt_f); pend.append(ex.submit(work, nxt_f)); nxt_f += 1
        p.stdin.write(pend.pop(0).result())
        if f % (a.fps * 10) == 0:
            print(f"{t0 + f / a.fps:6.1f}s / {t1:.1f}s", flush=True)
p.stdin.close()
sys.exit(p.wait()) if p.wait() else print("done ->", out)
