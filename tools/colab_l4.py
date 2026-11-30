#!/usr/bin/env python3
"""leabook-MV 的 Colab GPU 工具（沿用 game-audio-studio 的 colab_audio.py 做法）。

    python tools/colab_l4.py start -s NAME [--gpu L4]        # 開 VM、送 HF 登入、印出 GPU 資訊
    python tools/colab_l4.py sh    -s NAME "指令"            # 在 VM 上跑短指令（有逾時）
    python tools/colab_l4.py bg    -s NAME "指令" LOG        # 在 VM 上背景執行長工作，輸出寫到 LOG
    python tools/colab_l4.py put   -s NAME 本地檔 /content/x  # 上傳
    python tools/colab_l4.py get   -s NAME /content/x 本地檔  # 下載（檢查 sha256）
    python tools/colab_l4.py putdir -s NAME 本地資料夾 /content/x # 整個資料夾一次上傳（tar；CRLF 自動轉 LF）
    python tools/colab_l4.py getdir -s NAME /content/x 本地資料夾 # 整個資料夾一次下載（tar，比對 sha256）
    python tools/colab_l4.py wait  -s NAME LOG MARKER [--timeout-min 30]  # 輪詢 VM log 直到出現 MARKER（同時是心跳）
    # stop：/content/deliver 有尚未驗證下載的檔案時拒絕關機（--force 才關）
    python tools/colab_l4.py stop  -s NAME                  # 移除 HF token、關 VM、結束本地 watchdog、印出剩餘額度

Watchdog（start 自動啟動兩個，見 TASKS.md 任務 1）：
- VM 內（colab_vm_watchdog.py，kernel 執行緒）：硬性時限 --vm-max-min（預設 210），心跳 --vm-hb-min（預設 20）
  分鐘沒更新就 runtime.unassign()。sh/bg/put/get 每次都會更新 /content/.heartbeat。
- 本地（colab_watchdog.py，分離背景程序）：--local-max-min（預設 180），或 VM 閒置 --local-idle-min（預設 15）
  分鐘 → 下載成果 tar、colab stop。--no-local-watchdog 可關掉。

注意（都踩過）：
- Git Bash 會把 "/content/..." 改成 "C:/Program Files/Git/content/..."；本工具會改回來。
- `colab exec` 可能卡住或斷線：長工作一律用 bg 背景啟動，再用 sh 看 log。
- 開 VM 會花使用者的 compute units；閒置的 VM 也會一直扣，不會自動回收。用完一定 stop。
"""
import argparse, contextlib, hashlib, os, shutil, subprocess, sys, threading, time
from pathlib import Path

HF_HELPER = Path.home() / ".claude" / "skills" / "colab-hf" / "colab_hf.py"
HERE = Path(__file__).resolve().parent
HEARTBEAT = "import pathlib\npathlib.Path('/content/.heartbeat').touch()\n"   # read by colab_vm_watchdog.py


def hf_marker(name):
    return HERE / f".colab_hf_{name}"


def vm_path(p):
    p = p.replace("\\", "/")
    return p[p.index("/content/"):] if "/content/" in p else p


