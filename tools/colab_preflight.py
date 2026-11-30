#!/usr/bin/env python3
"""Zero-compute pre-flight for the Colab book pipeline (runs in about a second, costs no units, never touches Colab).

  python -X utf8 tools/colab_preflight.py        (colab_depthflow_book.py runs it before it starts a VM and aborts if it fails)

Checks: 1) every tools/*.py and tools/colab_setup/*.py compiles, every *.sh passes `bash -n`
        2) the real VM-side driver depthflow_run.py runs locally with stub render scripts (jobs.tsv parsing, parallel shots,
           skip-existing, incremental packing, packs.txt) with a tiny pack size so several packs are produced
        3) the real local download code (colab_l4.cmd_getpacks / download_verified) pulls those packs from a fake VM: sha256 check,
           tar CRC read, extraction, idempotent second call, a tampered pack must be REJECTED, a lost/hung call must be retried
It exists because a code change that was never executed once (a wrong function signature) cost a finished render."""
import argparse, hashlib, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def fail(msg):
    print(f"PREFLIGHT FAILED: {msg}", flush=True)
    return False


def check_syntax():
    for f in list(HERE.glob("*.py")) + list((HERE / "colab_setup").glob("*.py")):
        try:
            compile(f.read_text(encoding="utf-8"), str(f), "exec")      # syntax only, writes nothing
        except SyntaxError as e:
            return fail(f"syntax error in {f.name}: {e}")
    bash = shutil.which("bash")
    for f in (HERE / "colab_setup").glob("*.sh"):
        data = f.read_bytes()
        if bash:
            r = subprocess.run([bash, "-n"], input=data.replace(b"\r\n", b"\n"), capture_output=True)
            if r.returncode:
                return fail(f"bash -n {f.name}: {r.stderr.decode(errors='replace')[:200]}")
    return True


def make_job_dir(tmp, n=7):
    book, h = tmp / "book", tmp / "H"
    (book / "shots").mkdir(parents=True); h.mkdir()
    rows = []
    for i in range(n):
        (book / "shots" / f"shot_{i:02d}.png").write_bytes(b"png")
        row = [i, book / "shots" / f"shot_{i:02d}.png", "3.0", 60, 0, 1, 1, 2.0, 1.0]
        if i % 2:                                        # odd shots carry a camera spec (--camera path -> choreo script)
            spec = book / f"spec_{i:02d}.json"; spec.write_text('{"move": "push_in"}'); row.append(spec)
        rows.append("\t".join(map(str, row)))
    (book / "jobs.tsv").write_text("\n".join(rows) + "\n")
    (h / "depthflow_choreo_shot.py").write_text(
        "import sys, os, pathlib, json\nout = pathlib.Path(sys.argv[2])\nassert json.loads(pathlib.Path(sys.argv[5]).read_text())['move']\n"
        "assert pathlib.Path(sys.argv[7]).exists(), 'depth map missing'\nout.write_bytes(os.urandom(1500))\nprint('SHOT_OK')\n")
    (h / "depthflow_depth.py").write_text(
        "import sys, pathlib\nsrc, dst = map(pathlib.Path, sys.argv[1:3]); dst.mkdir(parents=True, exist_ok=True)\n"
        "for f in src.glob('shot_*.png'): (dst / (f.stem + '.npy')).write_bytes(b'npy')\nprint('DEPTH_OK stub')\n")
    (h / "depthflow_shot.py").write_text(
        "import sys, os, pathlib\nout = pathlib.Path(sys.argv[2])\nassert pathlib.Path(sys.argv[10]).exists(), 'depth map missing'\n"
        "out.write_bytes(os.urandom(1500))\nprint('SHOT_OK')\n")
    return book, h


