#!/usr/bin/env python
"""verify_s9_speed.py  -- S9 render speed-up verification (read-only w.r.t. the project; all output goes to scratchpad).

Sub-commands (run with:  python -X utf8 verify_s9_speed.py <cmd> ...):
  compare A.mp4 B.mp4 [--expect 1920x1080] [--ass-a X --ass-b Y] [--points name:t1,t2;name2:t3] [--dur SEC]
        checks 1 (framemd5), 2 (PSNR/SSIM), 3 (encode settings), 5 (sampled frames), 2nd-part (.ass font size)
  suite [--repeats 3] [--jobs 14]
        renders the fixed cases with the ORIGINAL tools/render_mv.py and the FAST one, then runs compare on each pair,
        plus check 4 (480p regression, flat + depth), 6 (memory), 7 (project sha256 snapshot), 8 (timing median x3),
        and error-path cleanup (leftover ffmpeg).  Takes ~15-25 min.
  snapshot save|check [--file F]     check 7 only
  transfer                           check 9 only (upload/download MB, units/hour grep in docs)
Exit code 1 if any row is FAIL.
"""
import argparse, ctypes, hashlib, json, os, re, statistics, subprocess, sys, tempfile, threading, time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(r"C:\Users\user\claudecode\leabook-MV")
BOOK = "the-place-i-want-to-go-back-to-isnt-called-home"
BOOKDIR = ROOT / "02-mv" / BOOK
HIRESDIR = ROOT / "_hires_stage" / BOOK / "out"
SCR = Path(__file__).resolve().parent
OUTROOT = SCR / "s9v"
ORIG = ROOT / "tools" / "render_mv.py"
FAST = SCR / "render_mv_fast.py"
PSNR_MIN, SSIM_MIN, MEM_LIMIT_MB = 50.0, 0.999, 8 * 1024

ROWS = []   # (id, item, status, detail)
def add(i, item, status, detail=""):
    ROWS.append((i, item, status, detail)); print(f"[{status}] {i} {item}: {detail}", flush=True)

def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)

def sha256(p, bs=1 << 22):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(bs)
            if not b: break
            h.update(b)
    return h.hexdigest()

# ---------------------------------------------------------------- Win32 helpers (no psutil / no install)
if os.name == "nt":
    k32 = ctypes.WinDLL("kernel32", use_last_error=True); psapi = ctypes.WinDLL("psapi", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE; k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    class PE32(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    class PMC(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]
    class FT(ctypes.Structure):
        _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.DWORD)]

def proc_table():
    snap = k32.CreateToolhelp32Snapshot(2, 0); e = PE32(); e.dwSize = ctypes.sizeof(PE32); t = {}
    if k32.Process32FirstW(snap, ctypes.byref(e)):
        while True:
            t[e.th32ProcessID] = (e.th32ParentProcessID, e.szExeFile);
            if not k32.Process32NextW(snap, ctypes.byref(e)): break
    k32.CloseHandle(snap); return t

def mem_of(pid=None, handle=None):
    h = handle or k32.OpenProcess(0x1010, False, pid)
    if not h: return None
    m = PMC(); m.cb = ctypes.sizeof(PMC); ok = psapi.GetProcessMemoryInfo(h, ctypes.byref(m), m.cb)
    if handle is None: k32.CloseHandle(h)
    return (m.WorkingSetSize, m.PeakWorkingSetSize) if ok else None

def alive(pid):
    h = k32.OpenProcess(0x1000, False, pid)
    if not h: return False
    c = wintypes.DWORD(); k32.GetExitCodeProcess(h, ctypes.byref(c)); k32.CloseHandle(h); return c.value == 259

def sys_times():
    i, k, u = FT(), FT(), FT(); k32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
    f = lambda x: (x.hi << 32) | x.lo
    return f(i), f(k), f(u)          # kernel time includes idle

def cpu_load(seconds=3.0):
    a = sys_times(); time.sleep(seconds); b = sys_times()
    idle, tot = b[0] - a[0], (b[1] - a[1]) + (b[2] - a[2])
    return 100.0 * (1 - idle / tot) if tot else 0.0

