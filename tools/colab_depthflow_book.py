#!/usr/bin/env python3
"""One command: DepthFlow clips for a whole book on a Colab L4 (GPU/EGL, ssaa 2.0), with every safety net.

  python -X utf8 tools/colab_depthflow_book.py IMAGES_DIR --dur 5 [--height 480]   # generic: every image in the folder -> IMAGES_DIR/depth/shot_NN.mp4 (+ index.txt)
  python -X utf8 tools/colab_depthflow_book.py 02-mv/<book>/timeline.json [--height 480] [--fps 60] [--ssaa 2.0]
         [--strength 1.0] [--only 0,3,5] [--redo] [-s SESSION] [--gpu T4] [--outdir DIR]
         python -X utf8 tools/colab_depthflow_book.py --preflight-only
         python -X utf8 tools/colab_depthflow_book.py --download-only -s SESSION [--outdir DIR]

Flow: PRE-FLIGHT (0 units, ~1 s: syntax + the real VM driver with stubs + the real download code on a fake VM; abort if it fails)
-> crop/resize every shot locally -> start a GPU (T4 default, L4 fallback; retries; tight watchdogs; orphan check) -> putdir -> prep
(venv + NVIDIA EGL, refuses a software-GL VM) -> run (depth maps once, parallel clean render processes, packs of <=20 MB written as
they finish) -> packs are downloaded WHILE rendering (sha256 + tar CRC each, retried, idempotent) -> check every clip -> stop.
If the render finished but the download failed, the VM is KEPT with a short fuse and `--download-only -s NAME` rescues the files
(the finished clips exist only on the VM). If the render itself failed, any packs are salvaged and the VM is stopped. Output: --outdir (default <book>/depth; <book>/depth_gpu1080 and --height 1080 when the timeline is timeline_hires.json, i.e. has hires_dir: shots are then read from <hires_dir>/<key>.webp, no pages/crops)/shot_XX.mp4 (what render_mv.py --depth reads). Shots whose clip already exists locally are skipped
unless --redo. Camera = tools/depth_clips.py (vertical pan on near-square crops, alternating direction/dolly), or with
--camera camera_script.json the per-shot narrative moves of tools/camera_planner.py (see CAMERA-NARRATIVE.md).
"""
import argparse, json, re, shutil, subprocess, sys, tempfile, time, types
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
L4 = [sys.executable, "-X", "utf8", str(HERE / "colab_l4.py")]


T0 = time.time()
VM_MAX_MIN, LOCAL_MAX_MIN = 45, 50      # watchdog limits passed to `colab_l4 start`
VM_HB_MIN = 5                           # VM heartbeat passed to `colab_l4 start`: the VM unassigns itself this long after the LAST call to it
RESCUE_LOOP_MIN, RESCUE_EVERY_S, RESCUE_MARGIN_MIN = 10, 20, 3     # auto-rescue loop: max length, poll interval, keep this far from the VM hard stop
SETUP_MIN, SWEEP_MIN = 12, 3            # rough minutes before rendering starts (start+upload+prep) and for the final sweep/check


def stamp(msg):
    print(f"[{time.strftime('%H:%M:%S')} +{(time.time()-T0)/60:5.1f} min] {msg}", flush=True)


def run(args, check=True, tail=None):
    stamp("-> " + " ".join(str(x) for x in args[3:6])[:70])
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    if tail:
        print("\n".join(out.strip().splitlines()[-tail:]), flush=True)
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(map(str, args[3:6]))} failed (rc {r.returncode}):\n{out[-600:]}")
    return out


def _ub():
    """tools/pipeline/upscale_book.py has the tested watchdog/session helpers (pid_state, watchdog_identity, parse_start, ...): reuse, don't copy."""
    sp = str(HERE / "pipeline")
    if sp not in sys.path:
        sys.path.insert(0, sp)
    import upscale_book
    return upscale_book


