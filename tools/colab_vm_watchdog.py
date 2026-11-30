#!/usr/bin/env python3
"""VM 內 watchdog（第 C 層）：在 Colab VM 上自己關機，不依賴本地電腦。

由 `tools/colab_l4.py start` 上傳到 /content/colab_vm_watchdog.py 並啟動，不需要手動跑。
觸發條件（任一）：
  - 開機後超過硬性時限（--max-min，預設 210 分鐘 = 3.5 小時）
  - /content/.heartbeat 超過 --hb-min 分鐘（預設 20）沒更新；colab_l4.py 每次 sh/bg/put/get 都會更新它
關機前：把 /content/out*（以及 DepthFlow 的 /content/deliver）打包成 /content/watchdog_salvage.tgz（有的話），log 寫到 /content/watchdog.log。

兩種執行方式：
  python3 colab_vm_watchdog.py --mode proc ...   # 獨立背景程序
  在 kernel 裡 exec 本檔後呼叫 start_thread(...)  # kernel 內的 daemon 執行緒（runtime.unassign 需要 kernel）
"""
import glob, os, subprocess, sys, threading, time

LOG = "/content/watchdog.log"
HB = "/content/.heartbeat"
SALVAGE = "/content/watchdog_salvage.tgz"


def log(tag, msg):
    with open(LOG, "a") as f:
        f.write(f"{time.strftime('%H:%M:%S')} [{tag}] {msg}\n")


def salvage(tag):
    outs = [p for p in glob.glob("/content/out*") if os.path.exists(p)]
    extra = []
    d = "/content/deliver"      # DepthFlow clips; S8 copies out* into deliver, so deliver is added only if there is no out* or it holds packs.txt
    if os.path.isdir(d) and (not outs or os.path.exists(d + "/packs.txt")):
        outs.append(d); extra = ["--exclude=pack_*.tgz"]     # packs are subsets of deliver/depth: don't ship the data twice
    if not outs:
        return
    r = subprocess.run(["tar", "czf", SALVAGE, *extra, *outs], capture_output=True, text=True)
    log(tag, f"salvage {SALVAGE} rc={r.returncode} {r.stderr[-200:]}")


def shutdown(tag, reason):
    log(tag, f"SHUTDOWN: {reason}")
    salvage(tag)
    try:
        from google.colab import runtime
        runtime.unassign()
        log(tag, "runtime.unassign() returned without error")
    except BaseException as e:  # noqa: BLE001 — record whatever happens
        log(tag, f"runtime.unassign() failed: {type(e).__name__}: {e}")


def loop(max_min=210.0, hb_min=20.0, tag="thread", poll=20):
    t0 = time.time()
    if not os.path.exists(HB):
        open(HB, "w").close()
    log(tag, f"start pid={os.getpid()} max_min={max_min} hb_min={hb_min}")
    while True:
        now = time.time()
        if now - t0 > max_min * 60:
            reason = f"hard limit {max_min} min"
        elif now - os.path.getmtime(HB) > hb_min * 60 if os.path.exists(HB) else False:
            reason = f"no heartbeat for {hb_min} min"
        else:
            time.sleep(poll)
            continue
        shutdown(tag, reason)
        time.sleep(120)          # unassign worked → VM is gone before this; otherwise retry every 2 min
        log(tag, "still alive after shutdown attempt; retrying")


def start_thread(max_min=210.0, hb_min=20.0):
    """Call inside the Colab kernel (via `colab exec`). Idempotent per kernel."""
    for t in threading.enumerate():
        if t.name == "colab_vm_watchdog":
            return "ALREADY_RUNNING"
    threading.Thread(target=loop, args=(max_min, hb_min, "thread"), name="colab_vm_watchdog", daemon=True).start()
    return "THREAD_STARTED"


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-min", type=float, default=210.0)
    ap.add_argument("--hb-min", type=float, default=20.0)
    ap.add_argument("--mode", default="proc")
    a = ap.parse_args()
    loop(a.max_min, a.hb_min, a.mode)