def have_psutil():
    try:
        import psutil  # noqa
        return True
    except Exception:
        return False

def run_measured(cmd, cwd, label):
    """Run cmd; sample peak RSS of the whole process tree (psutil not installed -> Win32 psapi via ctypes), wall time, CPU%."""
    env = dict(os.environ, PYTHONUTF8="1")
    t_a, c_a = time.perf_counter(), sys_times()
    p = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    seen, peak_sum, peaks, stop = set(), 0, {}, threading.Event()
    def sampler():
        nonlocal peak_sum
        while not stop.is_set():
            try:
                tab = proc_table(); kids = {p.pid}; ch = True
                while ch:
                    ch = False
                    for pid, (pp, _) in tab.items():
                        if pp in kids and pid not in kids: kids.add(pid); ch = True
                tot = 0
                for pid in kids:
                    m = mem_of(pid)
                    if m: tot += m[0]; peaks[pid] = max(peaks.get(pid, 0), m[1])
                seen.update(kids); peak_sum = max(peak_sum, tot)
            except Exception:
                pass
            stop.wait(0.2)
    th = threading.Thread(target=sampler, daemon=True); th.start()
    log = p.communicate()[0]
    rc = p.returncode
    try:
        mm = mem_of(handle=int(p._handle)); root_peak = mm[1] if mm else 0
    except Exception:
        root_peak = peaks.get(p.pid, 0)
    stop.set(); th.join(2)
    wall = time.perf_counter() - t_a; c_b = sys_times()
    tot = (c_b[1] - c_a[1]) + (c_b[2] - c_a[2]); idle = c_b[0] - c_a[0]
    time.sleep(2.0)
    left = [pid for pid in seen if pid != p.pid and alive(pid)]
    return dict(label=label, rc=rc, wall=wall, peak_tree_mb=peak_sum / 2**20, root_peak_mb=root_peak / 2**20,
                sum_of_peaks_mb=sum(peaks.values()) / 2**20, cpu_pct=100.0 * (1 - idle / tot) if tot else 0.0,
                leftover=left, log=log[-600:])

# ---------------------------------------------------------------- checks
def ffprobe(path):
    r = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    return json.loads(r.stdout or b"{}")

def framemd5(path, stream):
    r = run(["ffmpeg", "-v", "error", "-i", str(path), "-map", stream, "-f", "framemd5", "-"])
    return [l.decode().strip() for l in r.stdout.splitlines() if l and not l.startswith(b"#")]

def check_bitexact(tag, a, b):
    out = []
    for nm, st in (("video", "0:v:0"), ("audio", "0:a:0")):
        la, lb = framemd5(a, st), framemd5(b, st)
        n = min(len(la), len(lb)); first = next((i for i in range(n) if la[i].split(",")[-1] != lb[i].split(",")[-1]), None)
        if first is None and len(la) == len(lb): out.append((nm, True, f"{len(la)} packets/frames identical"))
        else: out.append((nm, False, f"first diff at index {first if first is not None else n} (count {len(la)} vs {len(lb)})"))
    sa, sb = sha256(a), sha256(b)
    ok = all(o[1] for o in out)
    add("1", f"逐位元一致 framemd5 [{tag}]", "PASS" if ok else "FAIL",
        "; ".join(f"{n}:{d}" for n, _, d in out) + f"; file sha256 {'same' if sa == sb else 'DIFFERENT'}")
    return ok

def check_psnr_ssim(tag, a, b):
    def go(flt, pat):
        r = run(["ffmpeg", "-hide_banner", "-i", str(a), "-i", str(b), "-lavfi", f"[0:v][1:v]{flt}", "-f", "null", "-"])
        return re.findall(pat, r.stderr.decode(errors="replace"))
    ps = go("psnr", r"average:(\S+) min:(\S+) max:(\S+)"); ss = go("ssim", r"All:(\S+)")
    if not ps or not ss:
        add("2", f"PSNR/SSIM [{tag}]", "FAIL", "could not parse ffmpeg psnr/ssim output (size mismatch?)"); return False
    f = lambda x: float("inf") if x == "inf" else float(x)
    avg, mn, mx = map(f, ps[-1]); s = f(ss[-1])
    ok = mn >= PSNR_MIN and s >= SSIM_MIN
    add("2", f"PSNR/SSIM 全程 [{tag}]", "PASS" if ok else "FAIL", f"PSNR avg={avg} min={mn} (>= {PSNR_MIN}); SSIM All={s} (>= {SSIM_MIN})")
    return ok