def colab(args, inp=None, timeout=180, timeout_retries=0):
    """Run the colab CLI. A dropped connection is retried. A *timeout* is retried only when the caller says the call is
    idempotent (timeout_retries): a normal `colab exec`/upload takes ~3 s, but now and then one never returns (its completion
    message is lost) - so quick calls get a short timeout plus a retry instead of one long wait (a 900 s timeout cost 15 min)."""
    exe = shutil.which("colab") or sys.exit("找不到 colab 指令")
    out = ""
    for attempt in range(3 + timeout_retries):
        t0 = time.time()
        try:
            # input="" (never inherit stdin): an inherited stdin made `colab download` hang once
            r = subprocess.run([exe, *map(str, args)], input=inp or "", capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=timeout, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            out = (r.stdout or "") + (r.stderr or "")
        except subprocess.TimeoutExpired:
            out = "LOCAL_TIMEOUT"
        call_log(args, attempt + 1, time.time() - t0, out)
        lost = "Connection was lost" in out
        timed_out = out == "LOCAL_TIMEOUT" and attempt < timeout_retries
        if not lost and not timed_out:
            return out
        time.sleep(10 * (attempt + 1) if lost else 2)
    return out


def call_log(args, attempt, secs, out):
    """tools/.colab_calls.log: one line per colab CLI call (duration, attempt, outcome) - finds where wall time goes."""
    try:
        what = " ".join(str(x) for x in args[:3] if not str(x).startswith("-"))[:60]
        state = "TIMEOUT" if out == "LOCAL_TIMEOUT" else ("LOST" if "Connection was lost" in out else "ok")
        with open(HERE / ".colab_calls.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {secs:7.1f}s try{attempt} {state:7s} {what}\n")
    except OSError:
        pass


def vm_sh(name, cmd, timeout=45, retry=2):
    """Run a shell command on the VM. Normal latency is ~3 s, so the default timeout is short and (idempotent) calls are retried;
    pass a bigger timeout only for commands that really run long, retry=0 for ones that must not run twice."""
    code = (HEARTBEAT + f"import subprocess\nr=subprocess.run({cmd!r},shell=True,capture_output=True,text=True,executable='/bin/bash')\n"
            "print(r.stdout[-6000:]+r.stderr[-3000:])\n")
    # `colab exec` fails after 30 s without output by default ("no message from the kernel") -> pass our timeout through
    return colab(["exec", "-s", name, "--timeout", str(timeout)], inp=code, timeout=timeout + 10, timeout_retries=retry)


def cmd_start(a):
    print(colab(["usage"]).strip().splitlines()[0])
    os.environ.setdefault("COLAB_CLI_ASSIGN_RETRIES", "1"); os.environ.setdefault("COLAB_CLI_REQUEST_TIMEOUT", "90")
    out = colab(["new", "-s", a.session, "--gpu", a.gpu], timeout=300).strip()
    print(out.splitlines()[-1] if out else "(no output)")
    if a.no_hf:        # DepthFlow/Depth-Anything-Small are public: no token on the VM = no exposure, 2 fewer calls, nothing to remove at stop
        print("HF token: not pushed (--no-hf)")
    else:
        r = subprocess.run([sys.executable, str(HF_HELPER), "push", "-s", a.session], capture_output=True, text=True)
        print(r.stdout.strip() or r.stderr.strip())
        hf_marker(a.session).write_text("1")
    info = vm_sh(a.session, "nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader; "
                            "python3 --version; df -h /content | tail -1; nproc; free -g | head -2")
    print(info.strip())
    print("START_OK" if "MiB" in info else "START_FAILED: 看不到 GPU")
    if "not found" in info:
        print("START_FAILED: 沒有開到 VM，不啟動 watchdog"); return
    start_vm_watchdog(a)
    if not a.no_local_watchdog:
        start_local_watchdog(a)


def start_vm_watchdog(a):
    out = colab(["upload", "-s", a.session, str(HERE / "colab_vm_watchdog.py"), "/content/colab_vm_watchdog.py"])
    if "Uploaded" not in out:
        print(f"VM WATCHDOG FAILED (upload)\n{out[-400:]}"); return
    # kernel thread: runtime.unassign() talks through the kernel, and the kernel persists across `colab exec` calls
    code = (HEARTBEAT + "_wd = {}\nexec(open('/content/colab_vm_watchdog.py').read(), _wd)\n"
            f"print('VMWD', _wd['start_thread']({a.vm_max_min}, {a.vm_hb_min}))\n")
    out = colab(["exec", "-s", a.session, "--timeout", "120"], inp=code, timeout=180)
    print(next((l for l in out.splitlines() if l.startswith("VMWD")), f"VM WATCHDOG FAILED\n{out[-400:]}"))


def pid_file(name):
    return HERE / f".colab_watchdog_{name}.pid"


def start_local_watchdog(a):
    stop_local_watchdog(a.session)
    exe = Path(sys.executable)
    if os.name == "nt" and (exe.parent / "pythonw.exe").exists():
        exe = exe.parent / "pythonw.exe"
    args = [str(exe), str(HERE / "colab_watchdog.py"), "-s", a.session, "--max-min", str(a.local_max_min),
            "--idle-min", str(a.local_idle_min), "--interval", str(a.local_interval)]
    kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    if os.name == "nt":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        try:
            p = subprocess.Popen(args, creationflags=flags | 0x01000000, **kw)  # + CREATE_BREAKAWAY_FROM_JOB
        except OSError:
            p = subprocess.Popen(args, creationflags=flags, **kw)
    else:
        p = subprocess.Popen(args, start_new_session=True, **kw)
    pid_file(a.session).write_text(str(p.pid))
    print(f"LOCAL WATCHDOG pid={p.pid} max={a.local_max_min}min idle={a.local_idle_min}min log=tools/.colab_watchdog.log")


def stop_local_watchdog(name):
    f = pid_file(name)
    if not f.exists():
        return
    pid = f.read_text().strip()
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True)
    else:
        subprocess.run(["kill", pid], capture_output=True)
    f.unlink(missing_ok=True)
    print(f"LOCAL WATCHDOG pid={pid} stopped")


