# leabook-mv-pipeline skill review (read-only reviewer)

Skill dir: `C:\Users\user\.claude\skills\leabook-mv-pipeline\` (S = SKILL.md, refs = references/*.md).
Checked against: tools/pipeline/*, tools/render_mv.py, tools/colab_depthflow_book.py, tools/colab_l4.py, tools/check/*, PIPELINE-PLAN.md, PROGRESS.md, NEXT-SESSION-PROMPT.md, COLAB-DEPTHFLOW-NOTES.md, skill agent-claude-colab-depth, memory dir.

Counts: must-fix 4, should-fix 8, nit 6.

## (1) Rule coverage: all present and correct

All of these are stated correctly and match code defaults: 14-char strict (S:42, s2:19, config MAX_LYRIC_CHARS), cover 3s/5s/xfade 1.5 (S:43), soft fade / brief darkening OK (S:44), 480p-first (S:41), lyric-scale 1.5 and crf18/bframes=0 (S:42, render_mv.py:21-23), gates human-only (S:32-37), Colab unique session / do not use Active=0 when another run exists (S:55-56), c18 provisional (S:49), 1080p/S8/S9 unimplemented (S:41, s8-s9), ask before Real-ESRGAN (S:41, s8-s9:7), Traditional Chinese concise (S:40). Stage order S1,S2,S3,G1,S5,G2,S7 matches config.STAGES. CLI flags in s5-depth:11 match argparse (colab_depthflow_book.py:198-207). check-script argument orders (contact3, sharp, crop_sheet, pages_grid, focus_grid) and transcribe2 args match the code.
Gaps in coverage are listed below (project scope "only books with songs", memory "do not fuss over licenses" is present at S:40).

## Must-fix

M1. **A future session can hand-edit/reopen gates; the skill tells it to "re-ask the user" after STALE but the CLI has no way to reopen an approved gate.**
- **Resolved: `pipeline.py reopen` added (history kept, --reason required); SKILL.md forbids hand-editing status.json, says reopen after STALE redo.**
- S:37 and g1-draft.md:20 / g2-mv.md:21 say after an edit, redo and "回關卡重新請使用者看". But `pipeline.py approve` refuses unless the gate is the *next* stage (pipeline.py:98-101), and an approved gate stays approved after the artifact goes STALE (status.py:54-58). So a session wanting to re-approve will be tempted to edit `status.json` (set `approved:true`, `approved_by:"user"`).
- Fix: add to S:32-37 "Never edit status.json by hand (no approved/approved_by/state edits); there is no reopen command. If a gate must be redone, show the new artifact, get the user's fresh OK in chat, and ask the user how to reopen it (or add a CLI `reopen` first)." Also state in S that `status.json` is off-limits.

M2. **`verify` and `next` mutate state and bouncing-jumping-me has NO status.json.** `cmd_verify` writes status.json (state done/failed) for every non-gate stage it runs (pipeline.py:79-86,106) and `report` shows bouncing as all-pending (verified by running `report`). S:15-16 tell the session to run `verify` each stage and S:49-50 say not to touch bouncing's status, but `verify bouncing-jumping-me` (the first-step rule S:12-14) would create a status.json with S3 `failed` (S3_FOCUS_MISSING) in the other session's book, and `next` reports S1 for a finished book. Also a finished book whose artifact is later flagged STALE gets state flipped to `failed`, which silently changes `next`.
- **Resolved: verify/next read-only without status.json; verify never flips done->failed without --record; --dry-run documented; report is step 0; bouncing noted.**
- Fix: S must say (a) `verify` is NOT read-only (it writes status.json; use `--dry-run` as a global option before the subcommand for pure checks, e.g. on finished or other-session books); (b) bouncing-jumping-me has no status.json: do not run `verify`/`record`/`approve` on it without `--dry-run`; `next` result for it is meaningless; (c) for any already-complete book use `--dry-run`.

M3. **Overwrite hazards for finished outputs are not stated.** `render_mv.py` always passes `-y` (render_mv.py:242) and writes `--out` in place; the G2 command (g2-mv.md:5) targets exactly `preview/mv_cover_depth_gpu_480p_cover.mp4`, which for a G2-approved book is the user-approved file and the S7 source (stream md5 would then mismatch -> `S7_NOT_IDENTICAL` and 03-mv-out silently stale). Likewise `colab_depthflow_book.py --redo` (s5-depth:11) overwrites approved depth clips, `transcribe2.py` overwrites transcript2.json, and S7 (s7-final.md:6-7) says "組自己的指令" with no rule against overwriting an existing `03-mv-out/<book>_480p.mp4` (6 finished files exist there).
- **Resolved: SKILL.md + g1/g2/s5 refs: new name (_v2) for approved outputs, never overwrite 03-mv-out, ask before --redo; make_final.py (refuses overwrite) in s7-final.md.**
- Fix: add a hard rule in S: "Before any render/copy/ffmpeg/--redo write, check the target exists; if the book's G2/S7 is already done or the file exists, write to a new name (e.g. `_v2`, `_try`) and ask the user before replacing; never write into `03-mv-out/` over an existing file; never `--redo` clips of an approved book without asking." Put the exact S7 `-c copy` + attached_pic command (see S2 below) in s7-final.md so sessions do not improvise.

M4. **Colab session-name collision can kill another run's VM, and the skill does not require a pre-check.** `colab_l4.py cmd_start` does `colab new -s <name>`; on a failed start `colab_depthflow_book.py:48-51` runs `colab_l4.py stop -s <name> --force` for that name whenever Active assignments is non-zero (any number, not just own). With a colliding or default name (`book`) this force-stops another session's VM. S:55 and s5-depth:9,11 say "use a unique name" but do not say (a) check `colab sessions` first that the name is absent, (b) never reuse `book` even though PROGRESS.md:81, COLAB-DEPTHFLOW-NOTES.md:17 and NEXT-SESSION-PROMPT still show `-s book` (the skill is the thing a new session reads, but those docs are linked as the "details" at s5-depth:28, so they will conflict), (c) `--download-only -s` and rescue also stop the named VM.
- **Resolved: colab sessions/usage first, unused -s name (book2/book3), never reuse live name, filter by -s; PROGRESS.md and COLAB-DEPTHFLOW-NOTES.md fixed.**
- Fix: add to S:55 and s5-depth: "name must not appear in `colab sessions` (and not contain `book` alone); say which name you use; if `Active assignments` is non-zero before start, list sessions and do not touch any that are not yours."

## Should-fix

S1. S:15-16 "verify 通過後 record" is slightly misleading: for non-gate stages `verify --stage` already records state=done (pipeline.py:80). `record` is only needed for the command text and the S5 `depth_input_hash` (pipeline.py:176-179). A new session might skip `record` for S5 and leave no hash. State: "S5 必須 record（存雜湊）".
- **Resolved: S5 record mandatory (SKILL.md, s5-depth).**

S2. s7-final.md:5-7 "repo 沒有專用的 S7 腳本……未驗證": a new session has no usable command. Ground truth exists: `ffprobe 03-mv-out/leap-like-a-fish_480p.mp4` has h264 + aac + mjpeg attached_pic=1. Provide a vetted command pattern (copy streams from the G2 mp4, attach the cover jpg as `-disposition:v:1 attached_pic`, `-c copy`, to a temp name, verify, then move) and where the cover jpg comes from (page-01 / `book_cover.page`). Otherwise S7 is the stage most likely to be improvised.
- **Resolved: tools/pipeline/make_final.py + s7-final.md (tested to temp dir; streams md5 equal to existing output).**

S3. s5-depth:17 process check `Get-CimInstance ... match 'colab'` lists ALL colab python processes including other sessions' runs; text says "只處理自己啟動的" but gives no way to tell. Add filter by own `-s <name>` in CommandLine (`-match '-s <name>'`) and never `Stop-Process`/kill anything not clearly own. Same for S:56.
- **Resolved: s5-depth process check filtered by own -s name.**

S4. agent-claude-colab-depth SKILL.md:34 says "必須 `Active assignments: 0`" and NEXT-SESSION-PROMPT.md:11 / COLAB-DEPTHFLOW-NOTES.md:13 say the same; S:57 tells the reader to open that skill but only S:56 and s5-depth:16 carve out the concurrent case. Add one line in S:57: "that skill's Active=0 rule is superseded by the concurrency rule above".
- **Resolved: SKILL.md says the Active=0 rule of agent-claude-colab-depth is superseded. (That skill file itself not edited.)**

S5. Gate wording: S:33 says SendUserFile; this tool may not exist in every session (it is not in the current tool list). Add fallback ("give absolute paths in chat and stop"). Also S:34-36 should state the approval quote must be the user's literal words from *this* conversation turn about *this* book and gate, and that an ambiguous reply ("看起來不錯") is not OK; ask once.
- **Resolved: SendUserFile fallback (absolute path); note must be literal user words, ambiguous = ask; CLI now refuses approve without --note.**

S6. `approve ... --note "<使用者原話>"` plus backfilled gates: existing status.json notes read "backfill ... records the user earlier chat approval". A new session may think backfill is a precedent. Add "backfill 是使用者另行指示的一次性補登，不可模仿".
- **Resolved: backfill-not-a-precedent line added.**

S7. Missing for a new session: the 5 other books are all complete (report shows S1-S7 ok for 5 books; bouncing none). S:9-14 never says "first run `pipeline.py report` to see which books exist/finished", and that `next` for a finished book prints "S1-S7 all done". Add `report` as step 0 (it is read-only).
- **Resolved: report as step 0.**

S8. Memory `leabook-mv-direction` scope (only books that have a song in `_songs/`; project says 6 books, memory says 5, PROGRESS says both) is not in the skill; s1-sources:17 covers "missing file -> tell user" but not "no song => do not make". Add one line. Also NEXT-SESSION-PROMPT.md is stale (says leap-like-a-fish is the next task, "other three not started", `-s book`, Active=0): the skill should say "NEXT-SESSION-PROMPT.md and PROGRESS.md status prose are outdated; trust `pipeline.py report`".
- **Resolved: songs-only scope line; NEXT-SESSION-PROMPT/PROGRESS prose declared outdated (those files not rewritten).**

## Nit

N1. S:43 "總長 = 歌長＋8 秒" vs g1-draft:15 "歌長（或 end）＋8s" and README (bouncing end=160.4 vs song 162.96). Use "end（或歌長）+8s" in S:43.
- **Resolved.**
N2. S:9 says new book needs `01-src/books/<book>/` but `next` only checks `02-mv/<book>` (pipeline.py:21-25); fine, but S1 verify then fails with a clear message. Wording only.
- **Not changed (wording only; S1 verify message is clear).**
N3. S:3 description is Chinese-heavy but triggers well; keywords like "approve G1/G2" could trigger when a user only wants status. Also lacks "MV 進度/status", "report". Add "pipeline 狀態" (it has "檢查 pipeline 狀態" in the first sentence, ok). Consider adding English "leabook-MV status".
- **Not changed.**
N4. S:8 "設 PYTHONUTF8=1" plus `python -X utf8`: on Git Bash vs PowerShell syntax differs; give one form each (`$env:PYTHONUTF8=1` / `export PYTHONUTF8=1`).
- **Resolved: PowerShell/Git Bash env forms.**
N5. s2-lyrics:9 sample command is a one-liner with `\n` inside quotes; troubleshooting:27 itself warns about `\n` in heredocs. It works as a `-c` string in PowerShell/bash but suggest writing a tiny script file via Write instead.
- **Resolved: s2 says write helper scripts via Write.**
N6. troubleshooting.md:21 and :22 mention scripts "自動重試/--download-only", fine; no rows for "verify refuses (rc 2) cannot skip stages" and "approve refused: next stage is X". Add two rows. SKILL.md is 66 lines and references are 9 short files, each linked from the stage table (S:21-28) and S:30/57 - discoverability and conciseness are good; no change needed beyond the points above.
- **Resolved: rows added to troubleshooting.md.**

## (3) Safety summary
- Self-approval: guarded by S:32-37 (good) but see M1 (hand-editing status.json / no reopen). The CLI flag `--user-approved` is only a convention; the skill's rule is the only guard. S:36 covers subagents.
- Killing another session's Colab: see M4 and S3.
- Overwriting finished work: see M3 (render -y, --redo, S7 target, transcribe2.py), M2 (verify mutates status).
- Skipping verification: S:15-16 and S:51 are fine; s7-final.md:5-8 invites improvising (S2); S:49 "不要把這個 ERROR 當擋路" is correct but should add "still run verify and report the ERROR".

## (4) Triggering/structure
Description is good (Chinese + English trigger phrases, scope, working dir). SKILL.md is concise. References are all linked. No further structural change needed.

## (5) Missing for a new session (summary)
`report` as step 0 (S7); bouncing has no status.json (M2); how to reopen a gate / never edit status.json (M1); real S7 command (S2); `--dry-run` for read-only checks (M2); note that NEXT-SESSION-PROMPT.md and PROGRESS.md prose are outdated (S8); output-overwrite rule (M3).


## Resolved (2026-11-27, fix pass)
| Item | Resolved |
|---|---|
| M1 | Resolved: `pipeline.py reopen` added (history kept, --reason required); SKILL.md forbids hand-editing status.json, says reopen after STALE redo. |
| M2 | Resolved: verify/next read-only without status.json; verify never flips done->failed without --record; --dry-run documented; report is step 0; bouncing noted. |
| M3 | Resolved: SKILL.md + g1/g2/s5 refs: new name (_v2) for approved outputs, never overwrite 03-mv-out, ask before --redo; make_final.py (refuses overwrite) in s7-final.md. |
| M4 | Resolved: colab sessions/usage first, unused -s name (book2/book3), never reuse live name, filter by -s; PROGRESS.md and COLAB-DEPTHFLOW-NOTES.md fixed. |
| S1 | Resolved: S5 record mandatory (SKILL.md, s5-depth). |
| S2 | Resolved: tools/pipeline/make_final.py + s7-final.md (tested to temp dir; streams md5 equal to existing output). |
| S3 | Resolved: s5-depth process check filtered by own -s name. |
| S4 | Resolved: SKILL.md says the Active=0 rule of agent-claude-colab-depth is superseded. (That skill file itself not edited.) |
| S5 | Resolved: SendUserFile fallback (absolute path); note must be literal user words, ambiguous = ask; CLI now refuses approve without --note. |
| S6 | Resolved: backfill-not-a-precedent line added. |
| S7 | Resolved: report as step 0. |
| S8 | Resolved: songs-only scope line; NEXT-SESSION-PROMPT/PROGRESS prose declared outdated (those files not rewritten). |
| N1 | Resolved. |
| N2 | Not changed (wording only; S1 verify message is clear). |
| N3 | Not changed. |
| N4 | Resolved: PowerShell/Git Bash env forms. |
| N5 | Resolved: s2 says write helper scripts via Write. |
| N6 | Resolved: rows added to troubleshooting.md. |

Also from PIPELINE-SKILL-TEST-REPORT.md: A (`--mv-dir` redirects only 02-mv) documented in README/s1; B pypdf fixed (system python, tested on leap-like-a-fish.pdf); C `.ass` explained, contact3 now exits with a clear error on partial clips, no `-h` documented; D preflight BG FAILED documented; E make_final.py; F Whisper alignment + crop choice guidance added; G SendUserFile fallback; approve --note enforced. Not done: no `-h` added to check scripts; NEXT-SESSION-PROMPT.md and the agent-claude-colab-depth skill text untouched; `--dry-run` still prints "recorded" for record/approve (documented only).
