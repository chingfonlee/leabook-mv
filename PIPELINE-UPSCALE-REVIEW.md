# S8 upscale review (read-only reviewer)

Files: tools/pipeline/upscale_book.py (U), verify/s8_upscale.py (V), config.py, pipeline.py, tools/colab_setup/*, tools/colab_l4.py (L4, read for context), skill leabook-mv-pipeline.
Ran: `upscale_book.py --check-watchdog` -> SELFTEST OK; `pipeline.py --dry-run verify bouncing-jumping-me --stage S8` -> PASS 23/23.

## 1. VM left running / watchdog cleanup
Good: `started=True` is set before start; every path after it (Abort, Exception, KeyboardInterrupt, SystemExit from colab_l4.colab's `sys.exit`) reaches `finally`. Preflight failures raise SystemExit before anything is started. START_FAILED retries stop the same name. A pid file is killed by `stop_and_confirm` even when `pid` is None.

- MUST-FIX U:444-473 / 663: `stop_and_confirm` is not itself exception-safe. `colab_cli` can raise `Abort` ("colab not found") or `subprocess.TimeoutExpired` (120 s) and `l4(... stop)` runs with `timeout=None` (U:132-133, can hang forever). An exception inside the finally aborts the rest: no pid-file kill, no `usage`, traceback instead of the "STOP NOT CONFIRMED" message, and the VM stays up until the (two) watchdogs fire. Wrap each stop step in try/except, give `l4 stop` a timeout (e.g. 300 s), and fall through to the pid kill and the report.
- SHOULD-FIX U:663: after the last stop attempt the VM can still be alive while `ls` is not None and the session is still listed: that is only reported (rc 4), not retried a 4th time with `colab stop` on its own. Acceptable, but the loop also `break`s on the first unreadable-then-readable listing; fine. Mention in the report that the only remaining fallback is the two watchdogs.
- SHOULD-FIX U:658-671: Ctrl-C twice (second interrupt inside finally) leaves the VM up. Nit-level, but cheap to guard with `signal.signal(SIGINT, SIG_IGN)` around stop_and_confirm.
- SHOULD-FIX U:456-462: pid-file kill uses `taskkill /PID <pid> /T /F` on whatever pid the file holds. A stale pid file from an old run of the same name could kill an unrelated process (pid reuse). Same exposure in L4 `start_local_watchdog -> stop_local_watchdog(session)` at start. Preflight (U:611-616) does not check that `.colab_watchdog_<name>.pid` is absent. Refuse to start when it exists.
- SHOULD-FIX U:156-183 (heartbeat caveat): `vm_sh` touches `/content/.heartbeat` at the start of its own call, so "heartbeat fresh and advancing" is satisfied by the check itself. It proves the file can be touched, not that the VM thread reads it or that hb-expiry would fire. The thread-alive test (`WDT_ALIVE True`) and `watchdog.log` "start pid" are the real evidence. Also the local watchdog's 2-minute probes (colab_watchdog.py) probably touch the heartbeat too, so the 25 min hb limit only protects against the PC dying. State this in s8-upscale.md instead of calling it "heartbeat advancing".
- SHOULD-FIX U:624 / 649-656: the VM stays up while the PC does local work (2blend blending, S8 verify, size checks in `finalize`) and between books. Download all books, then stop, then finalize; or at least stop right after the last `getdir`. Saves units.
- NIT U:594: `sessions()` treats rc != 0 with "No active sessions" as ok; if the CLI prints that with rc 0 it is also ok. Fine.

## 2. Session-name safety
- OK: default name `up<MMDDHHMMSS>`; preflight refuses a live name (whole-token regex, tested); the stop and the confirmation use only its own name; session check is by name, not "Active assignments 0".
- SHOULD-FIX U:612-616 vs 370-380: TOCTOU. Preflight shows the name free, but the retry path does `stop --force` on the same name after a failed start. If `colab new` failed *because* the name now exists (another run took it, or a user-chosen `--session book`), the retry stops that other VM. Before force-stopping in the retry, re-check `sessions()`: only stop if the name appeared since preflight AND the failed start printed a "created" line; otherwise skip the stop. Also a user-supplied `--session` should be validated (`^[A-Za-z0-9_-]{1,32}$`) because it goes into a filename (`.colab_watchdog_<name>.pid`) and taskkill path.
- SHOULD-FIX skill s8-upscale.md "結束後 VM 仍在" row says "no colab python process with own -s name"; the code never checks processes at all (only `colab sessions` + local pid). Either implement a filtered check or delete the claim.

## 3. Watchdog verification and limits
- OK: parse_start requires START_OK and no START_FAILED; local pid must be printed, pid file equal, process alive; VM thread alive checked via thread name; `vm_max=ceil(n*0.3+15)`, local=vm+5.
- SHOULD-FIX U:50-52: for 114 images vm_max=50 min. Estimate: install 3-4 min, upload ~1 min/book, compute 114 x 5-15 s (cover = full page ~2.6x a crop) = 10-30 min, 4x lossless webp download. The compute part is tight at the high end; the formula ignores transfer volume. `wait()` budget in process_remote (U:404) = ceil(n*0.4+8) = 54 min for 114 > vm_max 50 (for one book of 114), so the wait is not an effective limit. Raise to about n*0.5+20, or compute from sum of crop pixels. For small n (probe n=3 -> 16 min) it is adequate; not too long (it is a cap, not a spend).
- MUST-FIX (data-loss/efficiency) L4:235-257 via U:408: `download_verified` uses `timeout=90` per attempt, 3 tries, for the whole `_getdir.tgz`. A 4x book of 18 lossless webp images is easily 100-300 MB; 90 s may not suffice on Colab, causing `GET FAILED`, Abort, and `stop --force` which destroys the only copy of the output (everything is under /content/out, so the stop-guard on /content/deliver never protects it). Pass a size-aware timeout, or download per image/pack, or put results under /content/deliver so the guard applies. A failure here wastes the whole run.
- SHOULD-FIX U:386-391 / default `fail="FAILED|Traceback|Error"` is also applied to upscale logs: any warning line containing "Error" aborts the run. Use "Traceback|CUDA out of memory|UPSCALE_FAILED".
- NIT local idle 20 min: colab_watchdog treats util 0 + no apps + no .bgjobs as idle; a >20 min upload or download (no bg job) would be stopped by the local watchdog. Unlikely, but note it.

## 4. Overwrite safety
Checked: no write into 02-mv, 03-mv-out, status.json, or approved outputs (only `_hires_stage/`; S8 verify is read-only; pipeline verify S8 never records). Non-empty out/ refused without `--force` (U:588), and `--force` renames, never deletes. `archive()` collision on same-second rename raises (safe).
- SHOULD-FIX U:418-420: `archive(out)` happens after the Colab work but before moving results. If blend/move then crashes, `out/` is partial and the old out/ sits under `out_old_*`. Build into `out_new/` and rename at the end.
- SHOULD-FIX U:246-250, 602: `--dry-run --force` still renames `in/` and manifest.json (`prepare_inputs` ignores `dry`). Dry run must not mutate. Also `--probe --dry-run` deletes the previous `probe/` (U:581-582).
- SHOULD-FIX U:560-563: `--scale 4` on a book that is in the table as 2blend only prints NOTE, then finalize's S8 verify reports `S8_SCALE_MISMATCH` AFTER out/ was replaced. Refuse the override (or require editing the table first).
- NIT U:578: `tempfile.mkdtemp()` for probe full build is never removed. U:222-243: no guard for webp's 16383 px limit (a 4x of a very large source would fail at save, late).

## 5. 2x blend and BOOK_UPSCALE
- Correct: the model 4x is Lanczos-downscaled to (w*2,h*2) on the VM (`--x2only`), `blend_one` does bicubic 2x of the original PNG and a float32 average with +0.5 and clip, checks shape equality, saves lossless webp; sizes checked at download (x2) and final (x2). Probe sheet blend uses the same recipe.
- Table matches the stated decisions: 4x for if-normals-story, the-people-i-love-the-songs-i-love, leap-like-a-fish, the-place...isnt-called-home; 2blend for dear-xiao-yangtao and bouncing-jumping-me.
- bouncing: `timeline.json` set, source_dir contains `06-蹦蹦跳跳的我-NN.png`; keys are zero-padded (`p01`) so `{nn}` matches; boxes scaled by `im.width/1600, im.height/777` (U:237). `--dry-run` verify ran 23/23 on existing outputs.
- SHOULD-FIX U:202: `source_pattern.format(nn=nn)` uses the raw digit string; only zero-padded keys work (`p5` would look for `...-5.png`). Use `f"{int(nn):02d}"`.
- SHOULD-FIX U:555-558: new book + `--probe` + `--scale auto` is allowed (good) but a new book given `--scale 4` runs with no confirmation that the USER chose; the guard is only in the error text. Acceptable if the skill makes it explicit (it does), but consider requiring `--user-chose` for non-table books.
- V:56-85: verify checks manifest keys, existence, size = input*scale; it does not compare the manifest's `size`/box against `in/` or detect identical (non-upscaled) pixels. Nit.

## 6. Skill clarity
Good: S8 is a side stage, does not touch status.json; the command list, probe flow, the user-chooses rule, `Active assignments` rule and S9 "do not improvise / ask whether to design" are all present.
- MUST-FIX SKILL.md / s8-upscale.md: nothing says "ask the user before installing anything" (pip, wheels, new tools, models). Add one line to the Colab section: do not install packages locally or change environments; on the VM only the scripted `realesrgan_install_check.sh` runs; anything else, ask first. (`pip install -q spandrel` in realesrgan_install_check.sh:6 is unpinned: SHOULD-FIX pin the version.)
- SHOULD-FIX s8-upscale.md manual commands: `tasklist /FI "PID eq <pid>"` run from Git Bash gets `/FI` rewritten by MSYS path conversion. Say "run in PowerShell/cmd" or use `MSYS_NO_PATHCONV=1` / `//FI`.
- SHOULD-FIX s8-upscale.md: state the heartbeat caveat (section 1) and that the limits come from `limits()` over ALL books of one invocation (six books together = 50/55 min; one book alone is much less).
- SHOULD-FIX: tell a fresh session what to do after a failed download or STOP NOT CONFIRMED (exit code 4: run `colab stop -s NAME`, then `colab sessions`, and delete the pid file only after confirming pid dead).
- NIT: SKILL.md is CRLF; fine for skills but inconsistent with the repo .sh files (LF).

## 7. Windows / CRLF / shells
- OK: `-X utf8` plus PYTHONUTF8 in children; subprocess lists (no quoting problems); `colab_l4.put` LF-converts .py/.sh via `lf_copy` so `realesrgan_upscale.py` (CRLF on disk) is safe; `realesrgan_install_check.sh` is LF. Default pid file in tools/, detached pythonw.
- SHOULD-FIX U:59-74: `pid_alive` returns False when `tasklist` itself fails (locale, permissions); `gone_problems`/`stop_and_confirm` would then report "gone" falsely. Treat a tasklist rc != 0 as unknown.
- SHOULD-FIX realesrgan_install_check.sh:11-14 / U:642: weights are downloaded without a checksum and loaded (torch pickle) BEFORE the sha256 check in U:642-644. VM sandbox only, low risk, but verify sha before `load_from_file` (`echo "<sha>  file" | sha256sum -c -`).
- NIT realesrgan_upscale.py:37-41: silently `continue`s on unreadable input; the count mismatch is caught later by check_sizes, ok. Per-image failure inside `up()` (CUDA OOM) is not caught but gives a Traceback that `wait` detects.
- NIT: the manual Git Bash `/content/...` paths in docs are converted by MSYS unless quoted inside a larger string; colab_l4 corrects this via `vm_path`.

## Counts
must-fix 3 (stop_and_confirm not exception-safe; 90 s download timeout can lose the whole run; skill lacks "ask before installing"), should-fix 17, nit 7.

## Resolved (2026-11-27, after review)
All in `tools/pipeline/upscale_book.py` (+ `tools/colab_setup/realesrgan_install_check.sh`, skill docs); `colab_l4.py` NOT changed.
- MUST 1 stop_and_confirm not exception-safe: RESOLVED. Every step (`colab_l4 stop --force` 300 s, `colab stop` 120 s, sessions, pid-file kill, own-pid, own-process check) is wrapped; SIGINT ignored during stop; always one final `STOP CONFIRMED` / `!!! STOP NOT CONFIRMED` line; exit 4 when unconfirmed. Self-test makes every step raise and checks a verdict is still printed.
- MUST 2 download 90 s limit / destroying the only copy: RESOLVED. `getdir_safe` (own wrapper around `colab_l4.download_verified`, timeout = max(120, MB*2.5+90) s x3, VM-side sha256, file count). Outputs are copied to `/content/deliver` so colab_l4's own stop guard refuses an unverified stop (shown live: STOP REFUSED). If any book is not verified locally the VM is KEPT (`fuse --min 20`), exact `--resume NAME` rescue command printed, exit 5. Tested with an injected download failure + real resume. Not tested at 100-300 MB (only 16 MB).
- MUST 3 skill lacks "ask before installing": RESOLVED (SKILL.md + s8-upscale.md). Also T4-only and keep-VM behaviour documented. Pip pin of spandrel NOT done (pinning = a change to the approved install; ask the user).
- T4: `--gpu T4` passed explicitly, `Tesla T4` asserted right after start (abort + stop otherwise).
- Heartbeat caveat: RESOLVED honestly. Check now reads watchdog.log (`start pid=<kernel pid>`, no SHUTDOWN), thread alive, heartbeat age via plain `colab exec` (does not touch it), local watchdog log start line, and that the local pid's command line is colab_watchdog.py -s NAME. Limitation (each colab_l4 call touches the heartbeat) documented.
- Stale pid file: RESOLVED (taskkill only when command line matches; stale file removed at preflight, live one refuses). colab_l4's own blind taskkill untouched but cannot be reached with a stale file any more.
- TOCTOU retry force-stop: RESOLVED (name free at preflight; retry stops only if `colab sessions` really lists it). `--session` validated `[A-Za-z0-9_-]{1,32}`.
- vm_max includes transfer volume: RESOLVED (`ceil(n*0.3+15+MB/30)`; wait budget capped below vm_max).
- `--dry-run` mutating (in/, manifest, probe/): RESOLVED, nothing written. Leaked mkdtemp: RESOLVED. wait fail regex: RESOLVED (`Traceback|CUDA out of memory|UPSCALE_FAILED`). Weights sha256 before load: RESOLVED (script takes sha as $1, exits SHA256_MISMATCH before torch loads). Zero-padded source_pattern: RESOLVED. Git Bash tasklist mangling documented; process check uses PowerShell; "no process with own -s name" implemented. VM released before local blend: RESOLVED. `out_new/` then swap: RESOLVED. `--scale` contradicting the table: now refused. `pid_alive` unknown on tasklist failure: RESOLVED (tri-state). colab_l4 `put` PUT FAILED exit 0: now caught.
- Not done: spandrel pin, webp 16383 px guard, `--user-chose` flag, V manifest-vs-in/ comparison.
