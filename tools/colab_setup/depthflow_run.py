"""VM-side driver for a whole book (system python3, stdlib only). Called by depthflow_book.sh run.
  1. depth maps for every shot, model loaded once            (depthflow_depth.py)
  2. one clean subprocess per shot (fresh EGL context, no model load), PAR in parallel, skip-existing, 2 tries each
  3. results packed AS THEY FINISH into <=PACK_MB tgz files /content/deliver/pack_NN.tgz; /content/deliver/packs.txt gets one line
     "name sha256 bytes files" appended per pack (pack written as .tmp then renamed, packs.txt rewritten atomically), so the local
     side can start downloading the first pack while the rest is still rendering (fail-fast, nothing finished is ever lost).
Prints "[done] idx secs" per shot, "ALL_DONE" at the end or "FAILED ..." (exit 1)."""
import csv, hashlib, os, subprocess, sys, tarfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

H = Path(os.environ.get("DF_H", "/content/colab_setup")); PY = os.environ.get("DF_PY", "/content/venv-depthflow/bin/python")
BOOK = Path(os.environ.get("DF_BOOK", "/content/book")); DELIVER = Path(os.environ.get("DF_DELIVER", "/content/deliver"))
OUT = DELIVER / "depth"      # (the env overrides exist so tools/colab_preflight.py can run this driver locally with stub scripts)
PAR = int(os.environ.get("PAR", "3")); PACK_MB = float(os.environ.get("PACK_MB", "20"))
jobs = list(csv.reader(open(BOOK / "jobs.tsv", encoding="utf-8"), delimiter="\t"))
if not jobs:
    print("FAILED jobs.tsv empty"); sys.exit(1)
OUT.mkdir(parents=True, exist_ok=True)
t0 = time.time()

r = subprocess.run([PY, "-X", "utf8", str(H / "depthflow_depth.py"), str(BOOK / "shots"), str(BOOK / "depth")], capture_output=True, text=True)
print((r.stdout.strip().splitlines() or [""])[-1]);
if r.returncode:
    print("FAILED depth stage:", r.stderr[-400:]); sys.exit(1)


LOCK = threading.Lock(); PENDING = []; PACKED = []; LINES = []


def flush_pack(force=False):
    """Pack finished clips once they reach PACK_MB (or everything left when force). Caller must hold LOCK."""
    global PENDING
    size = sum(f.stat().st_size for f in PENDING)
    if not PENDING or (size < PACK_MB * 1e6 and not force):
        return
    name = f"pack_{len(LINES) + 1:02d}.tgz"; tmp = DELIVER / (name + ".tmp")
    with tarfile.open(tmp, "w:gz", compresslevel=1) as t:
        for f in PENDING:
            t.add(f, arcname=f.name)
    sha = hashlib.sha256(tmp.read_bytes()).hexdigest()
    os.replace(tmp, DELIVER / name)
    LINES.append(f"{name} {sha} {(DELIVER / name).stat().st_size} {len(PENDING)}")
    (DELIVER / "packs.txt.tmp").write_text("\n".join(LINES) + "\n"); os.replace(DELIVER / "packs.txt.tmp", DELIVER / "packs.txt")
    print(f"[pack] {name} {len(PENDING)} clips", flush=True)
    PENDING = []


def shot(row):
    idx, img, dur, fps, dx, dy, zin, ssaa, strength = row[:9]
    out = OUT / f"shot_{int(idx):02d}.mp4"
    done_before = out.exists() and out.stat().st_size > 0
    if not done_before:
        tmp = out.with_suffix(".part.mp4"); ok = False
        for _ in range(2):
            s = time.time()
            npy = str(BOOK / "depth" / f"shot_{int(idx):02d}.npy")
            spec = row[9] if len(row) > 9 and row[9] else None          # optional camera spec (camera_planner.py)
            cmd = ([PY, "-X", "utf8", str(H / "depthflow_choreo_shot.py"), img, str(tmp), dur, fps, spec, ssaa, npy] if spec else
                   [PY, "-X", "utf8", str(H / "depthflow_shot.py"), img, str(tmp), dur, fps, dx, dy, zin, ssaa, strength, npy])
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
                tmp.rename(out); ok = True; print(f"[done] {idx} {time.time()-s:.0f}s", flush=True); break
            print(f"retry shot {idx}: {(p.stderr or p.stdout)[-300:]}", flush=True); tmp.unlink(missing_ok=True)
        if not ok:
            return idx, "FAILED"
    with LOCK:
        PENDING.append(out); flush_pack()
    return idx, "skipped" if done_before else "ok"


with ThreadPoolExecutor(PAR) as ex:
    res = list(ex.map(shot, jobs))
bad = [i for i, s in res if s == "FAILED"]
if bad:
    print("FAILED shots", bad); sys.exit(1)
with LOCK:
    flush_pack(force=True)
print(f"rendered={sum(s == 'ok' for _, s in res)} skipped={sum(s == 'skipped' for _, s in res)} total_sec={time.time()-t0:.0f}", flush=True)
print(f"packed {sum(int(l.split()[3]) for l in LINES)} clips into {len(LINES)} pack(s)")
print("ALL_DONE")