def x264_options(path):
    with open(path, "rb") as f: head = f.read(8 << 20)
    m = re.search(rb"x264 - core (\d+).*?options: ([^\x00]*)", head, re.S)
    if not m:    # faststart puts moov first, mdat next; SEI is in the first sample - search the tail too
        with open(path, "rb") as f:
            f.seek(0, 2); n = f.tell(); f.seek(max(0, n - (8 << 20))); m = re.search(rb"x264 - core (\d+).*?options: ([^\x00]*)", f.read(), re.S)
    return (m.group(1).decode(), m.group(2).decode(errors="replace")) if m else None

def check_encode(tag, path, expect="1920x1080", fps=60, dur=None):
    j = ffprobe(path); v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    got = f'{v.get("width")}x{v.get("height")}'; rf = v.get("avg_frame_rate", "?")
    fps_ok = rf in (f"{fps}/1",) or (rf.count("/") == 1 and rf.split("/")[1] != "0" and abs(int(rf.split("/")[0]) / int(rf.split("/")[1]) - fps) < 0.01)
    base_ok = got == expect and v.get("codec_name") == "h264" and fps_ok
    add("3a", f"解析度/fps/codec [{tag}]", "PASS" if base_ok else "FAIL", f"{got} (want {expect}), {rf} (want {fps}), {v.get('codec_name')}, has_b_frames={v.get('has_b_frames')}")
    opt = x264_options(path)
    if opt is None:
        add("3b", f"crf=18/bframes=0 [{tag}]", "無法驗證", "mp4 內找不到 x264 SEI(options:)；只能用 ffprobe has_b_frames=" + str(v.get("has_b_frames")))
    else:
        crf = re.search(r"\bcrf=([\d.]+)", opt[1]); bf = re.search(r"\bbframes=(\d+)", opt[1])
        ok = bool(crf and float(crf.group(1)) == 18.0 and bf and bf.group(1) == "0")
        add("3b", f"crf=18/bframes=0 (x264 SEI) [{tag}]", "PASS" if ok else "FAIL", f"x264 core {opt[0]}: crf={crf and crf.group(1)} bframes={bf and bf.group(1)} has_b_frames={v.get('has_b_frames')}")
    if dur is not None:
        d = float(j.get("format", {}).get("duration", 0))
        add("3c", f"片長 [{tag}]", "PASS" if abs(d - dur) <= 0.06 else "FAIL", f"{d:.3f}s (expect {dur:.3f}s, tol 0.06; cover intro/outro included)")

def grab(path, n, size):
    w, h = size
    r = run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"select=eq(n\\,{n})", "-vsync", "0", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    return r.stdout if len(r.stdout) == w * h * 3 else None

def check_frames(tag, a, b, points, outdir, fps=60):
    import numpy as np
    from PIL import Image
    j = ffprobe(a); v = next(s for s in j["streams"] if s["codec_type"] == "video"); size = (v["width"], v["height"])
    outdir.mkdir(parents=True, exist_ok=True); bad = []; info = []
    for name, ts in points:
        for t in ts:
            n = round(t * fps); fa, fb = grab(a, n, size), grab(b, n, size)
            if fa is None or fb is None: bad.append(f"{name}@{t}s: frame missing"); continue
            same = hashlib.md5(fa).hexdigest() == hashlib.md5(fb).hexdigest()
            A = np.frombuffer(fa, np.uint8).astype(np.float64); B = np.frombuffer(fb, np.uint8).astype(np.float64)
            mse = float(((A - B) ** 2).mean()); psnr = float("inf") if mse == 0 else 10 * np.log10(255 ** 2 / mse)
            sd = float(A.std()); mean = float(A.mean())
            Image.frombytes("RGB", size, fa).save(outdir / f"{tag}_{name}_{t}s_A.png")
            if not same: Image.frombytes("RGB", size, fb).save(outdir / f"{tag}_{name}_{t}s_B.png")
            ok = (same or psnr >= PSNR_MIN) and sd > 3.0          # sd>3: not a flat/broken frame
            if not ok: bad.append(f"{name}@{t}s md5_same={same} psnr={psnr:.1f} std={sd:.1f}")
            info.append(f"{name}@{t}s {'md5=' if same else 'psnr%.1f' % psnr} mean{mean:.0f}/sd{sd:.0f}")
    add("5", f"抽格 md5/PSNR + 非破圖 [{tag}]", "FAIL" if bad else "PASS", ("; ".join(bad) if bad else "") + (" | " if bad else "") + "; ".join(info))
    return not bad