def cmd_sh(a):
    print(vm_sh(a.session, a.cmd, timeout=a.timeout).rstrip())


def cmd_bg(a):
    """Start a detached VM job. Idempotent + verified: if the log file already exists the job is already running (a retried launch
    can't start it twice), and success is confirmed by looking for the log in a SEPARATE call, because the launch call's own
    output can be lost (then it printed BG FAILED while the job had/hadn't started - exactly the case that cost a run)."""
    log = vm_path(a.log)
    # /content/.bgjobs/<pid> marks a running bg job so the local watchdog doesn't count the VM as idle (e.g. pip install)
    job = f"mkdir -p /content/.bgjobs; echo > /content/.bgjobs/$$; ({a.cmd}) > {log} 2>&1; rm -f /content/.bgjobs/$$"
    code = (HEARTBEAT + "import subprocess, os\n"
            f"if os.path.exists({log!r}):\n    print('DETACHED already')\nelse:\n"
            f"    subprocess.Popen({job!r},shell=True,executable='/bin/bash',start_new_session=True,"
            "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)\n    print('DETACHED')\n")
    for attempt in range(1, 4):
        out = colab(["exec", "-s", a.session, "--timeout", "30"], inp=code, timeout=45)
        if "DETACHED" in out:
            print("BG OK"); return
        time.sleep(3)
        chk = vm_sh(a.session, f"test -e {log} && echo LOG_EXISTS", timeout=30)      # did the job start although the answer was lost?
        if "LOG_EXISTS" in chk:
            print("BG OK (confirmed by log)"); return
        print(f"bg launch attempt {attempt}/3 not confirmed: {out.strip()[-120:]}", flush=True)
    print("BG FAILED")
    sys.exit(1)


TEXT_EXT = {".sh", ".py", ".json", ".txt", ".md"}


def lf_copy(path):
    """Windows editors write CRLF; bash on the VM then dies with `syntax error near unexpected token $'in\\r'`. Return a LF copy."""
    path = Path(path)
    if path.suffix.lower() not in TEXT_EXT:
        return path
    data = path.read_bytes()
    if b"\r\n" not in data:
        return path
    import tempfile
    tmp = Path(tempfile.mkdtemp()) / path.name
    tmp.write_bytes(data.replace(b"\r\n", b"\n"))
    return tmp


def cmd_put(a):
    remote = vm_path(a.remote)
    vm_sh(a.session, f"mkdir -p {os.path.dirname(remote) or '/content'}")   # upload 500s if the folder is missing
    out = colab(["upload", "-s", a.session, str(lf_copy(Path(a.local).resolve())), remote], timeout=3600)
    print("PUT OK" if "Uploaded" in out else f"PUT FAILED\n{out[-800:]}")