def list_sessions():
    """Text of `colab sessions`, or None when it cannot be read (then we neither start nor force-stop anything)."""
    try:
        r = subprocess.run(["colab", "sessions"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = (r.stdout or "") + (r.stderr or "")
    return None if r.returncode and "No active sessions" not in out else out


def session_listed(listing, name):
    return _ub().session_has(listing, name)


def orphan_check(name):
    """A failed `new` can leave a billed allocation the CLI does not know about (googlecolab/google-colab-cli#263).
    Only force-stops a session that `colab sessions` really lists under OUR name (never someone else's VM)."""
    out = run(["colab", "usage"], check=False)
    m = re.search(r"Active assignments:\s*(\d+)", out)
    if m and int(m.group(1)) > 0:
        ls = list_sessions()
        if ls is None or not session_listed(ls, name):
            print(f"WARNING: Active assignments={m.group(1)} but '{name}' is not listed by `colab sessions` "
                  f"({'unreadable' if ls is None else 'not listed'}): NOT force-stopping anything. Check by hand: colab sessions / colab usage", flush=True)
            return
        print(f"WARNING: Active assignments={m.group(1)} after a failed start - trying to stop '{name}'", flush=True)
        run(L4 + ["stop", "-s", name, "--force"], check=False, tail=2)


class StartCheckFailed(RuntimeError):
    """The VM came up but is not what was asked for / has no watchdogs: stop it at once (no salvage, nothing is on it)."""


def gpu_ok(want, actual):
    """T4 must be 'Tesla T4', L4 must be 'NVIDIA L4' (not L40/L40S); any other name must appear in the nvidia-smi name."""
    actual, w = actual or "", (want or "").strip().upper()
    if w == "T4":
        return re.search(r"Tesla T4(?!\w)", actual) is not None
    if w == "L4":
        return re.search(r"NVIDIA L4(?!\w)", actual) is not None
    return bool(w) and w in actual.upper()


def verify_start(S, want, out):
    """After a VM start: real GPU model (from the VM's nvidia-smi line) == the requested one, and BOTH watchdogs are really running.
    Raises StartCheckFailed (the caller's finally then stops the VM). Returns the actual GPU name."""
    ub = _ub()
    actual = ub.parse_gpu(out)
    if not actual:
        raise StartCheckFailed("cannot read the real GPU model from the VM's nvidia-smi line")
    stamp(f"GPU requested={want} ACTUAL='{actual}'")
    if not gpu_ok(want, actual):
        raise StartCheckFailed(f"WRONG GPU: requested {want}, the VM has '{actual}'")
    ps = ub.parse_start(out)
    probs = []
    if not ps["vmwd"]:
        probs.append("start output has no 'VMWD THREAD_STARTED' / 'VMWD ALREADY_RUNNING' (VM watchdog not started)")
    probs += ub.local_watchdog_problems(S, ps["local_pid"])
    if ps["local_pid"] is not None:
        who = ub.watchdog_identity(ps["local_pid"], S)
        if who != "yes":
            probs.append(f"pid {ps['local_pid']} is not a live 'colab_watchdog.py -s {S}' process ({who})")
    if probs:
        raise StartCheckFailed("WATCHDOG CHECK FAILED: " + "; ".join(probs))
    stamp(f"watchdogs verified (VM thread started, local watchdog pid {ps['local_pid']} is colab_watchdog.py -s {S})")
    return actual


def fallback_of(a):
    """--fallback-gpu none/off/'' or --no-fallback = no fallback GPU (PowerShell eats an empty string, hence 'none')."""
    if a.no_fallback or (a.fallback_gpu or "").strip().lower() in ("", "none", "off", "no"):
        return None
    return a.fallback_gpu.strip()


def units():
    m = re.search(r"balance:\s*([\d.]+)", run(["colab", "usage"], check=False))
    return float(m.group(1)) if m else None


NL, TAB = chr(10), chr(9)


def build_pack_images(folder, a, pack):
    """Generic mode: a folder of images -> one 2.5D clip each (shot_NN.mp4, NN = position in the sorted file list). --dur seconds per clip."""
    folder = Path(folder)
    outdir = Path(a.outdir) if a.outdir else folder / "depth"
    files = sorted(f for f in folder.iterdir() if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
    (pack / "shots").mkdir(parents=True)
    only = {int(x) for x in a.only.split(",")} if a.only else None
    rows = []
    for i, f in enumerate(files):
        if (only is not None and i not in only) or (not a.redo and (outdir / f"shot_{i:02d}.mp4").exists()):
            continue
        img = Image.open(f).convert("RGB")
        s = a.height / img.height
        w, h = int(round(img.width * s / 2)) * 2, int(round(img.height * s / 2)) * 2
        img.resize((w, h), Image.LANCZOS).save(pack / "shots" / f"shot_{i:02d}.png")
        dx, dy = (0.0, 1.0) if w / h <= 16 / 9 else (1.0, 0.0)
        if (i // 2) % 2:
            dx, dy = -dx, -dy
        rows.append((i, f"/content/book/shots/shot_{i:02d}.png", f"{a.dur:.3f}", a.fps, dx, dy, int(i % 2 == 0), a.ssaa, a.strength))
    (outdir / "index.txt").parent.mkdir(parents=True, exist_ok=True)
    (outdir / "index.txt").write_text(NL.join(f"shot_{i:02d}.mp4"+TAB+f.name for i, f in enumerate(files)) + NL, encoding="utf-8")
    (pack / "jobs.tsv").write_text(NL.join(TAB.join(map(str, r)) for r in rows) + NL, newline=NL)
    return outdir, [r[0] for r in rows]


def build_pack(tl_path, a, pack):
    if Path(tl_path).is_dir():
        return build_pack_images(tl_path, a, pack)
    T = json.load(open(tl_path, encoding="utf-8"))
    book = Path(tl_path).parent
    hires = bool(T.get("hires_dir"))      # S9: timeline_hires.json -> read the upscaled, already-cropped <hires_dir>/<key>.webp
    outdir = Path(a.outdir) if a.outdir else book / ("depth_gpu1080" if hires else "depth")
    (pack / "shots").mkdir(parents=True)

    def _rel(p):
        p = Path(p)
        return p if p.is_absolute() else ((Path.cwd() / p) if (Path.cwd() / p).exists() else (book.parent.parent / p))
    pages = _rel(T["hires_dir"] if hires else T["pages_dir"])
    if hires and not pages.is_dir():
        raise SystemExit(f"hires_dir not found: {pages}")
    only = {int(x) for x in a.only.split(",")} if a.only else None
    cams = None
    if getattr(a, "camera", None):                       # camera_script.json from tools/camera_planner.py
        cams = {r["index"]: r["camera"] for r in json.load(open(a.camera, encoding="utf-8"))["shots"]}
    rows = []
    END = float(T["end"])
    for i, (start, key) in enumerate(T["shots"]):
        if only is not None and i not in only:
            continue
        if not a.redo and (outdir / f"shot_{i:02d}.mp4").exists():
            continue
        end = T["shots"][i + 1][0] if i + 1 < len(T["shots"]) else END
        dur = (end - start) + a.xfade
        if hires:
            img = Image.open(pages / f"{key}.webp").convert("RGB")
        else:
            x0, y0, x1, y1 = T["crops"][key]
            img = Image.open(pages / f"page-{key[1:3]}.webp").convert("RGB").crop((x0, y0, x1, y1))
        s = a.height / img.height
        w, h = int(round(img.width * s / 2)) * 2, int(round(img.height * s / 2)) * 2
        img.resize((w, h), Image.LANCZOS).save(pack / "shots" / f"shot_{i:02d}.png")
        vertical = w / h <= 16 / 9                       # same rule as depth_clips.py / render_mv.py
        dx, dy = (0.0, 1.0) if vertical else (1.0, 0.0)
        if (i // 2) % 2:
            dx, dy = -dx, -dy
        row = [i, f"/content/book/shots/shot_{i:02d}.png", f"{dur:.3f}", a.fps, dx, dy, int(i % 2 == 0), a.ssaa, a.strength]
        if cams is not None:                             # --camera: narrative camera spec instead of the Drift rule
            (pack / "specs").mkdir(exist_ok=True)
            (pack / "specs" / f"shot_{i:02d}.json").write_text(json.dumps(cams[i]), encoding="utf-8")
            row.append(f"/content/book/specs/shot_{i:02d}.json")
        rows.append(tuple(row))
    (pack / "jobs.tsv").write_text("\n".join("\t".join(map(str, r)) for r in rows) + "\n", newline="\n")
    return outdir, [r[0] for r in rows]


def expected_from_pack(pack):
    """{shot index: [width, height, frames]} from the pack that was uploaded: png size and round(dur*fps) from jobs.tsv."""
    exp = {}
    for line in (Path(pack) / "jobs.tsv").read_text(encoding="utf-8").splitlines():
        c = line.split(TAB)
        if len(c) < 4:
            continue
        with Image.open(Path(pack) / "shots" / f"shot_{int(c[0]):02d}.png") as im:
            exp[int(c[0])] = [im.width, im.height, int(round(float(c[2]) * float(c[3])))]
    return exp


def check_clips(outdir, idxs, expect=None, tol=1):
    """A clip is bad when missing/empty/unreadable, or (with `expect`) its size != the pack image's or its frame count differs from round(dur*fps) by > tol."""
    bad = []
    for i in idxs:
        f = outdir / f"shot_{i:02d}.mp4"
        out = run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames,width,height",
                   "-of", "default=nw=1", str(f)], check=False)
        kv = dict(l.strip().split("=", 1) for l in out.splitlines() if "=" in l)
        nb = kv.get("nb_read_frames", "")
        if not f.exists() or not nb.isdigit() or int(nb) == 0:
            bad.append(i); continue
        e = (expect or {}).get(i) or (expect or {}).get(str(i))
        if e:
            got = (kv.get("width"), kv.get("height"), int(nb))
            if got[:2] != (str(e[0]), str(e[1])) or abs(got[2] - e[2]) > tol:
                print(f"clip shot_{i:02d}: WRONG size/frames: got {got[0]}x{got[1]} {got[2]} frames, expected {e[0]}x{e[1]} {e[2]} frames (+-{tol})", flush=True)
                bad.append(i)
    return bad


def state_file(session):
    return HERE / f".colab_book_{session}.json"


def vm_log_state(S, log):
    """One cheap VM call: ('done'|'failed'|'running', last line)."""
    out = run(L4 + ["sh", "-s", S, f"tail -n 2 {log} 2>&1 | cut -c1-160; grep -c -a ALL_DONE {log}; grep -c -a FAILED {log}", "--timeout", "45"], check=False)
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    nums = [l for l in lines if l.isdigit()][-2:]
    ok, bad = (int(nums[0]), int(nums[1])) if len(nums) == 2 else (0, 0)
    last = next((l for l in reversed(lines) if not l.isdigit()), "")
    return ("done" if ok else "failed" if bad else "running"), last


def fetch(S, outdir, partial, tries=3):
    """getpacks with retries (idempotent: already fetched packs are skipped). Raises after the last try."""
    for attempt in range(1, tries + 1):
        try:
            return run(L4 + ["getpacks", "-s", S, str(outdir)] + (["--partial"] if partial else []), tail=2)
        except RuntimeError as e:
            print(f"getpacks attempt {attempt}/{tries} failed: {str(e)[-200:]}", flush=True)
            if attempt == tries:
                raise
            time.sleep(8)


def stop_and_confirm(S, rescue=None):
    """Stop the VM, then require that `colab sessions` no longer lists our name. Returns True only when that is verified.
    `rescue` (a rescue_ctx): when the stop guard REFUSES (unverified files on the VM), fuse and run the auto-rescue loop; if it ends with everything
    downloaded, stop again WITHOUT rescue (so a second refusal cannot re-enter the loop)."""
    out = run(L4 + ["stop", "-s", S], check=False)
    print(out.strip().splitlines()[-1] if out.strip() else "")
    refused = "STOP REFUSED" in out
    if refused and rescue is not None:
        print(f"!!! STOP REFUSED: the VM '{S}' holds files that were NOT verified-downloaded and is STILL RUNNING (billing): fuse + AUTO RESCUE", flush=True)
        run(L4 + ["fuse", "-s", S, "--min", "12"], check=False, tail=1)
        if auto_rescue(S, rescue) in ("ok", "bad_clips"):
            return stop_and_confirm(S)
    if refused:
        left = f"; about {window_left_min(rescue):.1f} min left now" if rescue is not None else ""
        print(f"!!! STOP REFUSED: the VM '{S}' holds files that were NOT verified-downloaded and is STILL RUNNING (billing). "
              f"Within ~5 min of the LAST call to the VM (VM heartbeat; every VM call resets it, the fuse is only the local watchdog's cap{left}) run: "
              f"python -X utf8 tools/colab_depthflow_book.py --download-only -s {S}   "
              f"(to give up the files instead: python -X utf8 tools/colab_l4.py stop -s {S} --force)", flush=True)
    ls = None
    for attempt in (1, 2):
        ls = list_sessions()
        if ls is not None and not session_listed(ls, S):
            print(f"STOP CONFIRMED: '{S}' is not in `colab sessions`", flush=True)
            return True
        if refused or attempt == 2:
            break
        print(f"'{S}' still listed after stop - retrying `colab stop` once", flush=True)
        run(["colab", "stop", "-s", S], check=False)
    if refused:                         # the REFUSED message above already says what to do; "colab stop by hand" would contradict it (it destroys the files)
        print(f"!!! STOP NOT CONFIRMED for '{S}': the VM is still running (see STOP REFUSED above).", flush=True)
        return False
    print(f"!!! STOP NOT CONFIRMED for '{S}' ({'sessions unreadable' if ls is None else 'still listed'}). Do it by hand NOW: "
          f"colab stop -s {S}   then   colab sessions   (the two watchdogs are the only fallback)", flush=True)
    return False


def rescue_ctx(outdir, idxs, expect, vm_t0, log="/content/book_run.log"):
    """What the auto-rescue loop needs. vm_t0 = when the VM was requested (earlier than its watchdog start: the hard-stop estimate errs on the safe side)."""
    return types.SimpleNamespace(outdir=Path(outdir), idxs=idxs, expect=expect, vm_t0=vm_t0, log=log, last_call=time.time(), status=None)


def window_left_min(ctx):
    """Minutes left until the VM heartbeat fires (VM_HB_MIN after the last call to the VM), >= 0."""
    return max(0.0, VM_HB_MIN - (time.time() - ctx.last_call) / 60)


def auto_rescue(S, ctx, loop_min=RESCUE_LOOP_MIN, every=RESCUE_EVERY_S):
    """The VM holds files that are not verified-downloaded and dies VM_HB_MIN after the last call to it. Keep it alive by working: every `every` s
    one vm_log_state (is the render done?) + fetch(partial) of the packs that exist (every call is a heartbeat); when the render says ALL_DONE: final
    fetch(partial=False) + check_clips. Loop limit = min(loop_min, time left to the VM hard stop - RESCUE_MARGIN_MIN). Never raises KeyboardInterrupt.
    Returns (also ctx.status): 'ok' (all downloaded, verified, clips fine), 'bad_clips' (downloaded and verified, clips wrong: stop is right),
    'render_failed', 'timeout', 'interrupted' (the last three: the VM is still up, caller keeps it)."""
    t_in = time.time()
    deadline = min(t_in + loop_min * 60, ctx.vm_t0 + (VM_MAX_MIN - RESCUE_MARGIN_MIN) * 60)
    status = "timeout"
    if deadline <= t_in:
        print(f"AUTO RESCUE: not started - the VM hard stop ({VM_MAX_MIN} min after the VM request) is less than {RESCUE_MARGIN_MIN} min away", flush=True)
    else:
        print(f"AUTO RESCUE: polling the VM every ~{every} s for up to {(deadline - t_in) / 60:.1f} min (each call keeps the VM alive); Ctrl-C leaves the loop", flush=True)
    try:
        while time.time() < deadline:
            try:
                state, last = vm_log_state(S, ctx.log)
            except Exception as e:
                state, last = "running", f"state check failed: {e}"
            ctx.last_call = time.time()
            print(f"AUTO RESCUE: render {state}: {last[:100]}", flush=True)
            try:
                if state == "done":
                    fetch(S, ctx.outdir, partial=False, tries=2)
                else:
                    fetch(S, ctx.outdir, partial=True, tries=2)
            except Exception as e:
                print(f"AUTO RESCUE: fetch failed: {str(e)[-150:]}", flush=True)
                ctx.last_call = time.time()
            else:
                ctx.last_call = time.time()
                if state == "done":
                    bad = check_clips(ctx.outdir, ctx.idxs, ctx.expect) if ctx.idxs else []
                    if bad:
                        print(f"AUTO RESCUE: everything is downloaded and verified, but clips do not match the pack ({len(bad)}): {bad}. "
                              f"The VM can be stopped; redo just these: ... --only {','.join(map(str, bad))} --redo", flush=True)
                        status = "bad_clips"
                    else:
                        status = "ok"
                    break
            if state == "failed":
                print("AUTO RESCUE: the render FAILED on the VM; the packs that exist were fetched. The VM stays up (kept).", flush=True)
                status = "render_failed"; break
            time.sleep(min(every, max(0.0, deadline - time.time())))
        else:
            print(f"AUTO RESCUE: time limit reached ({loop_min:g} min / VM hard stop margin) before the render was fully downloaded.", flush=True)
    except KeyboardInterrupt:
        status = "interrupted"
        print(f"AUTO RESCUE interrupted (Ctrl-C): VM 在最後一次呼叫約 {VM_HB_MIN} 分鐘後自毀，請立刻 --download-only: "
              f"python -X utf8 tools/colab_depthflow_book.py --download-only -s {S}", flush=True)
    ctx.status = status
    return status


def rescue_hint(S, ctx):
    """The VM is kept: say precisely how long the rescue window really is. (The fuse only caps the LOCAL watchdog; the VM dies VM_HB_MIN after the last call.)"""
    print(f"VM 心跳 {VM_HB_MIN} 分鐘（每次對 VM 的呼叫會重置）；fuse 只是本機看門狗的上限，不是救援窗口。距上次 VM 呼叫約剩 "
          f"{window_left_min(ctx):.1f} 分鐘，請立刻執行: python -X utf8 tools/colab_depthflow_book.py --download-only -s {S}   "
          f"(放棄檔案: python -X utf8 tools/colab_l4.py stop -s {S} --force)", flush=True)


def budget_warning(timeout_min):
    """None, or a warning when setup + render wait + final sweep cannot fit in the VM hard stop (the VM watchdog would kill it first)."""
    need = SETUP_MIN + timeout_min + SWEEP_MIN
    if need <= VM_MAX_MIN:
        return None
    return (f"WARNING: --timeout-min {timeout_min:g} + ~{SETUP_MIN} min setup + ~{SWEEP_MIN} min final sweep = ~{need:g} min > VM hard stop "
            f"{VM_MAX_MIN} min (local {LOCAL_MAX_MIN}): the VM watchdog may stop the VM before the timeout; use --timeout-min <= {VM_MAX_MIN - SETUP_MIN - SWEEP_MIN}")


def cleanup_unstarted(S):
    """The start phase was interrupted / failed before START_OK: a half-started VM (maybe without watchdogs) may exist. Only a session listed under OUR
    name (it was verified free at the beginning) is force-stopped."""
    ls = list_sessions()
    if ls is None:
        print(f"WARNING: `colab sessions` unreadable: cannot tell whether a half-started VM '{S}' exists. Check by hand: colab sessions "
              f"(then python -X utf8 tools/colab_l4.py stop -s {S} --force)", flush=True)
        return False
    if not session_listed(ls, S):
        print(f"start-phase cleanup: no VM named '{S}' is listed - nothing to stop", flush=True)
        return True
    print(f"WARNING: start did not complete but '{S}' is listed by `colab sessions`: force-stopping it", flush=True)
    run(L4 + ["stop", "-s", S, "--force"], check=False, tail=2)
    ls = list_sessions()
    if ls is not None and not session_listed(ls, S):
        print(f"START CLEANUP CONFIRMED: '{S}' is not in `colab sessions`", flush=True)
        return True
    print(f"!!! START CLEANUP NOT CONFIRMED for '{S}' ({'sessions unreadable' if ls is None else 'still listed'}): "
          f"python -X utf8 tools/colab_l4.py stop -s {S} --force   then   colab sessions", flush=True)
    return False


def keep_vm_decision(S, outdir):
    """Failure path after the render was launched: one more partial fetch, then ask the stop guard's own question (files on the VM newer than the
    last verified download?). True = keep the VM (fuse + rescue); False = nothing unverified is left, stop it."""
    fetch_ok = True
    try:
        fetch(S, outdir, partial=True, tries=2)
    except BaseException as e:
        fetch_ok = False
        print(f"last salvage fetch failed: {str(e)[-150:]}", flush=True)
    try:
        import colab_l4
        left = colab_l4.unsaved_on_vm(S)
    except BaseException as e:
        print(f"cannot check the VM for unverified files ({type(e).__name__}): keeping the VM to be safe", flush=True)
        return True
    if left:
        print("files on the VM not yet verified-downloaded: " + ", ".join(left[:3]) + " ...", flush=True)
        return True
    if not fetch_ok:
        print("the salvage download failed and the VM state could not be confirmed: keeping the VM to be safe", flush=True)
        return True
    return False


def final_report(S, started, u0, pack, rescue=None):
    confirmed = stop_and_confirm(S, rescue) if started else True
    u1 = units()
    if u0 is not None and u1 is not None:
        print(f"units {u0} -> {u1} (used {u0 - u1:.2f})")
    if pack:
        shutil.rmtree(pack, ignore_errors=True)
    return confirmed


VM_LOGS = ["/content/book_run.log", "/content/prep_times.log", "/content/watchdog.log"]


VM_LOGS_BUDGET_S = 150          # whole save_vm_logs may not run longer than this (Connection-lost retries could drag it to minutes)


def save_vm_logs(S, outdir, gpu=None):
    """Best effort, before stop: VM logs -> <outdir>_vm_logs/ (plain `colab download`: does NOT touch the stop guard's last-verified-download time).
    The download loop runs under colab_l4.vm_keepalive (a bare `colab download` never refreshes the VM heartbeat) and is capped at VM_LOGS_BUDGET_S."""
    try:
        import colab_l4
        d = Path(str(outdir) + "_vm_logs")
        d.mkdir(parents=True, exist_ok=True)
        if gpu:
            (d / "gpu.txt").write_text(f"{gpu}\n", encoding="utf-8")
        t_end = time.time() + VM_LOGS_BUDGET_S
        try:
            ka = colab_l4.vm_keepalive(S)
        except BaseException as e:
            print(f"WARNING: VM keepalive unavailable for log download: {type(e).__name__}: {e}", flush=True)
            ka = None
        if ka is None:
            import contextlib
            ka = contextlib.nullcontext()
        with ka:
            for rem in VM_LOGS:
                left = t_end - time.time()
                if left < 5:
                    print(f"WARNING: VM log time budget ({VM_LOGS_BUDGET_S}s) used up; skipping {rem} and the rest", flush=True)
                    break
                dst = d / Path(rem).name
                dst.unlink(missing_ok=True)         # never mistake a stale file from an earlier run for this download
                o = colab_l4.colab(["download", "-s", S, rem, str(dst.resolve())], timeout=int(min(60, left)))
                if "Downloaded" in o and dst.exists():
                    print(f"saved VM log {dst}", flush=True)
                else:
                    print(f"WARNING: could not save {rem} ({o.strip()[-100:]!r})", flush=True)
                    if o == "LOCAL_TIMEOUT":
                        break
    except BaseException as e:      # never block the stop
        print(f"WARNING: saving VM logs failed: {type(e).__name__}: {e}", flush=True)


def download_only(a):
    """Rescue: a VM that already finished rendering is still up (the download had failed). Fetch, verify, then stop."""
    S = a.session
    st = json.loads(state_file(S).read_text()) if state_file(S).exists() else {}
    outdir = Path(a.outdir or st.get("outdir", ""))
    idxs = st.get("idxs", [])
    if not str(outdir) or str(outdir) == ".":
        sys.exit("need --outdir (no saved state for this session)")
    u0, ok, confirmed = units(), False, True
    try:
        fetch(S, outdir, partial=False)
        bad = check_clips(outdir, idxs, st.get("expect")) if idxs else []
        if bad:
            raise RuntimeError(f"clips missing/empty: {bad}")
        ok = True
    except BaseException as e:
        print(f"RESCUE FAILED: {e}", flush=True)
    finally:
        if ok:
            confirmed = final_report(S, True, u0, None)
        else:
            print(f"VM '{S}' NOT stopped (the files are still on it). Its fuses stop it automatically; retry: "
                  f"python -X utf8 tools/colab_depthflow_book.py --download-only -s {S} --outdir {outdir}", flush=True)
    sys.exit((0 if confirmed else 4) if ok else 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("timeline", nargs="?"); ap.add_argument("-s", "--session", default="book")
    ap.add_argument("--height", type=int, default=None, help="default 480 (1080 when the timeline has hires_dir)"); ap.add_argument("--fps", type=float, default=60)
    ap.add_argument("--ssaa", type=float, default=2.0); ap.add_argument("--strength", type=float, default=1.0)
    ap.add_argument("--xfade", type=float, default=1.6); ap.add_argument("--dur", type=float, default=5.0, help="images-folder mode: seconds per clip"); ap.add_argument("--only", default=None)
    ap.add_argument("--camera", default=None, help="camera_script.json (tools/camera_planner.py): per-shot narrative camera moves")
    ap.add_argument("--redo", action="store_true"); ap.add_argument("--outdir", default=None, help="default <book>/depth")
    ap.add_argument("--start-tries", type=int, default=6); ap.add_argument("--timeout-min", type=float, default=None, help="render wait; default 15 (30 when the timeline has hires_dir)")
    ap.add_argument("--gpu", default="T4", help="DepthFlow renders 280 fps and needs little VRAM: T4 costs ~1/3 of L4 and is easier to get")
    ap.add_argument("--fallback-gpu", default="L4", help="GPU for the last 2 start attempts when --gpu is not available (default L4: a T4 request can end on an L4). "
                    "'none' (or off / empty) disables the fallback")
    ap.add_argument("--no-fallback", action="store_true", help="same as --fallback-gpu none: only ever start --gpu (the real GPU model is asserted after start either way)")
    ap.add_argument("--pack-mb", type=float, default=None, help="default 20 (8 when the timeline has hires_dir: a small pack downloads within its timeout)")
    ap.add_argument("--preflight-only", action="store_true", help="run only the zero-compute local pre-flight")
    ap.add_argument("--download-only", action="store_true", help="rescue: fetch from a VM that is still up, then stop it")
    a = ap.parse_args()

    from colab_preflight import run_preflight       # 0 units, ~1 s: a code bug must show up HERE, not after a 5-minute render
    if not run_preflight():
        sys.exit("pre-flight failed - no VM was started")
    if a.preflight_only:
        return
    if a.download_only:
        return download_only(a)
    if not a.timeline:
        sys.exit("timeline.json is required")

    try:
        hi = Path(a.timeline).is_file() and bool(json.load(open(a.timeline, encoding="utf-8")).get("hires_dir"))
    except Exception:
        hi = False
    if a.height is None:
        a.height = 1080 if hi else 480
    if a.pack_mb is None:
        a.pack_mb = 8 if hi else 20
    if a.timeout_min is None:
        a.timeout_min = 30 if hi else 15
    w = budget_warning(a.timeout_min)
    if w:
        print(w, flush=True)
    pack = Path(tempfile.mkdtemp(prefix="book_pack_"))
    outdir, idxs = build_pack(a.timeline, a, pack)
    if not idxs:
        print("nothing to do (all clips exist; use --redo)"); return
    print(f"{len(idxs)} clips to render at {a.height}p, fps {a.fps}, ssaa {a.ssaa}: {idxs}", flush=True)
    S = a.session
    ls = list_sessions()                   # the name must be free: never start on / force-stop a VM that is not ours
    if ls is None:
        shutil.rmtree(pack, ignore_errors=True); sys.exit("`colab sessions` unreadable: not starting (nothing started, nothing stopped)")
    if session_listed(ls, S):
        shutil.rmtree(pack, ignore_errors=True)
        sys.exit(f"session '{S}' already exists in `colab sessions` (maybe a rescue VM: --download-only -s {S}). Refusing: pick another -s NAME; nothing started, nothing stopped")
    ub = _ub()
    pf = ub.pid_file_for(S)
    if pf.exists():                        # colab_l4 start would taskkill whatever pid this file holds
        pid = pf.read_text().strip()
        if pid.isdigit() and ub.watchdog_identity(pid, S) != "no":
            shutil.rmtree(pack, ignore_errors=True)
            sys.exit(f"{pf.name} exists and pid {pid} looks like a live (or unreadable) watchdog for '{S}': refusing to start")
        pf.unlink(missing_ok=True); print(f"removed stale {pf.name} (pid {pid} is not a watchdog for '{S}')", flush=True)
    expect = expected_from_pack(pack)
    state_file(S).write_text(json.dumps({"outdir": str(outdir), "idxs": idxs, "expect": expect}))
    u0, ok, started, remote_done, keep_vm, confirmed, actual_gpu, t_boot = units(), False, False, False, False, True, None, time.time()
    verified_download = render_started = rescued = False       # verified_download: the final fetch(partial=False) completed (every pack present + sha/CRC verified)
    bad_clips = []
    fb = fallback_of(a)
    try:
        gpus = [a.gpu] * max(a.start_tries - 2, 1) + [fb] * 2 if fb and fb != a.gpu else [a.gpu] * a.start_tries
        for t, gpu in enumerate(gpus, 1):
            # short-lived job: tight watchdogs (a hung call here costs at most a few minutes, not the 20/15-minute defaults)
            out = run(L4 + ["start", "-s", S, "--gpu", gpu, "--no-hf", "--vm-hb-min", str(VM_HB_MIN), "--vm-max-min", str(VM_MAX_MIN),
                            "--local-idle-min", "4", "--local-max-min", str(LOCAL_MAX_MIN)], check=False)
            if "START_OK" in out and "START_FAILED" not in out:
                started = True; print(f"VM started (requested {gpu}):", [l for l in out.splitlines() if "MiB" in l][:1]); break
            print(f"start attempt {t}/{len(gpus)} ({gpu}) failed ({out.strip().splitlines()[-1][:90] if out.strip() else ''})", flush=True)
            orphan_check(S)
            time.sleep(20)
        if not started:
            sys.exit("could not get a GPU (Service Unavailable); nothing was started, no units used")
        actual_gpu = verify_start(S, gpu, out)          # raises -> finally stops the VM
        run(L4 + ["putdir", "-s", S, str(pack), "/content/book"], tail=1)
        run(L4 + ["putdir", "-s", S, str(HERE / "colab_setup"), "/content/colab_setup"], tail=1)
        run(L4 + ["bg", "-s", S, "bash /content/colab_setup/depthflow_book.sh prep", "/content/book_prep.log"], tail=1)
        run(L4 + ["wait", "-s", S, "/content/book_prep.log", "ALL_DONE", "--timeout-min", "10", "--fail", "FAILED", "--tail", "8"], tail=9)
        render_started = True
        dm = "small"                                     # timeline camera_profile.depth_model (art-style setting)
        if a.timeline and not Path(a.timeline).is_dir():
            prof = json.load(open(a.timeline, encoding="utf-8")).get("camera_profile")
            if prof is None and (Path(a.timeline).parent / "timeline.json").exists():   # timeline_hires.json -> book's profile
                prof = json.load(open(Path(a.timeline).parent / "timeline.json", encoding="utf-8")).get("camera_profile")
            dm = (prof or {}).get("depth_model", "small")
            stamp(f"depth model {dm} (camera_profile)")
        run(L4 + ["bg", "-s", S, f"DF_DEPTH_MODEL={dm} PACK_MB={a.pack_mb} bash /content/colab_setup/depthflow_book.sh run", "/content/book_run.log"], tail=1)
        # pull each pack as soon as it exists (fail fast on a download bug; nothing finished is ever lost), poll the run log
        t_end = time.time() + a.timeout_min * 60
        while True:
            state, last = vm_log_state(S, "/content/book_run.log")
            if state == "failed":
                raise RuntimeError(f"render failed on the VM: {last}")
            fetch(S, outdir, partial=True)
            if state == "done":
                remote_done = True; break
            if time.time() > t_end:
                raise RuntimeError("render timeout")
            time.sleep(10)
        fetch(S, outdir, partial=False)                      # final sweep: every pack in packs.txt present and verified
        verified_download = True
        bad = check_clips(outdir, idxs, expect)
        if bad:
            bad_clips = bad
            raise RuntimeError(f"clips missing/empty/wrong size or frame count after download: {bad}")
        ok = True
    except BaseException as e:                              # includes KeyboardInterrupt / sys.exit
        print(f"FAILED: {e}", flush=True)
        if not started:
            cleanup_unstarted(S)            # interrupted/failed during `colab_l4 start`: a half-started VM must not outlive us
        elif isinstance(e, StartCheckFailed):
            pass                            # wrong GPU / no watchdogs: nothing on the VM, stop at once
        elif verified_download:             # everything was downloaded and verified; only the clip check failed -> no reason to keep the VM
            if bad_clips:
                print(f"clips not matching the pack ({len(bad_clips)}): {bad_clips}. All packs ARE downloaded and verified, so the VM is stopped; "
                      f"redo just these: ... --only {','.join(map(str, bad_clips))} --redo", flush=True)
            else:
                print("all packs were downloaded and verified before the failure: the VM is stopped", flush=True)
        elif render_started:                # render failed / timed out / interrupted / download failed: keep the VM only if files on it are unverified
            keep_vm = keep_vm_decision(S, outdir)
    finally:
        rctx = rescue_ctx(outdir, idxs, expect, t_boot) if render_started else None
        if keep_vm:
            print(f"RESCUE: the VM '{S}' holds files that are not verified-downloaded: it is KEPT. VM heartbeat {VM_HB_MIN} min (every call to the VM resets it); "
                  f"the local fuse (12 min) is only the local watchdog's cap, NOT the rescue window.", flush=True)
            run(L4 + ["fuse", "-s", S, "--min", "12"], check=False, tail=1)
            save_vm_logs(S, outdir, actual_gpu)         # AFTER the fuse: logs must not eat the rescue window
            st = auto_rescue(S, rctx)
            if st in ("ok", "bad_clips"):
                save_vm_logs(S, outdir, actual_gpu)     # the run log is complete now
                confirmed = stop_and_confirm(S)
                if st == "ok" and confirmed:
                    rescued = True
                    print("RESCUE SUCCEEDED: every pack was downloaded and verified, all clips checked, and the VM is stopped. "
                          "(The original run had failed, so the exit code is still 1.)", flush=True)
                elif st == "ok":
                    print("RESCUE: clips are complete and verified, but the VM stop was NOT confirmed (see above).", flush=True)
            else:
                rescue_hint(S, rctx)
            u1 = units()
            print(f"units {u0} -> {u1}", flush=True)
        else:
            if started:
                save_vm_logs(S, outdir, actual_gpu)
            confirmed = final_report(S, started, u0, None, rctx)
        if started:
            stamp(f"total since VM start request: {(time.time() - t_boot) / 60:.1f} min (GPU {actual_gpu})")
        shutil.rmtree(pack, ignore_errors=True)
    print("BOOK_DEPTH_OK" if ok else "BOOK_DEPTH_RESCUED (the first run failed but the rescue downloaded and verified everything; exit code 1 only marks the first failure)" if rescued
          else "BOOK_DEPTH_INCOMPLETE (re-run; finished clips are skipped)")
    if not confirmed:
        print("!!! exit code 4: the VM may still be running", flush=True)
    sys.exit((0 if confirmed else 4) if ok else 1)


if __name__ == "__main__":
    main()
