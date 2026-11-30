# leabook-mv-pipeline skill dry-run test (2026-11-27)

Method: fresh-session reading of SKILL.md + references only. Scratch root:
`C:\Users\user\AppData\Local\Temp\claude\b842a2034aaa5640\e5daf784-0ba7-4112-8214-d5f9cb8869b7\scratchpad\skilltest\repo` (copy of tools/pipeline, tools/check, render_mv, colab scripts; book `testbook` = copy of the-people-i-love-the-songs-i-love inputs: pages, mp3, txt, timeline, lyrics, transcript2, plus real depth clips/draft/MV copied in to reach later stages). No real book, 02-mv, 03-mv-out or tool code was touched. No Colab VM, no full render.

## Result per stage
| Stage | Verdict | Notes |
|---|---|---|
| S1 | PASS (with caveat A) | next/verify/record work |
| S2 | PASS for verify/record; commands partly wrong (B) | pypdf claim wrong; transcribe2 not run (CPU whisper, too long) but venv has faster_whisper and arg order matches source |
| S3 | PASS | all 4 helper scripts run with the documented args; pages_grid, crop_sheet, focus_grid produced images |
| G1 | PASS (with C) | 5s `render_mv --from 10 --to 15` OK (26s); contact3 OK on full draft; verify PASS; record G1 refused |
| S5 | PASS (with D) | preflight OK (in real repo); verify/record OK, hash stored; Colab not run |
| G2 | PASS | sharp.py, verify OK |
| S7 | FAIL as instruction (E) | skill gives no command; I had to improvise ffmpeg; verify then PASS with S7_REMUXED |

## Refusal tests (all in scratch)
- Skip stages: `verify S3` before S1 -> rc2 "cannot skip stages". `record S5`/`verify S5` before G1 -> rc2. `approve G2` while G1 next -> rc2. PASS.
- `record G1` -> rc2 refused. `approve` without `--user-approved` -> rc2 refused. PASS.
- `approve G1 --user-approved` with no draft -> rc1 (verify ERROR). PASS.
- **`approve G1 --user-approved` with NO `--note`: ACCEPTED** (dry-run printed "G1 recorded"). So "approving without a user quote" is NOT refused by the CLI; the quote rule is only prose in SKILL.md. `--user-approved` is a self-asserted flag; nothing stops a session from passing it. (Recommend: make `--note` required for approve, in the CLI.)

## `next` when 02-mv/<book>/ missing
Claim confirmed: `next nobook` -> "no such book dir: <mv-dir>\nobook", rc=1. Skill instruction handles it only in prose ("建立空資料夾即可"; troubleshooting table says the same). Works: an empty dir gives `next: S1 sources`. Nothing in the CLI offers to create it (acceptable).

## Problems / ambiguities (ordered by severity)
A. **Sources are not redirected by `--mv-dir`.** Only 02-mv is. Pages, songs, pages_dir resolve from `config.ROOT` (the repo the script lives in). With `--mv-dir` alone, `verify S1` on a copy reads real `01-src/books/<book>` (got S1_NO_PAGES_DIR for a fake name). README says "use --mv-dir" for testing; a tester cannot test a new book without writing into the real 01-src, unless they copy the whole tools tree to a scratch root (what I did). SKILL.md never mentions this; fine for real use, but the "dry run" guidance is misleading. Also `--dry-run` does not prevent `record`/`approve` from printing "recorded".
B. **pypdf location is wrong in s2-lyrics.md, troubleshooting.md, PROGRESS.md.** Skill says pypdf is only in `tools/.venv-depthflow/Scripts/python.exe` and the system python lacks it. Reality: system `python` has pypdf 6.10.2; `.venv-depthflow` does NOT (ModuleNotFoundError), nor does the voice-splice venv. The literal command in s2-lyrics.md fails. The same command with plain `python -X utf8 -c ...` works (tested on leap-like-a-fish.pdf, read-only). Fix the docs (use system python).
C. g1-draft.md says "完成後刪旁邊的 .ass"; render_mv leaves `<out>.ass` (it did: t5.ass). Instruction is correct but easy to miss; also contact3 on a --from/--to partial clip crashes (PIL error) since it samples whole-timeline times: skill should say contact3 needs the full draft. `-h` on check scripts is not supported (they read sys.argv directly, e.g. contact3/focus_grid treat -h as a path), so "check syntax with -h" is impossible for them; argument order in the skill is the only source.
D. S5: `colab_depthflow_book.py --preflight-only` prints noisy "bg launch attempt 3/3 not confirmed ... BG FAILED" lines before "PREFLIGHT OK"; a fresh session may read that as failure. Say "only the final PREFLIGHT OK/FAILED line counts". Also it must run from the real repo (needs tools/colab_setup/). Skill's sample `colab sessions` / `colab usage` work (balance 517.08, 0 sessions). Unique session name is stated, but no naming scheme/example for "<書簡稱>" beyond `book2`.
E. **S7 has no command** (s7-final.md says so). A fresh session must invent `ffmpeg ... -map 0:v -map 0:a -map 1:v -c copy -disposition:v:1 attached_pic`. The cover must be a jpg (page-01 is webp, existing outputs hold a 1600x777 mjpeg), which the skill does not say; I had to convert webp->jpg. My improvised command passed verify (S7_REMUXED WARN). PIPELINE-SKILL-REVIEW.md already requests this; still unfixed. Also S7 states nothing about where the existing-file overwrite guard is.
F. S2/S3 authoring is under-specified for a truly new book: no instruction how to align Whisper output to lyric lines (the S2_DRIFT threshold only checks), how to choose crops/shots (only "follow the songs' phrases"), or when to ask the user. "timeline.json 尚未存在，先寫最小草稿" lacks the minimal schema; S3 refers to dear-xiao-yangtao's file as the template, ok. `transcribe2.py` arg 2 is start seconds, no guidance how to choose it.
G. SKILL.md refers to `SendUserFile`; that tool is not in many sessions' toolset (it was not in mine). Fallback not stated (give absolute path?).
H. S1 text says pages must be 1600x777; no guidance for a book whose pages differ (verify ERROR; "ask the user" implied).
I. Python invocation: skill says `python -X utf8` and `PYTHONUTF8=1`; bash vs PowerShell syntax for setting env is not given (minor; Bash tool works with `export PYTHONUTF8=1`).
J. `verify` with no `--stage` is never mentioned in the skill (useful to see the whole book); `report`/`annotate` not mentioned.
K. record S5 stores the hash even though nothing in the skill says you must have run `verify S5` right after `record` to see `S5_HASH_OK`; harmless.

## Commands syntactically verified
render_mv (-h and --from/--to), contact3, sharp, pages_grid, crop_sheet, focus_grid, pipeline.py -h (all subcommands), colab_depthflow_book.py -h and --preflight-only (OK in real repo), `colab sessions`, `colab usage`. Not run: transcribe2 (long CPU job; interpreter and deps confirmed), full colab run, full G2 render. `tools/check/motion.py` runs without args but prints empty output (no usage message).