def cmd_putdir(a):
    """One upload for a whole folder (per-file uploads took 1-2 min each): tar.gz locally, extract on the VM."""
    import tarfile, tempfile
    src, remote = Path(a.local).resolve(), vm_path(a.remote)
    tgz = Path(tempfile.mkdtemp()) / "put.tgz"
    nfiles = 0
    with tarfile.open(tgz, "w:gz") as t:
        for f in sorted(src.rglob("*")):
            if f.is_file():
                t.add(lf_copy(f), arcname=str(f.relative_to(src)).replace("\\", "/")); nfiles += 1
    vm_sh(a.session, f"mkdir -p {remote}", timeout=30)
    out = colab(["upload", "-s", a.session, str(tgz), "/content/_putdir.tgz"], timeout=240, timeout_retries=1)
    if "Uploaded" not in out:
        sys.exit(f"PUTDIR FAILED (upload)\n{out[-800:]}")
    r = vm_sh(a.session, f"tar xzf /content/_putdir.tgz -C {remote} && find {remote} -type f | wc -l", timeout=60)
    n = r.strip().splitlines()[-1] if r.strip() else ""
    if not n.isdigit() or int(n) < nfiles:      # extraction failed / partial: never report OK
        sys.exit(f"PUTDIR FAILED: expected {nfiles} files on the VM, got {n!r}\n{r[-300:]}")
    vm_sh(a.session, "rm -f /content/_putdir.tgz", timeout=30)
    print(f"PUTDIR OK -> {remote} ({n} files)")


KEEPALIVE_S = 45        # a running `colab download` does not touch the VM heartbeat: ping the VM this often meanwhile (VM heartbeat is 5 min)


@contextlib.contextmanager
def vm_keepalive(name, every=None):
    """While the body runs (a `colab download`, which does NOT refresh the VM heartbeat), a daemon thread runs a trivial vm_sh every
    `every` s (vm_sh = heartbeat). Failures are ignored (never interrupt the download); it writes no .colab_got file (a ping is not a
    verified download); the thread is always stopped on exit, and a ping already in flight cannot delay the caller by more than ~2 s."""
    every = KEEPALIVE_S if every is None else every
    stop = threading.Event()

    def ping():
        while not stop.wait(every):
            try:
                vm_sh(name, "true", timeout=30, retry=0)
            except BaseException:
                pass

    th = threading.Thread(target=ping, name="vm-keepalive", daemon=True)
    th.start()
    try:
        yield th
    finally:
        stop.set()
        th.join(timeout=2)


def got_file(name):
    return HERE / f".colab_got_{name}.json"


def download_verified(session, remote, dst, expected_sha=None, timeout=90, tries=3):
    """Download one VM file (short timeout, retried: one hung call must not cost minutes), compare sha256 (the VM-side hash
    is passed in when known, else asked for), remember the time (the stop guard uses it). Returns the sha or exits."""
    import json
    dst = Path(dst); dst.parent.mkdir(parents=True, exist_ok=True)
    if not expected_sha:
        sha_out = vm_sh(session, f"sha256sum {remote}", timeout=60)
        expected_sha = next((l.split()[0] for l in sha_out.splitlines() if l.split() and len(l.split()[0]) == 64), None)
    last = ""
    with vm_keepalive(session):             # `colab download` never refreshes the VM heartbeat (3 x 108 s > the 5 min VM heartbeat): ping across ALL tries
        for t in range(1, tries + 1):
            dst.unlink(missing_ok=True)
            got = colab(["download", "-s", session, remote, str(dst.resolve())], timeout=timeout)
            if "Downloaded" in got and dst.exists():
                sha = hashlib.sha256(dst.read_bytes()).hexdigest()
                if sha == expected_sha:
                    got_file(session).write_text(json.dumps({"time": time.time(), "remote": remote}))
                    return sha
                last = f"sha256 mismatch {sha} != {expected_sha}"
            else:
                last = got[-300:]
            print(f"download retry {t}/{tries}: {last.strip()[:120]}", flush=True)
    sys.exit(f"GET FAILED after {tries} tries: {last}")


def cmd_get(a):
    sha = download_verified(a.session, vm_path(a.remote), a.local)
    print(f"GET OK {a.local} sha256 {sha}")