def ass_fontsize(p):
    for l in Path(p).read_text(encoding="utf-8-sig").splitlines():
        if l.startswith("Style:"): return int(l.split(",")[2])
    return None

def check_ass(tag, a, b, height):
    fa, fb = ass_fontsize(a), ass_fontsize(b); exp = int(62 * (height / 1080) * 1.5)
    same = Path(a).read_bytes() == Path(b).read_bytes()
    add("6a", f"歌詞字級 1.5 倍 (.ass) [{tag}]", "PASS" if fa == fb == exp and same else "FAIL",
        f"Fontsize orig={fa} fast={fb} expect={exp} (62*{height}/1080*1.5); .ass bytes {'identical' if same else 'DIFFER'}. 看起來是否正常 -> 人判斷")

def compare(a, b, tag, expect, points, outdir, ass=None, dur=None, height=1080):
    check_bitexact(tag, a, b); check_psnr_ssim(tag, a, b)
    check_encode(tag + ":orig", a, expect, 60, dur); check_encode(tag + ":fast", b, expect, 60, dur)
    if points: check_frames(tag, a, b, points, outdir)
    aa, ab = (Path(a).with_suffix(".ass"), Path(b).with_suffix(".ass")) if ass is None else ass
    if aa.exists() and ab.exists(): check_ass(tag, aa, ab, height)

# ---------------------------------------------------------------- snapshot (check 7)
def snap_files():
    files = [p for p in BOOKDIR.rglob("*") if p.is_file()]
    files += [ROOT / "tools" / "render_mv.py"] + [p for p in HIRESDIR.rglob("*") if p.is_file()] + [p for p in (HIRESDIR.parent).glob("manifest.json")]
    return sorted(set(files))

def snapshot():
    return {str(p): [p.stat().st_size, sha256(p)] for p in snap_files()}

def snapshot_check(before):
    after = snapshot(); added = sorted(set(after) - set(before)); gone = sorted(set(before) - set(after))
    changed = sorted(k for k in before if k in after and before[k] != after[k])
    ok = not (added or gone or changed)
    st = BOOKDIR / "status.json"
    add("7", "既有檔 sha256 不變、status.json 未動", "PASS" if ok else "FAIL",
        f"{len(before)} files hashed (book dir + hires out + tools/render_mv.py); added={len(added)} removed={len(gone)} changed={len(changed)}; status.json sha256 {before.get(str(st), ['', ''])[1][:12]} -> {after.get(str(st), ['', ''])[1][:12]}" + (f"; {added[:3]} {gone[:3]} {changed[:3]}" if not ok else ""))
    return ok