def check_driver_and_download(tmp):
    import colab_l4
    book, h = make_job_dir(tmp)
    deliver = tmp / "vm_deliver"
    env = {**os.environ, "DF_H": str(h), "DF_PY": sys.executable, "DF_BOOK": str(book), "DF_DELIVER": str(deliver),
           "PACK_MB": "0.004", "PAR": "3"}                                   # 4 kB packs -> several packs from 1.5 kB clips
    r = subprocess.run([sys.executable, str(HERE / "colab_setup" / "depthflow_run.py")], env=env, capture_output=True, text=True)
    if r.returncode or "ALL_DONE" not in r.stdout:
        return fail("depthflow_run.py stub run:\n" + (r.stdout + r.stderr)[-600:])
    lines = [l.split() for l in (deliver / "packs.txt").read_text().splitlines()]
    if len(lines) < 2 or sum(int(l[3]) for l in lines) != 7:
        return fail(f"expected >=2 packs holding 7 clips, packs.txt = {lines}")
    r2 = subprocess.run([sys.executable, str(HERE / "colab_setup" / "depthflow_run.py")], env=env, capture_output=True, text=True)
    if r2.returncode or "rendered=0 skipped=7" not in r2.stdout:
        return fail("skip-existing re-run did not skip everything:\n" + r2.stdout[-300:])

    # ---- fake VM for the real download code
    state = {"hang_once": True, "calls": []}

    def fake_vm_sh(session, cmd, timeout=45, retry=2):
        state["calls"].append(cmd)
        if "packs.txt" in cmd:
            return (deliver / "packs.txt").read_text()
        raise AssertionError(f"unexpected vm_sh: {cmd}")

    def fake_colab(args, inp=None, timeout=180, timeout_retries=0):
        if args[0] == "download":
            if state["hang_once"]:                      # first download call "never returns"
                state["hang_once"] = False
                return "LOCAL_TIMEOUT"
            shutil.copy(deliver / Path(args[3]).name, args[4])
            return "Downloaded"
        raise AssertionError(f"unexpected colab call: {args}")

    real = (colab_l4.vm_sh, colab_l4.colab, colab_l4.got_file)
    colab_l4.vm_sh, colab_l4.colab = fake_vm_sh, fake_colab
    colab_l4.got_file = lambda name: tmp / "got.json"
    try:
        out = tmp / "local_out"
        ns = argparse.Namespace(session="pf", local=str(out), partial=False)
        colab_l4.cmd_getpacks(ns)
        got = sorted((out / "depth").glob("*.mp4")) if (out / "depth").exists() else sorted(out.glob("shot_*.mp4"))
        if len(got) != 7:
            return fail(f"getpacks extracted {len(got)} clips, expected 7")
        before = {p.name: p.stat().st_mtime for p in got}
        colab_l4.cmd_getpacks(ns)                       # idempotent: nothing new to fetch
        if {p.name: p.stat().st_mtime for p in got} != before:
            return fail("second getpacks changed files")
        # tampered pack must be rejected (3 tries, then exit)
        first = deliver / lines[0][0]
        data = bytearray(first.read_bytes()); data[len(data) // 2] ^= 0xFF; first.write_bytes(bytes(data))
        (out / ".packs_done").unlink()
        try:
            colab_l4.cmd_getpacks(argparse.Namespace(session="pf", local=str(tmp / "tamper_out"), partial=False))
            return fail("a tampered pack was accepted")
        except SystemExit:
            pass
    finally:
        colab_l4.vm_sh, colab_l4.colab, colab_l4.got_file = real
    return True


def check_orchestrator_logic():
    """The orchestrator's own parsing/branching, with `run` faked: log-state detection and the fetch helper."""
    import colab_depthflow_book as b
    real = b.run
    logs = (("[done] 3 12s", "[done] 4 9s", "0", "0", "running"), ("packed 3 clips into 1 pack(s)", "ALL_DONE", "1", "0", "done"),
            ("FAILED shot 4", "0", "1", "failed"))
    try:
        for *lines, want in logs:
            fake = "\n".join(lines) + "\n"
            b.run = lambda args, check=True, tail=None, _f=fake: _f
            got, last = b.vm_log_state("x", "/content/book_run.log")
            if got != want:
                return fail(f"vm_log_state parsed {got!r} for a {want!r} log")
        calls = []
        b.run = lambda args, check=True, tail=None: calls.append(list(args)) or ""
        b.fetch("x", "out", partial=True)
        if not calls or "getpacks" not in calls[0] or "--partial" not in calls[0]:
            return fail("fetch did not call getpacks --partial")
    finally:
        b.run = real
    return True


def check_bg_and_wait():
    """cmd_bg must survive a lost launch answer and must FAIL (non-zero) when the job never started; cmd_wait must give up fast
    when the log never appears (the run that wasted minutes polling a log that did not exist)."""
    import colab_l4
    real = (colab_l4.colab, colab_l4.vm_sh, colab_l4.WAIT_NOLOG_S, time.sleep)
    real_sleep = time.sleep
    time.sleep = lambda s: None
    ns = argparse.Namespace(session="pf", cmd="echo hi", log="/content/x.log")
    try:
        colab_l4.colab = lambda *a, **k: "Executed"                      # launch answer lost (no DETACHED)
        colab_l4.vm_sh = lambda *a, **k: "LOG_EXISTS"                    # ...but the job did start
        colab_l4.cmd_bg(ns)
        colab_l4.vm_sh = lambda *a, **k: ""                              # ...and the job never started
        try:
            colab_l4.cmd_bg(ns)
            return fail("cmd_bg reported success for a job that never started")
        except SystemExit as e:
            if e.code != 1:
                return fail(f"cmd_bg exit code {e.code!r}, expected 1")
        colab_l4.WAIT_NOLOG_S = 0.05
        time.sleep = lambda s: real_sleep(0.06)
        colab_l4.vm_sh = lambda *a, **k: "tail: cannot open '/content/x.log': No such file or directory\n__N__\n0\n0\n"
        try:
            colab_l4.cmd_wait(argparse.Namespace(session="pf", log="/content/x.log", marker="ALL_DONE", fail="FAILED", timeout_min=5, every=0, tail=3))
            return fail("cmd_wait did not give up on a log that never appears")
        except SystemExit:
            pass
    finally:
        colab_l4.colab, colab_l4.vm_sh, colab_l4.WAIT_NOLOG_S, time.sleep = real
    return True


def run_preflight(verbose=True):
    tmp = Path(tempfile.mkdtemp(prefix="preflight_"))
    try:
        ok = check_syntax() and check_driver_and_download(tmp) and check_orchestrator_logic() and check_bg_and_wait()
    except Exception as e:                              # any bug in the chain is exactly what we want to catch here
        import traceback
        ok = fail("exception in the chain:\n" + traceback.format_exc()[-800:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if ok and verbose:
        print("PREFLIGHT OK (syntax, VM driver with stubs, packing, verified/idempotent/tamper-proof/retried download)", flush=True)
    return ok


if __name__ == "__main__":
    sys.exit(0 if run_preflight() else 1)