def cmd_getdir(a):
    """Tar a VM folder, download that one file (sha256 checked), extract locally."""
    import tarfile
    remote = vm_path(a.remote); dst = Path(a.local); dst.mkdir(parents=True, exist_ok=True)
    r = vm_sh(a.session, f"cd {remote} && tar czf /content/_getdir.tgz . && find . -type f | wc -l", timeout=900)
    if not r.strip().splitlines() or not r.strip().splitlines()[-1].isdigit():
        sys.exit("GETDIR FAILED (tar on VM)\n" + r[-400:])
    tgz = dst / "_getdir.tgz"
    sha = download_verified(a.session, "/content/_getdir.tgz", tgz)
    with tarfile.open(tgz) as t:
        t.extractall(dst, filter="data")
    tgz.unlink()
    print(f"GETDIR OK {remote} -> {dst} sha256 {sha} files={r.strip().splitlines()[-1]}")


def pack_timeout(size_bytes):
    """Download timeout for one pack: 90 s floor, then ~6 s per MB + 60 s (a 20 MB pack on a slow link needs more than 90 s)."""
    return int(max(90, float(size_bytes) / 1e6 * 6 + 60))


def cmd_getpacks(a):
    """Download /content/deliver/packs.txt entries (name sha256 bytes files) one by one: small files, short timeouts,
    each verified by sha256 and by reading the whole tar (CRC), then extracted to LOCAL_DIR."""
    import tarfile
    dst = Path(a.local); dst.mkdir(parents=True, exist_ok=True)
    done_f = dst / ".packs_done"           # idempotent: packs already fetched (name+sha) are skipped, so this can be polled
    done = set(done_f.read_text().split("\n")) if done_f.exists() else set()
    txt = vm_sh(a.session, "cat /content/deliver/packs.txt 2>/dev/null", timeout=45)
    packs = [l.split() for l in txt.splitlines() if len(l.split()) == 4 and l.split()[0].startswith("pack_")]
    if not packs and not a.partial:
        sys.exit("GETPACKS FAILED: no packs.txt entries\n" + txt[-300:])
    total = new = 0
    for name, sha, size, n in packs:
        total += 1
        if f"{name} {sha}" in done:
            continue
        tgz = dst / name
        download_verified(a.session, f"/content/deliver/{name}", tgz, expected_sha=sha, timeout=pack_timeout(size))
        with tarfile.open(tgz) as t:        # reads every member: CRC check of the whole archive
            members = t.getmembers(); t.extractall(dst, filter="data")
        tgz.unlink(); new += 1
        done.add(f"{name} {sha}"); done_f.write_text("\n".join(sorted(done)))
        print(f"pack {name} OK ({len(members)} files, {int(size)/1e6:.1f} MB)", flush=True)
    print(f"GETPACKS OK packs={total} new={new} -> {dst}")


WAIT_NOLOG_S = 100


def cmd_wait(a):
    """Poll a VM log until MARKER appears (exit 0); exit 1 on FAIL pattern or timeout. Each poll is also a heartbeat."""
    log = vm_path(a.log); t0, last = time.time(), None
    while time.time() - t0 < a.timeout_min * 60:
        if time.time() - t0 > WAIT_NOLOG_S and last is not None and "No such file" in last and not getattr(a, "_seen", False):
            sys.exit(f"WAIT FAILED: {a.log} still does not exist after {WAIT_NOLOG_S:.0f} s (the job never started)")
        out = vm_sh(a.session, f"tail -n {a.tail} {log} 2>&1 | cut -c1-200; echo __N__; grep -c -a -F -e '{a.marker}' {log} 2>/dev/null; "
                    f"grep -c -a -E -e '{a.fail}' {log} 2>/dev/null", timeout=45)
        head, _, rest = out.partition("__N__")
        nums = [l.strip() for l in rest.splitlines() if l.strip().isdigit()]
        ok, bad = (int(nums[0]), int(nums[1])) if len(nums) >= 2 else (0, 0)
        if head.strip() != last:
            print(head.strip(), flush=True); last = head.strip()
        if ok:
            print(f"WAIT OK ({a.marker}) after {(time.time()-t0)/60:.1f} min"); return
        if bad:
            sys.exit(f"WAIT FAILED: found /{a.fail}/ in {a.log}")
        time.sleep(a.every)
    sys.exit(f"WAIT TIMEOUT after {a.timeout_min} min")


