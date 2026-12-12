#!/usr/bin/env python3
"""S8 image upscale, one command, safe by construction.

  python -X utf8 tools/pipeline/upscale_book.py <book>... [--scale 4|2blend|auto] [--probe] [--session NAME]
                                                [--dry-run] [--force] [--check-watchdog] [--stage-root DIR] [--resume NAME]

  --dry-run         print the plan only; NO Colab call and NOTHING is written, renamed or deleted (in/, manifest, probe/ untouched).
  --probe           upscale 3 representative crops, write _hires_stage/<book>/probe/sheet.png (bicubic | 2x blend | model 4x);
                    out/ is not touched. The USER picks 4x or 2blend from the sheet; then add the book to config.BOOK_UPSCALE.
  --scale auto      use config.BOOK_UPSCALE[book] (a book not in the table is refused: probe it first).
  --force           allow replacing a non-empty out/ (the old one is renamed out_old_<time>, never deleted).
  --check-watchdog  self-test of the watchdog checks (files, compile, helpers on a fake pid file); no Colab.
  --stage-root DIR  use DIR instead of <repo>/_hires_stage (scratch test runs). A book name that is not under 02-mv/ is then
                    a scratch book: DIR/<book>/in/*.png (+ optional manifest.json) are used as is, S8 verify reports NOT_CONFIGURED.
  --resume NAME     rescue: the VM NAME of an earlier run was KEPT (its outputs were not verified locally). Skip start/install,
                    download /content/deliver/<book>_main with size-scaled timeouts, verify, stop, finalize. Repeat the same books/args.

GPU: always Colab T4 (`--gpu T4` is passed explicitly; the VM must report Tesla T4 right after start or the run aborts + stops).

Flow: preflight (colab sessions/usage readable, session name free, no live/stale pid file) -> start T4 with retries -> assert
Tesla T4 -> check BOTH watchdogs (abort + stop if not) -> install (weights sha256 checked BEFORE loading) -> per book: upload, run
realesrgan_upscale.py (--x4only | --x2only), wait UPSCALE_DONE, copy outputs to /content/deliver (so colab_l4's own stop guard
protects them), size-scaled verified download + size check ->
  * all books verified: stop the VM and confirm it (STOP CONFIRMED / STOP NOT CONFIRMED, exit != 0 when not confirmed), THEN blend/finalize
    locally (the VM is not kept running during local work);
  * any book NOT verified locally: the VM is KEPT (short fuse via colab_l4 fuse), the exact rescue command is printed, exit 5.
Watchdog limits per run: vm_max = ceil(images*0.3 + 15 + transfer_MB/30) min (transfer = estimated upload + download volume),
vm heartbeat 25 min, local_max = vm_max + 5, local idle 20 min.
"""
import argparse, math, os, re, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import config  # noqa: E402

TOOLS = HERE.parent
L4 = TOOLS / "colab_l4.py"
SETUP = TOOLS / "colab_setup"
INSTALL_SH = SETUP / "realesrgan_install_check.sh"
UPSCALE_PY = SETUP / "realesrgan_upscale.py"
WATCHDOG_FILES = [TOOLS / "colab_l4.py", TOOLS / "colab_watchdog.py", TOOLS / "colab_vm_watchdog.py"]
SCALES = {"4x": 4, "2blend": 2}
SEC_PER_IMAGE_MIN = 0.3
BASE_MIN = 15
VM_HB_MIN = 25
LOCAL_IDLE_MIN = 20
GPU = "T4"                      # user requirement: Colab T4 only (colab_l4.py start would default to L4)
TRANSFER_MB_PER_MIN = 30        # conservative up+down rate used for the vm_max budget
FUSE_MIN = 20                   # kept-VM fuse: local watchdog stops it at the latest after this
SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
WAIT_FAIL = "Traceback|CUDA out of memory|UPSCALE_FAILED"     # NOT plain 'Error'/'FAILED' words of unrelated log lines
INJECT = None                   # test hook: 'after-start' | 'download'
SCRATCH = set()                 # books that are not under 02-mv (only with --stage-root)


class Abort(Exception):
    pass


