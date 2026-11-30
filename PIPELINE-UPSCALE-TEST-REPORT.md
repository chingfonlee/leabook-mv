# upscale_book.py test report (2026-11-27)

Book: the-place-i-want-to-go-back-to-isnt-called-home. Baseline: no colab sessions, 516.27 units.

## Results
| check | result |
|---|---|
| `--check-watchdog` | SELFTEST OK (all PASS) |
| `--dry-run` (normal) | OK: 18 existing inputs identical to fresh build, out/ NON-EMPTY noted, no Colab call |
| `--probe --dry-run` | OK: picks p02/p07/p15 (smallest/median/largest), writes only probe/in |
| A: `--probe --session uptest-a` | PASS. START_OK, `VMWD THREAD_STARTED`, `LOCAL WATCHDOG pid=3584`, "watchdogs verified" (VM thread alive, heartbeat advancing, pid file ok, pid alive), install + model sha256 ok, putdir 3 files, UPSCALE_DONE n=3, getdir sha256 ok (6 files), sheet.png written, STOP CONFIRMED. Afterwards: `colab sessions` empty, pid file gone, no uptest process. |
| A: out/ untouched | PASS. 18 files, mtime/size digest and manifest.json md5 identical before/after; only probe/ changed. |
| B: `--inject-fail after-start`, session uptest-b | PASS. START_OK + both watchdog lines, then `CRASH RuntimeError: injected failure`, finally stopped VM, STOP CONFIRMED (pid 2496 gone, pid file removed, session gone), exit code 1. `colab sessions` empty afterwards. |

## Units
- A: 516.27 -> 516.19 (0.08)
- B: 516.19 -> 516.19 (0.0 shown; rounding, VM lived under a minute)
- Total about 0.08. Final balance 516.19, active assignments 0.

## Code change (only one)
`tools/pipeline/upscale_book.py`: added hidden flag `--inject-fail after-start` (help suppressed) and a 2-line raise in `run_colab` right after the start/pid capture. Original copy saved at `%TEMP%\upscale_book.py.orig`. No bugs found requiring fixes.

## Observations (not fixed)
1. GPU is L4, not T4: colab_l4.py `start` defaults `--gpu L4` and upscale_book does not pass `--gpu`; docs say T4. Works (VRAM 0.76 GB, ~5-6 s per 786px crop). Decide whether doc or script should change.
2. `plan_all` in probe mode creates a leaked `tempfile.mkdtemp()` directory with full-size crops each run (never removed).
3. `--probe --dry-run` still deletes and rebuilds `probe/` (including an earlier sheet.png); harmless but not strictly read-only.
4. `wait(... fail="FAILED|Traceback|Error")` for UPSCALE_DONE could false-trigger on any log line containing "Error"; not hit here.
5. Only one probe-mode image shown in log tail (p02 line cut by the 1500-char tail); all 3 done (n=3).
6. Non-probe real path (finalize, 4x/2blend, S8 verify, --force archive) still has NOT run on Colab; only the probe path and failure path were exercised.

## Cleanup
Nothing left running: no sessions, no `.colab_watchdog_*.pid` files, no uptest processes. No book, 02-mv, 03-mv-out, out/ or status.json modified (only `_hires_stage/<book>/probe/` was written).

## Resolved (2026-11-27, second pass)
1. GPU L4 vs T4: RESOLVED in script: `--gpu T4` always passed, `Tesla T4` asserted after start. Real run: "Tesla T4, 15360 MiB" (colab sessions showed Hardware: T4). Docs say T4-only.
2. Leaked mkdtemp: RESOLVED. 3. `--probe --dry-run` deleting probe/: RESOLVED (dry run writes nothing). 4. `Error` regex: RESOLVED.
5. (log tail cut) unchanged, cosmetic. 6. Non-probe real path: NOW TESTED on a scratch copy (`--stage-root`, fake book `uptest-book`, 3 crops of the-place, 4x):
   - run 1 `--session uptest-c --inject-fail download`: T4, both watchdogs verified (incl. local log start line, pid command line, VM log `start pid=<kernel pid>`), install with sha256 before load, putdir, UPSCALE_DONE n=3, copy to /content/deliver, tar 16.1 MB, injected download failure -> `VM KEPT`, fuse 20 min, rescue command printed, exit 5; plain `colab_l4 stop` was REFUSED by its guard (3 files listed).
   - run 2 `--resume uptest-c`: size-scaled download (130 s x3), sha256 + 3 files, sizes = input*4, STOP CONFIRMED (own pid gone, pid file gone, session gone, no own process), then finalize (`out_new` -> `out`), size check OK, scratch S8 skipped.
   - After: `colab sessions` empty, no `.colab_watchdog_*.pid`, no process with `-s uptest-c`. Units 516.19 -> 516.13 (0.06).
   - `--check-watchdog` SELFTEST OK (43 checks); `--dry-run` real book OK, `--probe --dry-run` writes nothing; S8 verify PASS on all six real books (read-only). No book, 02-mv, 03-mv-out, existing out/ or status.json touched.