def unsaved_on_vm(name):
    """Files under /content/deliver newer than the last verified download (the stop guard)."""
    import json
    ts = 0
    if got_file(name).exists():
        ts = int(json.loads(got_file(name).read_text())["time"]) - 5
    out = vm_sh(name, f"find /content/deliver -type f -newermt @{ts} 2>/dev/null | head -5", timeout=120)
    return [l for l in out.splitlines() if l.startswith("/content/deliver")]


def cmd_fuse(a):
    """Rescue fuse: restart the local watchdog so it stops the VM at the latest after --min minutes (and when idle that long).
    The VM-side watchdog already stops it 5 min after the last call (heartbeat), so an abandoned rescue VM cannot live on."""
    stop_local_watchdog(a.session)
    start_local_watchdog(argparse.Namespace(session=a.session, local_max_min=a.min, local_idle_min=a.min, local_interval=60))


def cmd_stop(a):
    if not a.force:
        left = unsaved_on_vm(a.session)
        if left:
            sys.exit("STOP REFUSED: /content/deliver 有比上次驗證下載更新的檔案:\n  " + "\n  ".join(left)
                     + "\n先用 get/getdir 下載（會比對 sha256），或確定不要了再加 --force。")
    if hf_marker(a.session).exists():     # token removal is only tidiness (stopping the VM wipes it) and can hang: short limit
        try:
            subprocess.run([sys.executable, str(HF_HELPER), "remove", "-s", a.session], timeout=45)
        except subprocess.TimeoutExpired:
            print("HF token removal timed out (45 s) - stopping the VM anyway")
        hf_marker(a.session).unlink(missing_ok=True)
    print(colab(["stop", "-s", a.session]).strip()[-300:])
    stop_local_watchdog(a.session)
    print("\n".join(colab(["usage"]).strip().splitlines()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start"); p.add_argument("--gpu", default="L4"); p.add_argument("--no-hf", action="store_true"); p.set_defaults(f=cmd_start)
    p.add_argument("--vm-max-min", type=float, default=210); p.add_argument("--vm-hb-min", type=float, default=20)
    p.add_argument("--local-max-min", type=float, default=180); p.add_argument("--local-idle-min", type=float, default=15)
    p.add_argument("--local-interval", type=float, default=120); p.add_argument("--no-local-watchdog", action="store_true")
    p = sub.add_parser("sh"); p.add_argument("cmd"); p.add_argument("--timeout", type=int, default=180); p.set_defaults(f=cmd_sh)
    p = sub.add_parser("bg"); p.add_argument("cmd"); p.add_argument("log"); p.set_defaults(f=cmd_bg)
    p = sub.add_parser("put"); p.add_argument("local"); p.add_argument("remote"); p.set_defaults(f=cmd_put)
    p = sub.add_parser("get"); p.add_argument("remote"); p.add_argument("local"); p.set_defaults(f=cmd_get)
    p = sub.add_parser("putdir"); p.add_argument("local"); p.add_argument("remote"); p.set_defaults(f=cmd_putdir)
    p = sub.add_parser("getdir"); p.add_argument("remote"); p.add_argument("local"); p.set_defaults(f=cmd_getdir)
    p = sub.add_parser("getpacks"); p.add_argument("local"); p.add_argument("--partial", action="store_true", help="no packs yet is not an error"); p.set_defaults(f=cmd_getpacks)
    p = sub.add_parser("wait"); p.add_argument("log"); p.add_argument("marker"); p.add_argument("--fail", default="FAILED|Traceback")
    p.add_argument("--timeout-min", type=float, default=30); p.add_argument("--every", type=float, default=20)
    p.add_argument("--tail", type=int, default=3); p.set_defaults(f=cmd_wait)
    p = sub.add_parser("fuse"); p.add_argument("--min", type=float, default=12); p.set_defaults(f=cmd_fuse)
    p = sub.add_parser("stop"); p.add_argument("--force", action="store_true"); p.set_defaults(f=cmd_stop)
    for sp in sub.choices.values():
        sp.add_argument("-s", "--session", required=True)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
