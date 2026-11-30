#!/usr/bin/env python3
"""本地 watchdog（第 B 層）：獨立背景程序，關掉 Claude 對話也會繼續跑，確保 Colab VM 會被關掉。

由 `tools/colab_l4.py start` 自動以分離程序啟動；`colab_l4.py stop` 會結束它。也可手動：
    pythonw tools/colab_watchdog.py -s NAME [--max-min 180] [--idle-min 15] [--interval 120]
每 --interval 秒檢查一次：
  - session 已經不在 `colab sessions` → 結束自己
  - 超過 --max-min，或 GPU 使用率 0、沒有 GPU 程序、沒有 bg 工作 連續 --idle-min 分鐘
    → 先嘗試下載 /content/out* 打包的 tar 到 tools/.watchdog_salvage/，再 `colab stop`（失敗會重試），最後用 `colab sessions` 確認
執行期間呼叫 SetThreadExecutionState 讓 Windows 不進入睡眠。log：tools/.colab_watchdog.log
本檔的檢查不會更新 VM 上的心跳（心跳只代表 Claude 這端還在用）。
"""
import argparse, os, re, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from colab_l4 import colab, HF_HELPER  # noqa: E402

LOG = HERE / ".colab_watchdog.log"
SALVAGE_DIR = HERE / ".watchdog_salvage"


def log(name, msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{name} pid={os.getpid()}] {msg}\n")


def keep_awake(on):
    if os.name != "nt":
        return
    import ctypes
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))


def session_alive(name):
    out = colab(["sessions"], timeout=120)
    if "LOCAL_TIMEOUT" in out or "rror" in out and "No active sessions" not in out:
        return None                      # unknown (network/auth problem)
    # rows look like "[wdt1] ..." — match the name as a whole token, brackets or not
    return re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w.-])", out) is not None


PROBE = r"""
import subprocess, glob, os
g = subprocess.run("nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader,nounits; echo ---; "
                   "nvidia-smi --query-compute-apps=pid --format=csv,noheader", shell=True, capture_output=True, text=True).stdout
util, _, apps = g.partition('---')
jobs = 0
for f in glob.glob('/content/.bgjobs/*'):
    try:
        os.kill(int(os.path.basename(f)), 0); jobs += 1
    except Exception:
        pass
print(f"PROBE util={util.strip() or '?'} apps={len(apps.split())} jobs={jobs}")
"""


def probe(name):
    """Returns True if the VM looks idle, False if busy, None if unreachable."""
    out = colab(["exec", "-s", name], inp=PROBE, timeout=120)
    line = next((l for l in out.splitlines() if l.startswith("PROBE ")), None)
    if not line:
        return None, out.strip()[-200:]
    kv = dict(p.split("=", 1) for p in line.split()[1:])
    idle = kv["util"] in ("0", "0 %") and kv["apps"] == "0" and kv["jobs"] == "0"
    return idle, line


def salvage(name):
    # /content/deliver (DepthFlow clips) is added when there is no out* or it holds packs.txt; S8 copies out* into deliver, so there out* alone stays.
    code = ("import subprocess,glob,os\nouts=[p for p in glob.glob('/content/out*')]\nextra=[]\n"
            "d='/content/deliver'\n"
            "if os.path.isdir(d) and (not outs or os.path.exists(d+'/packs.txt')): outs.append(d); extra=['--exclude=pack_*.tgz']\n"
            "if outs: subprocess.run(['tar','czf','/content/watchdog_salvage.tgz',*extra,*outs])\n"
            "print('SALVAGE', os.path.exists('/content/watchdog_salvage.tgz'))\n")
    out = colab(["exec", "-s", name], inp=code, timeout=900)
    if "SALVAGE True" not in out:
        log(name, "salvage: nothing to download")
        return
    SALVAGE_DIR.mkdir(exist_ok=True)
    dst = SALVAGE_DIR / f"{name}_{time.strftime('%Y%m%d_%H%M%S')}.tgz"
    got = colab(["download", "-s", name, "/content/watchdog_salvage.tgz", str(dst)], timeout=3600)
    log(name, f"salvage: {'saved ' + str(dst) if dst.exists() else 'download failed ' + got[-200:]}")


def shutdown(name, reason):
    log(name, f"SHUTDOWN: {reason}")
    try:
        salvage(name)
    except Exception as e:  # noqa: BLE001
        log(name, f"salvage error {e}")
    subprocess.run([sys.executable, str(HF_HELPER), "remove", "-s", name], capture_output=True, timeout=300)
    for attempt in range(1, 11):
        out = colab(["stop", "-s", name], timeout=300).strip()
        log(name, f"colab stop #{attempt}: {out[-200:]!r}")
        time.sleep(10)
        if session_alive(name) is False:
            log(name, "confirmed gone in `colab sessions`")
            return True
        time.sleep(30 * attempt)         # auth/network trouble → back off and retry
    log(name, "GAVE UP after 10 stop attempts — check `colab sessions` by hand")
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-s", "--session", required=True)
    ap.add_argument("--max-min", type=float, default=180)
    ap.add_argument("--idle-min", type=float, default=15)
    ap.add_argument("--interval", type=float, default=120)
    a = ap.parse_args()
    name, t0, idle_since, unknown = a.session, time.time(), None, 0
    log(name, f"start max_min={a.max_min} idle_min={a.idle_min} interval={a.interval}")
    keep_awake(True)
    try:
        while True:
            time.sleep(a.interval)
            alive = session_alive(name)
            if alive is False:
                log(name, "session gone — exiting")
                return
            if (time.time() - t0) / 60 > a.max_min:
                shutdown(name, f"max time {a.max_min} min"); return
            idle, info = probe(name)
            if idle is None:
                unknown += 1
                log(name, f"probe failed ({unknown}): {info}")
                continue
            unknown = 0
            if idle:
                idle_since = idle_since or time.time()
                if (time.time() - idle_since) / 60 >= a.idle_min:
                    shutdown(name, f"idle {a.idle_min} min ({info})"); return
            else:
                idle_since = None
    except Exception as e:  # noqa: BLE001
        log(name, f"CRASH {type(e).__name__}: {e} — stopping VM to be safe")
        shutdown(name, "watchdog crash")
    finally:
        keep_awake(False)
        pid = HERE / f".colab_watchdog_{name}.pid"
        if pid.exists() and pid.read_text().strip() == str(os.getpid()):
            pid.unlink()


if __name__ == "__main__":
    main()