# ---------------------------------------------------------------- transfer / units (check 9)
def transfer():
    up = {"hires out (放大圖)": sum(p.stat().st_size for p in HIRESDIR.glob("*") if p.is_file()),
          "depth_gpu480 (現有深度鏡頭 480p，僅作量級參考)": sum(p.stat().st_size for p in (BOOKDIR / "depth_gpu480").glob("*") if p.is_file()),
          "song": (ROOT / json.load(open(BOOKDIR / "timeline_hires.json", encoding="utf-8"))["song"]).stat().st_size,
          "timeline_hires.json": (BOOKDIR / "timeline_hires.json").stat().st_size}
    mb = {k: v / 2**20 for k, v in up.items()}
    end = float(json.load(open(BOOKDIR / "timeline_hires.json", encoding="utf-8"))["end"]); total_s = end + 3 + 5
    ref = next((p for p in [BOOKDIR / "preview" / "s9_test_flat_1080p_10s.mp4"] if p.exists()), None)
    rate = (ref.stat().st_size / 2**20) / 10.0 if ref else None
    add("9a", "上傳 MB (hires out + 歌 + timeline)", "PASS", f"hires={mb['hires out (放大圖)']:.1f} song={mb['song']:.1f} tl={mb['timeline_hires.json']:.2f} => {mb['hires out (放大圖)']+mb['song']+mb['timeline_hires.json']:.1f} MB; 若連 480p 深度鏡頭一起搬 +{mb['depth_gpu480 (現有深度鏡頭 480p，僅作量級參考)']:.1f} MB (1080p 深度鏡頭尚不存在，大小未知)")
    if rate:
        add("9b", "下載 MB 預估 (成品 1080p crf18)", "PASS", f"{rate:.2f} MB/s (preview 10s=26.2MB) x {total_s:.1f}s (248.08+3+5) = {rate*total_s:.0f} MB；位元率隨內容變，誤差約 ±30%（只用 10 秒片段外推）")
    docs = [ROOT / "COLAB-DEPTHFLOW-NOTES.md", ROOT / "PROGRESS.md", ROOT / "COLAB-L4-PLAN.md", ROOT / "TASKS.md"] + sorted((ROOT / "tools").glob("colab_*.py"))
    for gpu in ("T4", "L4", "A100"):
        hits = []
        for d in docs:
            if not d.exists(): continue
            for i, l in enumerate(d.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if re.search(r"units?\s*/\s*(小時|hr|h)|units/小時|units per hour|每小時.*units", l, re.I) and re.search(rf"\b{gpu}\b", l):
                    hits.append(f"{d.name}:{i}: " + re.sub(r"\s+", " ", l)[:140])
        add(f"9c-{gpu}", f"{gpu} units/小時 (專案文件搜尋)", "PASS" if hits else "未知", "; ".join(hits[:2]) if hits else "文件中找不到，需使用者提供（不可執行 colab usage，不編數字）")

# ---------------------------------------------------------------- suite
CASES = {   # all on timeline_hires.json, 1080p; out names get a unique suffix; ranges in song seconds
    "cover": (["--from", "0", "--to", "2.5"], [("cover_pure", [0.5, 2.9]), ("cover_xfade", [3.4, 4.2])], 2.5 + 3.0),
    "xfade": (["--from", "19.5", "--to", "21.5"], [("pre", [0.1]), ("xfade_mid", [0.9, 1.4]), ("post", [1.9]), ("lyric_end", [0.6])], 2.0),
    "lyric": (["--from", "17.5", "--to", "19.3"], [("lyric", [0.1, 0.7, 1.2])], 1.8),
    "outro": (["--from", "246.5", "--to", "248.08"], [("mv", [0.3]), ("to_cover_xfade", [1.0, 1.4]), ("cover_pure", [3.0, 6.4])], 1.58 + 5.0),
}

def mkcmd(script, tl, args, out, jobs=None):
    c = [sys.executable, "-X", "utf8", str(script), str(tl), *args, "--out", str(out)]
    return c + (["--jobs", str(jobs)] if jobs else [])

def timing_table(res):
    base = statistics.median(r["wall"] for r in res["orig"]) if res.get("orig") else None
    add("8", "計時表 (xfade 2s 片段 1080p，3 次取中位數)", "PASS", "")
    for k in ("orig", "j4", "j8", "j14"):
        if k not in res: continue
        w = [r["wall"] for r in res[k]]; med = statistics.median(w)
        print(f"     {k:5s} runs={['%.1f' % x for x in w]} median={med:.1f}s  vs orig x{(base/med) if base else 0:.2f}  frames/s={120/med:.2f}  peak_tree={max(r['peak_tree_mb'] for r in res[k]):.0f}MB cpu={statistics.mean(r['cpu_pct'] for r in res[k]):.0f}%", flush=True)
        ROWS.append(("8", f"  {k}", "INFO", f"runs={['%.1f' % x for x in w]} median={med:.1f}s speedup_vs_orig=x{(base/med) if base else 0:.2f}"))

def suite(args):
    d = OUTROOT / time.strftime("run_%Y%m%d_%H%M%S"); d.mkdir(parents=True)
    add("0", "環境", "INFO", f"python {sys.version.split()[0]}; psutil {'有' if have_psutil() else '未安裝 -> 用 Win32 psapi(ctypes)取樣，未安裝任何套件'}; out={d}")
    base = [cpu_load(1.5) for _ in range(3)]
    ncpu = os.cpu_count()
    add("8-base", "量測前 CPU 使用率基線", "INFO", f"{[round(x, 1) for x in base]} % (3 x 1.5s, {ncpu} logical CPUs); 其它背景程序會影響秒數")
    before = snapshot(); (d / "snap_before.json").write_text(json.dumps(before)); print("snapshot before:", len(before), "files", flush=True)
    tl = BOOKDIR / "timeline_hires.json"; tl480 = BOOKDIR / "timeline.json"
    allres = {}
    for cname, (cargs, pts, dur) in CASES.items():
        reps = args.repeats if cname == "xfade" else 1
        res = {"orig": [], "j14": []}
        variants = [("orig", ORIG, None), ("j14", FAST, args.jobs)] + ([("j4", FAST, 4), ("j8", FAST, 8)] if cname == "xfade" else [])
        for k in range(reps):
            for vn, script, jobs in variants:
                out = d / f"{cname}_{vn}_r{k}.mp4"
                r = run_measured(mkcmd(script, tl, ["--height", "1080", *cargs], out, jobs), ROOT, f"{cname}/{vn}/{k}")
                res.setdefault(vn, []).append(r | {"out": out})
                print(f"  {r['label']}: rc={r['rc']} wall={r['wall']:.1f}s peak_tree={r['peak_tree_mb']:.0f}MB root_peak={r['root_peak_mb']:.0f}MB leftover={r['leftover']}", flush=True)
                if r["rc"] != 0: add("run", r["label"], "FAIL", r["log"])
        allres[cname] = res
        o, f_ = res["orig"][0]["out"], res["j14"][0]["out"]
        if o.exists() and f_.exists():
            compare(o, f_, cname, "1920x1080", pts, d / "frames", dur=dur)
            others = [r["out"] for vn in res for r in res[vn] if r["out"].exists()]
            same = all(sha256(x) == sha256(o) for x in others)
            add("1b", f"全部重複/jobs 變體 sha256 皆同 [{cname}]", "PASS" if same else "FAIL", f"{len(others)} files vs orig[0]")
    timing_table(allres["xfade"])
    # memory (check 6)
    peak_fast = max(r["peak_tree_mb"] for c in allres.values() for r in c["j14"]); peak_orig = max(r["peak_tree_mb"] for c in allres.values() for r in c["orig"])
    peak_root = max(r["root_peak_mb"] for c in allres.values() for r in c["j14"])
    add("6", "記憶體峰值 (含子程序，jobs=%d)" % args.jobs, "PASS" if peak_fast <= MEM_LIMIT_MB else "FAIL",
        f"fast tree peak {peak_fast:.0f} MB (root PeakWorkingSet {peak_root:.0f} MB) vs limit {MEM_LIMIT_MB} MB; orig tree peak {peak_orig:.0f} MB. 片段只 2-5 秒，但 build_shot 會載入全部 42 鏡頭，視窗 jobs*2 格固定，故與全曲同量級（全曲未實測）")
    # 480p regression (check 4)
    for nm, extra in (("480p flat", []), ("480p depth(--depth-dir depth_gpu480)", ["--depth-dir", str(BOOKDIR / "depth_gpu480")])):
        key = nm.split()[1]; ws = {"orig": [], "fast": []}
        for k in range(args.repeats):
            for vn, script, jobs in (("orig", ORIG, None), ("fast", FAST, args.jobs)):
                out = d / f"r480_{key}_{vn}_r{k}.mp4"
                r = run_measured(mkcmd(script, tl480, ["--height", "480", "--from", "20", "--to", "24", *extra], out, jobs), ROOT, f"{nm}/{vn}/{k}")
                ws[vn].append(r | {"out": out})
                if r["rc"] != 0: add("run", r["label"], "FAIL", r["log"])
        o, f_ = ws["orig"][0]["out"], ws["fast"][0]["out"]
        if o.exists() and f_.exists():
            same = sha256(o) == sha256(f_)
            add("4", f"{nm} 4s (--from 20 --to 24) orig vs fast 檔案 sha256", "PASS" if same else "FAIL",
                f"orig {sha256(o)[:12]} fast {sha256(f_)[:12]}; orig median {statistics.median(r['wall'] for r in ws['orig']):.1f}s fast median {statistics.median(r['wall'] for r in ws['fast']):.1f}s")
            compare(o, f_, "480p-" + key.split("(")[0], "852x480", [("mid", [1.0, 3.0])], d / "frames", dur=4.0, height=480)
    # error path: bogus song -> encoder dies; no leftover ffmpeg / python
    T = json.load(open(tl, encoding="utf-8")); T["song"] = str(d / "no_such_song.mp3"); bad_tl = d / "tl_badsong.json"
    bad_tl.write_text(json.dumps(T), encoding="utf-8")
    # timeline paths are relative to ROOT cwd and hires_dir too, fine
    r = run_measured(mkcmd(FAST, bad_tl, ["--height", "1080", "--from", "19.5", "--to", "21.5"], d / "bad.mp4", args.jobs), ROOT, "errorpath")
    add("10", "錯誤路徑(歌曲不存在)後不殘留程序", "PASS" if not r["leftover"] and r["wall"] < 120 else "FAIL", f"rc={r['rc']} wall={r['wall']:.1f}s leftover pids={r['leftover']} (子孫程序在結束後 2s 仍存活者)")
    snapshot_check(before)
    transfer()
    out = d / "results.json"; out.write_text(json.dumps([list(r) for r in ROWS], ensure_ascii=False, indent=1), encoding="utf-8")
    return d

def print_table():
    print("\n==== PASS/FAIL 表 ====")
    for i, item, st, det in ROWS: print(f"{st:6s} | {i:6s} | {item} | {det}")
    n = {s: sum(1 for r in ROWS if r[2] == s) for s in ("PASS", "FAIL", "無法驗證", "未知", "INFO")}
    print("summary:", n)

def parse_points(s):
    pts = []
    for part in filter(None, s.split(";")):
        nm, ts = part.split(":"); pts.append((nm, [float(x) for x in ts.split(",")]))
    return pts

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("compare"); c.add_argument("a"); c.add_argument("b"); c.add_argument("--expect", default="1920x1080")
    c.add_argument("--points", default=""); c.add_argument("--dur", type=float); c.add_argument("--ass-a"); c.add_argument("--ass-b")
    c.add_argument("--tag", default="pair"); c.add_argument("--height", type=int, default=1080)
    s = sp.add_parser("suite"); s.add_argument("--repeats", type=int, default=3); s.add_argument("--jobs", type=int, default=14)
    n = sp.add_parser("snapshot"); n.add_argument("mode", choices=["save", "check"]); n.add_argument("--file", default=str(OUTROOT / "snapshot.json"))
    sp.add_parser("transfer")
    a = ap.parse_args(); OUTROOT.mkdir(exist_ok=True)
    if a.cmd == "compare":
        ass = (Path(a.ass_a), Path(a.ass_b)) if a.ass_a and a.ass_b else None
        compare(Path(a.a), Path(a.b), a.tag, a.expect, parse_points(a.points), OUTROOT / "frames", ass, a.dur, a.height)
    elif a.cmd == "suite": suite(a)
    elif a.cmd == "transfer": transfer()
    elif a.cmd == "snapshot":
        f = Path(a.file)
        if a.mode == "save": f.write_text(json.dumps(snapshot())); print("saved", f)
        else: snapshot_check(json.loads(f.read_text()))
    print_table()
    sys.exit(1 if any(r[2] == "FAIL" for r in ROWS) else 0)

if __name__ == "__main__":
    main()