def say(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- watchdog helpers (testable without Colab)
def limits(n_images, transfer_mb=0.0):
    vm = math.ceil(n_images * SEC_PER_IMAGE_MIN + BASE_MIN + transfer_mb / TRANSFER_MB_PER_MIN)
    return {"vm_max": vm, "vm_hb": VM_HB_MIN, "local_max": vm + 5, "local_idle": LOCAL_IDLE_MIN}


def est_transfer_mb(mans, modes, probe):
    """Rough up+down volume: input PNGs up (~1.3 B/px), lossless webp down (~0.8 B/px of output; probe: x4+x2 PNGs ~3 B/px)."""
    tot = 0.0
    for b, m in mans.items():
        px = sum(v["size"][0] * v["size"][1] for v in m.values())
        s = SCALES[modes[b]]
        tot += px * 1.3 + (px * (16 + 4) * 3.0 if probe else px * s * s * 0.8)
    return tot / 1e6


def pid_file_for(name):
    return TOOLS / f".colab_watchdog_{name}.pid"


def ps(cmd, timeout=40):
    """Run a PowerShell one-liner (Windows). Used instead of tasklist/wmic: no MSYS path mangling, gives command lines."""
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                       timeout=timeout, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def pid_state(pid):
    """True alive / False gone / None unknown (tasklist itself failed)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, timeout=40,
                               stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if r.returncode != 0:
            return None
        return f'"{pid}"' in r.stdout.decode("utf-8", "replace")
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def pid_alive(pid):
    """True if a process with this pid exists (unknown counts as not alive here; use pid_state where it matters)."""
    return pid_state(pid) is True


def pid_cmdline(pid):
    try:
        pid = int(pid)
        if os.name == "nt":
            rc, out = ps(f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine")
            return out.strip() if rc == 0 else None
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None


def watchdog_identity(pid, name):
    """'yes' = live process whose command line is colab_watchdog.py -s <name>; 'no' = gone or some other process;
    'unknown' = the process exists but its command line could not be read."""
    st = pid_state(pid)
    if st is False:
        return "no"
    cl = pid_cmdline(pid)
    if cl is None:
        return "unknown" if st else "no"
    if "colab_watchdog" in cl and re.search(rf'(?<![\w-])-s\s+"?{re.escape(name)}(?![\w.-])', cl):
        return "yes"
    return "no"


def own_processes(name):
    """colab-related processes whose command line has `-s <name>` (except this process). None if it cannot be listed."""
    if os.name != "nt":
        return []
    try:
        rc, out = ps("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*" + name + "*' } | "
                     "ForEach-Object { \"$($_.ProcessId)|$($_.Name)|$($_.CommandLine)\" }", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if rc != 0:
        return None
    found = []
    for line in out.splitlines():
        parts = line.split("|", 2)
        if len(parts) != 3 or not parts[0].strip().isdigit():
            continue
        pid, pname, cl = int(parts[0]), parts[1], parts[2]
        if pid == os.getpid() or pname.lower().startswith("powershell"):
            continue
        if "colab" in cl.lower() and re.search(rf'(?<![\w-])-s\s+"?{re.escape(name)}(?![\w.-])', cl):
            found.append((pid, pname, cl[:120]))
    return found


def parse_gpu(out):
    """GPU name from the nvidia-smi line colab_l4 start prints ('Tesla T4, 15360 MiB, 550.54')."""
    m = re.search(r"^\s*([^,\n]+?),\s*\d+\s*MiB", out or "", re.M)
    return m.group(1).strip() if m else None


def is_t4(name):
    return bool(name) and re.search(r"\bT4\b", name) is not None


def parse_start(out):
    """What `colab_l4.py start` printed -> dict(ok, vmwd, local_pid)."""
    m = re.search(r"LOCAL WATCHDOG pid=(\d+)", out)
    return {"ok": "START_OK" in out and "START_FAILED" not in out,
            "vmwd": "VMWD THREAD_STARTED" in out or "VMWD ALREADY_RUNNING" in out,
            "local_pid": int(m.group(1)) if m else None}


def local_watchdog_problems(name, printed_pid):
    """Local half of the check: printed pid, pid file present and equal, process alive."""
    bad = []
    if printed_pid is None:
        bad.append("start output has no 'LOCAL WATCHDOG pid='")
    f = pid_file_for(name)
    if not f.exists():
        bad.append(f"pid file {f.name} missing")
        return bad
    filed = f.read_text().strip()
    if printed_pid is not None and filed != str(printed_pid):
        bad.append(f"pid file says {filed}, start printed {printed_pid}")
    if not pid_alive(filed):
        bad.append(f"local watchdog pid {filed} is not a live process")
    return bad


def gone_problems(name, session_listing):
    """After stop: local watchdog pid gone, pid file removed, session absent from `colab sessions`."""
    bad = []
    f = pid_file_for(name)
    if f.exists():
        pid = f.read_text().strip()
        bad.append(f"pid file {f.name} still exists (pid {pid}, alive={pid_alive(pid)})")
    if session_has(session_listing, name):
        bad.append(f"session {name} still listed by `colab sessions`")
    return bad


def session_has(listing, name):
    return re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w.-])", listing or "") is not None


# ---------------------------------------------------------------- colab plumbing
def run(cmd, timeout=None):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}, stdin=subprocess.DEVNULL)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def colab_cli(*args, timeout=120):
    exe = shutil.which("colab")
    if not exe:
        raise Abort("`colab` CLI not found in PATH")
    return run([exe, *args], timeout=timeout)


def l4(session, *args, timeout=900, check=True, quiet=False):
    rc, out = run([sys.executable, "-X", "utf8", str(L4), *args, "-s", session], timeout=timeout)
    if not quiet:
        say(out.rstrip()[-1500:])
    if check and rc != 0:
        raise Abort(f"colab_l4 {args[0]} failed (rc={rc}): {out.strip()[-300:]}")
    if check and args[0] == "put" and "PUT OK" not in out:          # colab_l4 put prints PUT FAILED but exits 0
        raise Abort(f"colab_l4 put failed: {out.strip()[-300:]}")
    return out


def usage():
    rc, out = colab_cli("usage", timeout=90)
    m = re.search(r"balance:\s*([\d.]+)", out)
    if rc != 0 or not m:
        return None, out.strip()[-200:]
    return float(m.group(1)), out


def sessions():
    rc, out = colab_cli("sessions", timeout=90)
    if rc != 0 and "No active sessions" not in out:
        return None
    return out


def local_log_problems(name, pid, wait_s=20):
    """The local watchdog writes '[<name> pid=<pid>] start ...' to tools/.colab_watchdog.log when its loop begins."""
    f = TOOLS / ".colab_watchdog.log"
    pat = re.compile(rf"\[{re.escape(name)} pid={pid}\] start ")
    t0 = time.time()
    while True:
        try:
            if pat.search(f.read_text(encoding="utf-8", errors="replace")[-20000:]):
                return []
        except OSError:
            pass
        if time.time() - t0 > wait_s:
            return [f"{f.name} has no start line for [{name} pid={pid}] after {wait_s}s (watchdog loop not running?)"]
        time.sleep(2)


VM_CHECK = '''
import os, time, threading
t = [x for x in threading.enumerate() if x.name == 'colab_vm_watchdog']
print('WDT_ALIVE', bool(t) and t[0].is_alive())
hb = '/content/.heartbeat'
print('HB_AGE', round(time.time() - os.path.getmtime(hb), 1) if os.path.exists(hb) else -1)
try:
    L = open('/content/watchdog.log').read().splitlines()
except Exception:
    L = []
print('WDLOG_START', sum('start pid' in l for l in L))
print('WDLOG_SAMEPID', any(('start pid=%d ' % os.getpid()) in l for l in L))
print('WDLOG_SHUTDOWN', sum('SHUTDOWN' in l for l in L))
print('WDLOG_LAST', L[-1] if L else '')
'''


def check_vm_watchdog(session):
    """VM watchdog: kernel thread alive, /content/watchdog.log has the 'start pid=<kernel pid>' line, no SHUTDOWN line, heartbeat file
    exists and is recent. Read WITHOUT touching the heartbeat (plain `colab exec`, not vm_sh). Limitation (documented): the
    heartbeat is refreshed by every colab_l4 call, so 'recent' proves the file exists, not that the watchdog thread would fire."""
    sys.path.insert(0, str(TOOLS))
    import colab_l4
    out = colab_l4.colab(["exec", "-s", session, "--timeout", "60"], inp=VM_CHECK, timeout=90, timeout_retries=1)
    g = lambda k: (re.search(rf"^{k} (.*)$", out, re.M) or [None, None])[1]   # noqa: E731
    probs = []
    if g("WDT_ALIVE") != "True":
        probs.append(f"VM watchdog thread not alive ({out.strip()[-120:]!r})")
    if g("WDLOG_SAMEPID") != "True":
        probs.append("/content/watchdog.log has no 'start pid=<kernel pid>' line (watchdog loop never started in this kernel)")
    if (g("WDLOG_SHUTDOWN") or "0") != "0":
        probs.append("/content/watchdog.log already has a SHUTDOWN line")
    try:
        age = float(g("HB_AGE"))
        if age < 0 or age > 600:
            probs.append(f"/content/.heartbeat missing or stale (age {age}s)")
    except (TypeError, ValueError):
        probs.append("cannot read /content/.heartbeat age")
    return probs


# ---------------------------------------------------------------- stage inputs
def book_cfg(book):
    return config.BOOK_UPSCALE.get(book, {})


def load_timeline(book):
    import json
    p = config.MV_DIR / book / book_cfg(book).get("timeline", config.timeline_name(book))
    if not p.exists():
        raise Abort(f"{p} missing")
    return json.loads(p.read_text(encoding="utf-8")), p


def page_path(book, tl, nn):
    cfg = book_cfg(book)
    if cfg.get("source_dir"):
        p = Path(cfg["source_dir"]) / cfg["source_pattern"].format(nn=f"{int(nn):02d}")
    else:
        p = config.ROOT / tl["pages_dir"] / config.PAGE_PATTERN.format(int(nn))
    if not p.exists():
        raise Abort(f"page image missing: {p}")
    return p


def wanted_keys(tl):
    return sorted({k for _, k in tl["shots"]})


def build_inputs(book, dest, only=None):
    """Write crops (PNG) into dest and return the manifest dict. Same logic as the existing stage: unique shot keys,
    key -> page = digits of the key, boxes scaled when the source page is not PAGE_W x PAGE_H, plus cover.png when book_cover."""
    from PIL import Image
    tl, _ = load_timeline(book)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    man = {}
    items = [(k, re.search(r"\d+", k).group(0), tl["crops"].get(k)) for k in wanted_keys(tl)]
    for k, nn, box in items:
        if box is None:
            raise Abort(f"timeline has no crop for shot key {k}")
    bc = tl.get("book_cover")
    if bc:
        items.append(("cover", re.search(r"\d+", str(bc["page"])).group(0), None))
    for k, nn, box in items:
        if only is not None and k not in only:
            continue
        with Image.open(page_path(book, tl, nn)) as im:
            im = im.convert("RGB")
            if box is None:
                crop, b = im, None
            else:
                sx, sy = (im.width / config.PAGE_W, im.height / config.PAGE_H) if book_cfg(book).get("box_scale", True) else (1.0, 1.0)
                b = [round(box[0] * sx), round(box[1] * sy), round(box[2] * sx), round(box[3] * sy)]
                b = [max(0, b[0]), max(0, b[1]), min(im.width, b[2]), min(im.height, b[3])]
                crop = im.crop(b)
            crop.save(dest / f"{k}.png")
            man[k] = {"page": nn, "box": b, "size": list(crop.size)}
    return man


def prepare_inputs(book, dry, force):
    """Build in/ + manifest.json. An existing non-empty in/ is never overwritten: a fresh build in a temp dir must match it.
    dry=True never writes, renames or deletes anything (everything is compared/built in a temp dir)."""
    from PIL import Image, ImageChops
    import json
    st = config.HIRES_STAGE / book
    ind = st / "in"
    if book in SCRATCH:                      # scratch book (--stage-root): in/ is the input, there is no timeline to rebuild from
        mf = st / "manifest.json"
        if mf.exists():
            man = json.loads(mf.read_text(encoding="utf-8"))
        else:
            man = {}
            for p in sorted(ind.glob("*.png")):
                with Image.open(p) as im:
                    man[p.stem] = {"page": "00", "box": None, "size": list(im.size)}
            if not dry:
                mf.write_text(json.dumps(man, indent=1), encoding="utf-8")
        say(f"  scratch book: {len(man)} inputs used as is from {ind}")
        return man
    if ind.is_dir() and any(ind.iterdir()):
        with tempfile.TemporaryDirectory() as t:
            man = build_inputs(book, t)
            diff = []
            for k in man:
                old = next(iter(sorted(ind.glob(k + ".*"))), None)
                if old is None:
                    diff.append(f"{k}: not in in/")
                    continue
                with Image.open(old) as a, Image.open(Path(t) / f"{k}.png") as b:
                    a, b = a.convert("RGB"), b.convert("RGB")
                    if a.size != b.size or ImageChops.difference(a, b).getbbox() is not None:
                        diff.append(f"{k}: pixels/size differ ({a.size} vs {b.size})")
            extra = sorted(p.stem for p in ind.iterdir() if p.stem not in man)
            diff += [f"{e}: in/ file not wanted by timeline" for e in extra]
        if diff and not force:
            raise Abort(f"existing {ind} differs from a fresh build ({len(diff)}): {diff[:4]}; pass --force to rebuild "
                        "(old in/ is renamed, not deleted)")
        if not diff:
            say(f"  in/: existing {len(man)} inputs identical to a fresh build from the timeline")
            if (st / "manifest.json").exists():
                return json.loads((st / "manifest.json").read_text(encoding="utf-8"))
            if not dry:
                (st / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
            return man
        if dry:
            say(f"  DRY RUN: in/ differs from a fresh build ({len(diff)}); with --force it would be renamed and rebuilt (not now)")
            return man
        archive(ind)
    if dry:
        with tempfile.TemporaryDirectory() as t:
            man = build_inputs(book, t)
        say(f"  DRY RUN: would build {len(man)} inputs -> {ind} (nothing written)")
        return man
    man = build_inputs(book, ind)
    st.mkdir(parents=True, exist_ok=True)
    if (st / "manifest.json").exists():
        archive(st / "manifest.json")
    (st / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    say(f"  built {len(man)} inputs -> {ind}")
    return man


def archive(p):
    p = Path(p)
    new = p.with_name(f"{p.stem}_old_{time.strftime('%Y%m%d_%H%M%S')}{p.suffix}")
    p.rename(new)
    say(f"  renamed {p.name} -> {new.name}")


def is_nonempty(d):
    return Path(d).is_dir() and any(Path(d).iterdir())


# ---------------------------------------------------------------- image checks / blend
def check_sizes(src_dir, out_dir, keys, scale, label):
    from PIL import Image
    bad = []
    for k in keys:
        src = next(iter(sorted(Path(src_dir).glob(k + ".*"))), None)
        dst = Path(out_dir) / f"{k}.webp"
        if src is None or not dst.exists() or dst.stat().st_size == 0:
            bad.append(f"{k}: missing/empty")
            continue
        with Image.open(src) as a, Image.open(dst) as b:
            b.load()
            if b.size != (a.width * scale, a.height * scale):
                bad.append(f"{k}: {b.size} != {a.width}x{a.height}*{scale}")
    if bad:
        raise Abort(f"{label} verification failed ({len(bad)}): {bad[:5]}")
    say(f"  {label}: {len(keys)} files, sizes = input*{scale}")


def blend_one(in_png, model_x2_webp, out_webp):
    """50/50 of bicubic 2x of the original crop and the model's 2x (keeps crayon grain)."""
    import numpy as np
    from PIL import Image
    with Image.open(in_png) as a, Image.open(model_x2_webp) as m:
        a = a.convert("RGB")
        bic = np.asarray(a.resize((a.width * 2, a.height * 2), Image.BICUBIC), dtype=np.float32)
        mod = np.asarray(m.convert("RGB"), dtype=np.float32)
        if bic.shape != mod.shape:
            raise Abort(f"blend shape mismatch {bic.shape} vs {mod.shape}")
        Image.fromarray(np.clip((bic + mod) / 2 + 0.5, 0, 255).astype("uint8")).save(out_webp, lossless=True, quality=100, method=3)


def make_probe_sheet(pdir, keys):
    from PIL import Image, ImageDraw
    import numpy as np
    rows = []
    for k in keys:
        a = Image.open(pdir / "in" / f"{k}.png").convert("RGB")
        m4 = Image.open(pdir / "model" / f"{k}_x4.png").convert("RGB")
        m2 = Image.open(pdir / "model" / f"{k}_x2.png").convert("RGB")
        bic4 = a.resize(m4.size, Image.BICUBIC)
        bic2 = a.resize(m2.size, Image.BICUBIC)
        bl2 = Image.fromarray(((np.asarray(bic2, dtype=np.float32) + np.asarray(m2, dtype=np.float32)) / 2 + 0.5).astype("uint8"))
        bl4 = bl2.resize(m4.size, Image.BICUBIC)
        w, h = m4.size
        cw, ch = min(w, 560), min(h, 560)
        box = ((w - cw) // 2, (h - ch) // 2, (w - cw) // 2 + cw, (h - ch) // 2 + ch)   # same centre region, native 4x pixels
        panels = [("bicubic 4x", bic4), ("2x BLEND (shown 4x)", bl4), ("model 4x", m4)]
        row = Image.new("RGB", (3 * cw + 20, ch + 24), "white")
        d = ImageDraw.Draw(row)
        for i, (t, im) in enumerate(panels):
            row.paste(im.crop(box), (i * (cw + 10), 24))
            d.text((i * (cw + 10) + 4, 4), f"{k}: {t}", fill="black")
        rows.append(row)
    sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height + 6 for r in rows)), "white")
    y = 0
    for r in rows:
        sheet.paste(r, (0, y)); y += r.height + 6
    out = pdir / "sheet.png"
    sheet.save(out)
    return out


def pick_probe_keys(man):
    ks = sorted((k for k in man if k != "cover"), key=lambda k: man[k]["size"][0] * man[k]["size"][1])
    return sorted({ks[0], ks[len(ks) // 2], ks[-1]})


# ---------------------------------------------------------------- the run
def start_with_retries(session, lim, tries=3):
    last = ""
    for i in range(1, tries + 1):
        say(f"start attempt {i}/{tries} session={session} gpu={GPU}")
        rc, out = run([sys.executable, "-X", "utf8", str(L4), "start", "-s", session, "--gpu", GPU,
                       "--vm-max-min", str(lim["vm_max"]), "--vm-hb-min", str(lim["vm_hb"]),
                       "--local-max-min", str(lim["local_max"]), "--local-idle-min", str(lim["local_idle"]),
                       "--no-hf"], timeout=900)
        say(out.rstrip()[-1500:])
        p = parse_start(out)
        p["gpu"] = parse_gpu(out)
        last = out
        if p["ok"]:
            return p, out
        # The name was free at preflight, so a session of that name can only be the half-started VM of THIS attempt.
        # Re-list first: only stop it when it is really there (never blind-force-stop a name).
        ls = sessions()
        if ls is not None and session_has(ls, session):
            say("  start failed (no GPU / no VM) but the session exists: stopping it (name was free at preflight) before retry")
            try:
                l4(session, "stop", "--force", check=False, quiet=True, timeout=300)
            except Exception as e:  # noqa: BLE001
                say(f"  stop before retry failed: {type(e).__name__}: {e}")
        else:
            say("  start failed and no such session is listed: nothing to stop")
        if i < tries:
            time.sleep(20)
    raise Abort(f"start failed {tries} times: {last.strip()[-200:]}")


def wait(session, log, marker, minutes, fail=WAIT_FAIL):
    rc, out = run([sys.executable, "-X", "utf8", str(L4), "wait", "-s", session, log, marker,
                   "--timeout-min", str(minutes), "--fail", fail], timeout=minutes * 60 + 300)
    say(out.rstrip()[-600:])
    if rc != 0 or f"WAIT OK ({marker})" not in out:
        raise Abort(f"wait for {marker} in {log} failed")


def getdir_safe(session, remote, dst, label):
    """Tar a VM folder and download that one file with a timeout scaled by its size (colab_l4.download_verified defaults to 90 s
    per attempt, too short for 100-300 MB). sha256 is the VM-side hash; extraction is counted. Raises Abort, never SystemExit."""
    import tarfile
    sys.path.insert(0, str(TOOLS))
    import colab_l4
    dst = Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    cmd = (f"cd {remote} && tar czf /content/_getdir.tgz . && echo NFILES $(find . -type f | wc -l) && "
           "echo SIZE $(stat -c %s /content/_getdir.tgz) && echo SHA $(sha256sum /content/_getdir.tgz | cut -d' ' -f1)")
    r = colab_l4.vm_sh(session, cmd, timeout=900)
    nf = re.search(r"NFILES (\d+)", r)
    sz = re.search(r"SIZE (\d+)", r)
    sha = re.search(r"SHA ([0-9a-f]{64})", r)
    if not (nf and sz and sha):
        raise Abort(f"{label}: tar on the VM failed: {r.strip()[-300:]}")
    mb = int(sz.group(1)) / 1e6
    tmo = int(min(3600, max(120, mb * 2.5 + 90)))
    say(f"  {label}: {nf.group(1)} files, {mb:.1f} MB tar, download timeout {tmo}s x3")
    tgz = dst / "_getdir.tgz"
    if INJECT == "download":
        raise Abort("injected download failure (--inject-fail download)")
    try:
        colab_l4.download_verified(session, "/content/_getdir.tgz", tgz, expected_sha=sha.group(1), timeout=tmo, tries=3)
    except SystemExit as e:
        raise Abort(f"{label}: download failed: {e}")
    with tarfile.open(tgz) as t:
        t.extractall(dst, filter="data")
    tgz.unlink()
    got = sum(1 for p in dst.rglob("*") if p.is_file())
    if got < int(nf.group(1)):
        raise Abort(f"{label}: extracted {got} files, VM had {nf.group(1)}")
    say(f"  {label}: downloaded + sha256 verified + extracted ({got} files)")


def remote_book(session, book, man, mode, probe, wait_min, st, resume=False):
    """Upload, run, wait, protect (copy to /content/deliver), download + verify one book (or the probe set).
    st['at_risk'][book] is set from the moment outputs exist on the VM until they are verified locally."""
    base = config.HIRES_STAGE / book / ("probe" if probe else "")
    ind = base / "in"
    flag = "" if probe else (" --x4only" if mode == "4x" else " --x2only")
    tag = "probe" if probe else "main"
    deliver = f"/content/deliver/{book}_{tag}"
    n_in = len(list(ind.glob("*.png")))
    if not resume:
        l4(session, "putdir", str(ind), f"/content/in/{book}_{tag}", timeout=1800)
        log = f"/content/up_{book}_{tag}.log"
        l4(session, "bg", f"python3 /content/realesrgan_upscale.py /content/in/{book}_{tag} /content/out/{book}_{tag}{flag}", log, timeout=300)
        wait(session, log, "UPSCALE_DONE", minutes=wait_min)
        # colab_l4 stop refuses while /content/deliver holds files newer than the last verified download: copy (not link) there.
        r = l4(session, "sh", f"rm -rf {deliver}; mkdir -p /content/deliver && cp -r /content/out/{book}_{tag} {deliver} "
                              f"&& echo COPIED $(find {deliver} -type f | wc -l)", timeout=600, quiet=True)
        want = n_in * (2 if probe else 1)
        m = re.search(r"COPIED (\d+)", r)
        if not m or int(m.group(1)) < want:
            raise Abort(f"outputs on the VM incomplete: {m.group(1) if m else r.strip()[-150:]} files, expected {want}")
    st["at_risk"][book] = deliver
    dl = base / ("model" if probe else "_dl")
    if dl.exists():
        shutil.rmtree(dl)
    getdir_safe(session, deliver, dl, f"{book} download")
    if not probe:
        keys = [p.stem for p in ind.glob("*.png")]
        check_sizes(ind, dl, keys, SCALES[mode], "model output (download)")
    st["at_risk"].pop(book, None)
    return dl


def finalize(book, dl, mode):
    st = config.HIRES_STAGE / book
    ind = st / "in"
    keys = [p.stem for p in ind.glob("*.png")]
    out = st / "out"
    new = st / "out_new"
    check_sizes(ind, dl, keys, SCALES[mode], "model output (download)")
    if new.exists():
        archive(new)
    new.mkdir()
    if mode == "4x":
        for p in dl.glob("*.webp"):
            shutil.move(str(p), new / p.name)
    else:
        mx = st / "out_model_x2"
        if is_nonempty(mx):
            archive(mx)
        mx.mkdir(exist_ok=True)
        for p in dl.glob("*.webp"):
            shutil.move(str(p), mx / p.name)
        for k in keys:
            blend_one(ind / f"{k}.png", mx / f"{k}.webp", new / f"{k}.webp")
    shutil.rmtree(dl, ignore_errors=True)
    check_sizes(ind, new, keys, SCALES[mode], "final out/ (before swap)")
    if is_nonempty(out):
        archive(out)
    elif out.exists():
        out.rmdir()
    new.rename(out)
    if book in SCRATCH:
        say(f"  {book}: scratch book, S8 verify skipped (S8-style size check above)")
        return
    import verify
    ok, res = verify.run("S8", config.MV_DIR / book)
    errs = [r for r in res if r[0] == "ERROR"]
    for lv, c, m in res:
        say(f"  {lv} {c}: {m}")
    if errs:
        raise Abort(f"S8 verify reports {len(errs)} ERROR(s) for {book}")


# ---------------------------------------------------------------- stop (every step isolated, final verdict always printed)
def stop_and_confirm(session, started_pid):
    """Stop the VM and confirm. Each step is wrapped so one failure never skips the rest. Always prints exactly one final line
    'STOP CONFIRMED' or '!!! STOP NOT CONFIRMED'; returns True only when confirmed."""
    problems = []
    old_sig = None
    try:
        old_sig = signal.signal(signal.SIGINT, signal.SIG_IGN)       # a second Ctrl-C must not abort the stop
    except (ValueError, OSError):
        pass

    def step(label, fn):
        try:
            return fn()
        except BaseException as e:  # noqa: BLE001 - includes TimeoutExpired / Abort / SystemExit
            say(f"  stop step '{label}' failed: {type(e).__name__}: {str(e)[:150]}")
            return None

    def l4_stop():
        rc, out = run([sys.executable, "-X", "utf8", str(L4), "stop", "-s", session, "--force"], timeout=300)
        say("  colab_l4 stop: " + out.strip()[-160:].replace("\n", " | "))

    def colab_stop():
        rc, out = colab_cli("stop", "-s", session, timeout=120)
        say(f"  colab stop rc={rc}: " + out.strip()[-120:].replace("\n", " | "))

    ls = None
    for i in range(3):
        step("colab_l4 stop --force", l4_stop)
        step("colab stop", colab_stop)
        time.sleep(3)
        ls = step("colab sessions", sessions)
        if ls is not None and not session_has(ls, session):
            break

    def kill_pidfile():
        pf = pid_file_for(session)
        if not pf.exists():
            return
        pid = pf.read_text().strip()
        who = watchdog_identity(pid, session) if pid.isdigit() else "no"
        if who == "yes":
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True, timeout=60)
            else:
                subprocess.run(["kill", pid], capture_output=True, timeout=60)
            say(f"  killed leftover local watchdog pid {pid}")
        elif who == "unknown":
            problems.append(f"pid {pid} in {pf.name} is alive but its command line is unreadable: not killed, check by hand")
            return
        elif pid.isdigit() and pid_state(pid):
            say(f"  pid file {pf.name} was stale: pid {pid} is a different process (not killed)")
        pf.unlink(missing_ok=True)

    step("pid-file kill", kill_pidfile)
    ls = step("colab sessions (final)", sessions)
    try:
        problems += gone_problems(session, ls if ls is not None else "")
    except Exception as e:  # noqa: BLE001
        problems.append(f"gone check crashed: {e}")
    if ls is None:
        problems.append("`colab sessions` unreadable: cannot confirm the session is gone")
    if started_pid:
        who = step("own-pid check", lambda: watchdog_identity(started_pid, session))
        if who in ("yes", "unknown"):
            problems.append(f"local watchdog pid {started_pid} is still alive ({who})")
    procs = None
    for _ in range(3):
        procs = step("own-process check", lambda: own_processes(session))
        if not procs:
            break
        time.sleep(3)
    if procs:
        problems.append("processes with own '-s " + session + "' still running: " + "; ".join(f"{p[0]} {p[1]}" for p in procs))
    elif procs is None:
        problems.append("process list unreadable: own-process check not possible")
    if old_sig is not None:
        try:
            signal.signal(signal.SIGINT, old_sig)
        except (ValueError, OSError):
            pass
    if problems:
        say("!!! STOP NOT CONFIRMED: " + "; ".join(problems))
        say(f"!!! run by hand: colab stop -s {session}   then   colab sessions   (the two watchdogs are the only remaining fallback)")
    else:
        say(f"STOP CONFIRMED: session {session} gone, local watchdog pid {started_pid} gone, pid file removed, no own process left")
    return not problems


def keep_vm(a, session, st):
    """Outputs exist on the VM but are not verified locally: do NOT stop. Short fuse, then print the exact rescue command."""
    books = " ".join(a.books)
    try:
        out = l4(session, "fuse", "--min", str(FUSE_MIN), check=False, quiet=True, timeout=120)
        m = re.search(r"LOCAL WATCHDOG pid=(\d+)", out)
        if m:
            st["pid"] = int(m.group(1))
        say(f"VM KEPT with a short fuse: local watchdog stops it within {FUSE_MIN} min ({out.strip()[-120:]!r})")
    except BaseException as e:  # noqa: BLE001
        say(f"fuse failed ({type(e).__name__}: {e}); the original watchdogs still apply")
    extra = (" --probe" if a.probe else "") + (f" --scale {a.scale}" if a.scale != "auto" else "") + \
            (f" --stage-root {config.HIRES_STAGE}" if a.stage_root else "") + (" --force" if a.force else "")
    say("!!! VM KEPT: outputs NOT verified locally for: " + ", ".join(sorted(st["at_risk"])) + " (stopping now would destroy the only copy)")
    say(f"!!! RESCUE NOW (download size-scaled, verify, stop, finalize):\n"
        f"    python -X utf8 tools/pipeline/upscale_book.py {books}{extra} --resume {session}")
    for b, d in st["at_risk"].items():
        say(f"!!! or by hand: python -X utf8 tools/colab_l4.py getdir -s {session} {d} <local dir>   (90 s limit!), "
            f"then python -X utf8 tools/colab_l4.py stop -s {session}")
    say(f"!!! if you give up on the outputs: colab stop -s {session}   then   colab sessions")


def plan_text(book, mode, n, session):
    st = config.HIRES_STAGE / book
    return (f"{book}: mode {mode} ({SCALES[mode]}x), {n} inputs, "
            f"out/ {'NON-EMPTY' if is_nonempty(st / 'out') else 'empty/absent'}, session {session}")


def self_test():
    ok = True

    def t(name, cond):
        nonlocal ok
        ok &= bool(cond)
        say(f"  {'PASS' if cond else 'FAIL'} {name}")
    for f in WATCHDOG_FILES + [INSTALL_SH, UPSCALE_PY, Path(__file__)]:
        t(f"exists {f.name}", f.exists())
    for f in WATCHDOG_FILES + [UPSCALE_PY, Path(__file__)]:
        try:
            compile(f.read_text(encoding="utf-8"), str(f), "exec")
            t(f"compiles {f.name}", True)
        except SyntaxError as e:
            t(f"compiles {f.name}: {e}", False)
    txt = (TOOLS / "colab_vm_watchdog.py").read_text(encoding="utf-8")
    t("vm watchdog has start_thread + THREAD_STARTED", "def start_thread" in txt and "THREAD_STARTED" in txt)
    txt = L4.read_text(encoding="utf-8")
    t("colab_l4 prints 'VMWD' and 'LOCAL WATCHDOG pid='", "VMWD" in txt and "LOCAL WATCHDOG pid=" in txt)
    t("pid file name matches colab_l4.pid_file", ".colab_watchdog_{name}.pid" in txt)
    t("colab_l4 has download_verified(timeout=...) and fuse", "def download_verified" in txt and "timeout=90" in txt and "def cmd_fuse" in txt)
    t("GPU constant is T4", GPU == "T4")
    t("parse_gpu T4", is_t4(parse_gpu("Tesla T4, 15360 MiB, 550.54\nPython 3.12")))
    t("parse_gpu L4 rejected", not is_t4(parse_gpu("NVIDIA L4, 23034 MiB, 550.54")))
    t("parse_gpu none", parse_gpu("nothing") is None and not is_t4(None))
    t("WAIT_FAIL ignores plain 'Error' words", not re.search(WAIT_FAIL, "warning: Error diffusion off; FAILED to load cache (ignored)")
      and re.search(WAIT_FAIL, "Traceback (most recent call last):") and re.search(WAIT_FAIL, "torch.OutOfMemoryError: CUDA out of memory"))
    t("session name regex", SESSION_RE.match("uptest-c") and not SESSION_RE.match("a b") and not SESSION_RE.match("x" * 40))
    name = f"selftest{os.getpid()}"
    f = pid_file_for(name)
    try:
        t("limits(114) = vm 50 / local 55", limits(114)["vm_max"] == 50 and limits(114)["local_max"] == 55)
        t("limits include transfer volume (114 images, 300 MB -> 60)", limits(114, 300)["vm_max"] == 60)
        good = "Tesla T4, 15360 MiB, 550\nSTART_OK\nVMWD THREAD_STARTED\nLOCAL WATCHDOG pid=1234 max=55min"
        p = parse_start(good)
        t("parse_start good", p == {"ok": True, "vmwd": True, "local_pid": 1234})
        p = parse_start("START_FAILED: no GPU")
        t("parse_start failed", not p["ok"] and not p["vmwd"] and p["local_pid"] is None)
        t("pid_alive(self)", pid_alive(os.getpid()) and pid_state(os.getpid()) is True)
        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait()
        t("pid_alive(exited process) is False", not pid_alive(dead.pid))
        t("pid_alive(garbage) is False", not pid_alive("x") and not pid_alive(-3))
        t("pid_cmdline(self) readable and mentions python", "python" in (pid_cmdline(os.getpid()) or "").lower())
        t("watchdog_identity: this process is NOT a watchdog (stale-pid guard)", watchdog_identity(os.getpid(), name) == "no")
        t("watchdog_identity: dead pid -> no", watchdog_identity(dead.pid, name) == "no")
        t("own_processes lists nothing for a fresh name", own_processes(name) == [])
        f.write_text(str(os.getpid()))
        t("local check OK with live pid", local_watchdog_problems(name, os.getpid()) == [])
        t("local check flags printed/pid-file mismatch", local_watchdog_problems(name, 999999) != [])
        f.write_text(str(dead.pid))
        t("local check flags dead pid", any("not a live process" in x for x in local_watchdog_problems(name, dead.pid)))
        f.unlink()
        t("local check flags missing pid file", any("missing" in x for x in local_watchdog_problems(name, 1)))
        t("local check flags missing printed pid", any("no 'LOCAL" in x for x in local_watchdog_problems(name, None)))
        f.write_text(str(dead.pid))
        t("gone check flags leftover pid file", gone_problems(name, "") != [])
        f.unlink()
        t("gone check clean when file removed + not listed", gone_problems(name, "[other] x") == [])
        t("gone check flags listed session", gone_problems(name, f"[{name}] T4") != [])
        t("session_has respects whole-token match", not session_has("[up123456] T4", "up12345"))
        # stop_and_confirm survives every step failing (colab CLI missing / timeouts) and still prints a verdict + returns False
        global colab_cli, run, sessions
        o_cli, o_run, o_ses = colab_cli, run, sessions
        def boom(*x, **k):
            raise subprocess.TimeoutExpired("x", 1)
        colab_cli, run, sessions = boom, boom, boom
        try:
            lines = []
            o_say = globals()["say"]
            globals()["say"] = lambda *x: lines.append(" ".join(map(str, x)))
            try:
                res = stop_and_confirm(name, None)
            finally:
                globals()["say"] = o_say
        finally:
            colab_cli, run, sessions = o_cli, o_run, o_ses
        t("stop_and_confirm: all steps raising -> no exception, returns False, prints STOP NOT CONFIRMED",
          res is False and any("STOP NOT CONFIRMED" in x for x in lines))
    finally:
        f.unlink(missing_ok=True)
    say("SELFTEST " + ("OK" if ok else "FAILED"))
    return 0 if ok else 1


def main():
    global INJECT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("books", nargs="*")
    ap.add_argument("--scale", default="auto", choices=["4", "4x", "2blend", "auto"])
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--session")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--check-watchdog", action="store_true")
    ap.add_argument("--stage-root")
    ap.add_argument("--resume", metavar="NAME")
    ap.add_argument("--inject-fail", choices=["after-start", "download"], help=argparse.SUPPRESS)   # test hook
    a = ap.parse_args()
    INJECT = a.inject_fail
    if a.check_watchdog:
        return self_test()
    if not a.books:
        ap.error("give at least one book")
    for nm in (a.session, a.resume):
        if nm and not SESSION_RE.match(nm):
            ap.error(f"session name {nm!r} must match [A-Za-z0-9_-]{{1,32}} (it goes into a file name and a process filter)")
    if a.resume and (a.dry_run or a.session):
        ap.error("--resume NAME takes the session from NAME; not with --session / --dry-run")
    if a.stage_root:
        config.HIRES_STAGE = Path(a.stage_root).resolve()
    modes = {}
    for b in a.books:
        if not (config.MV_DIR / b).is_dir():
            if a.stage_root and is_nonempty(config.HIRES_STAGE / b / "in"):
                SCRATCH.add(b)
            else:
                ap.error(f"no such book dir 02-mv/{b} (a scratch book needs --stage-root DIR with DIR/{b}/in/*.png)")
        if a.scale == "auto":
            if b not in config.BOOK_UPSCALE and not a.probe:
                ap.error(f"{b} is not in config.BOOK_UPSCALE: run with --probe, show the sheet to the user, let the USER choose "
                         "4x or 2blend, then add it to the table (or pass --scale 4|2blend after the user chose)")
            modes[b] = config.BOOK_UPSCALE.get(b, {}).get("mode", "4x")
        else:
            modes[b] = "4x" if a.scale in ("4", "4x") else "2blend"
            cfgm = config.BOOK_UPSCALE.get(b, {}).get("mode")
            if cfgm and cfgm != modes[b]:
                ap.error(f"--scale {a.scale} contradicts config.BOOK_UPSCALE mode {cfgm} for {b}: S8 verify would fail after out/ "
                         "was replaced. Change the table first (the USER decides), or use --scale auto")

    say("== plan / inputs")
    mans, n_total = {}, 0
    try:
        n_total = plan_all(a, modes, mans)
    except Abort as e:
        raise SystemExit(f"ABORT (before any Colab call): {e}")
    return run_colab(a, modes, mans, n_total)


def plan_all(a, modes, mans):
    n_total = 0
    for b in a.books:
        if a.probe:
            with tempfile.TemporaryDirectory() as t:
                full = build_inputs(b, Path(t))
                keys = pick_probe_keys(full)
            pdir = config.HIRES_STAGE / b / "probe"
            if a.dry_run:
                mans[b] = {k: full[k] for k in keys}
                say(f"{b}: PROBE crops {keys} (smallest/median/largest crop) -> would write {pdir / 'in'} (dry run: nothing written)")
            else:
                if pdir.exists():
                    shutil.rmtree(pdir)
                mans[b] = build_inputs(b, pdir / "in", only=set(keys))
                say(f"{b}: PROBE crops {keys} (smallest/median/largest crop) -> {pdir / 'in'}")
            n_total += len(keys)
        else:
            st = config.HIRES_STAGE / b
            if is_nonempty(st / "out") and not a.force and not a.dry_run:
                raise SystemExit(f"REFUSED: {st / 'out'} is non-empty (use --force to replace; old out/ is renamed, not deleted)")
            mans[b] = prepare_inputs(b, a.dry_run, a.force)
            n_total += len(mans[b])
    return n_total


def run_colab(a, modes, mans, n_total):
    session = a.resume or a.session or ("up" + time.strftime("%m%d%H%M%S"))
    lim = limits(n_total, est_transfer_mb(mans, modes, a.probe))
    say(f"images {n_total}; watchdog limits: vm_max={lim['vm_max']} vm_hb={lim['vm_hb']} local_max={lim['local_max']} "
        f"local_idle={lim['local_idle']} (min, incl. transfer budget); session={session}; gpu={GPU}")
    for b in a.books:
        say("  " + plan_text(b, modes[b], len(mans[b]), session))
    if a.dry_run:
        say("DRY RUN: no Colab call, nothing uploaded, nothing written/renamed/deleted. Steps would be: preflight, start T4 (3 tries), "
            "assert Tesla T4, watchdog check, install, "
            + ("probe " if a.probe else "per book upload/run/copy to deliver/size-scaled download/verify, ")
            + "stop+confirm, then local blend + S8 verify.")
        return 0

    say("== preflight")
    for f in (L4, INSTALL_SH, UPSCALE_PY, *WATCHDOG_FILES):
        if not f.exists():
            raise SystemExit(f"missing {f}")
    ls = sessions()
    if ls is None:
        raise SystemExit("`colab sessions` unreadable: not starting")
    if a.resume:
        if not session_has(ls, session):
            raise SystemExit(f"--resume {session}: that session is not live any more (colab sessions); nothing to rescue")
    else:
        if session_has(ls, session):
            raise SystemExit(f"session name {session} is already live: choose another with --session")
        pf = pid_file_for(session)
        if pf.exists():
            pid = pf.read_text().strip()
            who = watchdog_identity(pid, session) if pid.isdigit() else "no"
            if who != "no":
                raise SystemExit(f"{pf.name} exists and pid {pid} looks like a live watchdog for this name: refusing to start")
            pf.unlink()
            say(f"  removed stale {pf.name} (pid {pid} is not a watchdog for {session}; colab_l4 would have taskkilled it blindly)")
    say("live sessions:\n" + (ls.strip() or "(none)"))
    u0, raw = usage()
    if u0 is None:
        raise SystemExit(f"`colab usage` unreadable: not starting ({raw})")
    say(f"units start: {u0}")

    st = {"at_risk": {}, "pid": None}
    started, rc, dls = False, 1, {}
    try:
        started = True
        wait_min = max(10, min(math.ceil(n_total * 0.4 + 8), lim["vm_max"] - 5))
        if a.resume:
            pf = pid_file_for(session)
            if pf.exists() and pf.read_text().strip().isdigit():
                st["pid"] = int(pf.read_text().strip())
            say(f"== resume {session}: rescue download only (no start, no install)")
        else:
            p, _ = start_with_retries(session, lim)
            st["pid"] = p["local_pid"]
            gpu = p.get("gpu")
            if not is_t4(gpu):
                raise Abort(f"VM reports GPU {gpu!r}, not Tesla T4: aborting and stopping (T4 only)")
            say(f"GPU check ok: {gpu}")
            if INJECT == "after-start":
                raise RuntimeError("injected failure after start (--inject-fail)")
            probs = []
            if not p["vmwd"]:
                probs.append("start output lacks 'VMWD THREAD_STARTED'")
            probs += local_watchdog_problems(session, p["local_pid"])
            if not probs:
                lw = watchdog_identity(p["local_pid"], session)
                if lw != "yes":
                    probs.append(f"pid {p['local_pid']} is not a colab_watchdog.py -s {session} process ({lw})")
            if not probs:
                probs += local_log_problems(session, p["local_pid"])
                probs += check_vm_watchdog(session)
            if probs:
                raise Abort("WATCHDOG CHECK FAILED, stopping the session: " + "; ".join(probs))
            say("watchdogs verified: VM thread alive + start line in watchdog.log, local pid is the watchdog + its log has a start line, "
                "pid file ok (heartbeat only shows the file exists/is recent: see s8-upscale.md)")

            say("== install")
            l4(session, "put", str(INSTALL_SH), "/content/realesrgan_install_check.sh", timeout=300)
            l4(session, "put", str(UPSCALE_PY), "/content/realesrgan_upscale.py", timeout=300)
            l4(session, "bg", f"bash /content/realesrgan_install_check.sh {config.UPSCALE_MODEL_SHA256}", "/content/install.log", timeout=300)
            wait(session, "/content/install.log", "REALESRGAN_LOAD_OK", 15, fail="Traceback|SHA256_MISMATCH")
            sha = l4(session, "sh", f"sha256sum /content/weights/{config.UPSCALE_MODEL}", quiet=True)
            if config.UPSCALE_MODEL_SHA256 not in sha:
                raise Abort(f"model sha256 mismatch: {sha.strip()[-120:]}")
            say("model sha256 ok (checked before loading, and again here)")

        for b in a.books:
            say(f"== {b} ({'probe' if a.probe else modes[b]})")
            dls[b] = remote_book(session, b, mans[b], modes[b], a.probe, wait_min, st, resume=bool(a.resume))
        rc = 0
    except Abort as e:
        say(f"ABORT: {e}")
    except BaseException as e:  # noqa: BLE001 - incl. KeyboardInterrupt: the VM must still be handled below
        say(f"CRASH {type(e).__name__}: {e}")
    confirmed, kept = True, False
    if started:
        if st["at_risk"]:
            kept = True
            try:
                keep_vm(a, session, st)
            except BaseException as e:  # noqa: BLE001
                say(f"keep_vm crashed: {type(e).__name__}: {e}")
        else:
            confirmed = stop_and_confirm(session, st["pid"])
    try:
        u1, _ = usage()
    except BaseException:  # noqa: BLE001
        u1 = None
    say(f"units: {u0} -> {u1} (used {round(u0 - u1, 2)})" if u1 is not None else f"units start {u0}; end unreadable")
    if kept:
        return 5
    # local work only after the VM is released
    if rc == 0:
        for b in a.books:
            try:
                if a.probe:
                    sheet = make_probe_sheet(config.HIRES_STAGE / b / "probe", sorted(mans[b]))
                    say(f"PROBE SHEET: {sheet}  (show to the user; the user chooses 4x or 2blend)")
                else:
                    finalize(b, dls[b], modes[b])
                    say(f"BOOK_UPSCALE_OK {b}")
            except Abort as e:
                say(f"ABORT (local, VM already stopped): {e}")
                rc = 1
            except Exception as e:  # noqa: BLE001
                say(f"CRASH (local, VM already stopped) {type(e).__name__}: {e}")
                rc = 1
    if not confirmed:
        rc = rc or 4
        say("EXIT: STOP NOT CONFIRMED -> exit code 4 (or the failure code)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
