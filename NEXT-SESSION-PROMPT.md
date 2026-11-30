# 新 session 提示詞（整段貼給新的 Claude session）— 2026-11-29 交接

工作目錄 `C:\Users\user\claudecode\leabook-MV`（Windows、PowerShell／Git Bash，git repo（https://github.com/chingfonlee/leabook-mv ，公開；2026-11-30 起），只在使用者要求時 commit／push，媒體與原書不進 git（.gitignore））。學校內部、非營利教學用繪本 MV：只做有歌曲的 6 本書，畫面只用插畫（DepthFlow 2.5D、全畫面 cover、60fps），螢幕下方顯示歌詞，片頭 3 秒／片尾 5 秒完整封面。回覆用繁體中文、簡潔。記憶索引（MEMORY.md）會自動載入。

**先讀**：`PROGRESS.md` 最上面「2026-11-29 本機 1080p 深度＋S9／G3 登記」；`tools/pipeline/README.md` 最後的「S9 / G3」節；skill `leabook-depth-1080-local`（`~/.claude/skills/leabook-depth-1080-local/SKILL.md`）、`leabook-mv-pipeline`、`leabook-camera-style`；`LOCAL-DEPTH-1080-FULLBOOK-TEST.md`（整本測試紀錄）。

## 現在做到哪（2026-11-29）

**目前全部在本機（RTX 3050 4 GB）做，使用者說先不考慮 Colab。**

| 書（`02-mv/` 資料夾） | 深度模型 | 1080p 深度 clip（`depth_local1080/`，60fps ssaa 2.0） | 1080p 成品 | pipeline |
|---|---|---|---|---|
| the-place-i-want-to-go-back-to-isnt-called-home | large | 42 鏡頭，用 `depth_local1080_full42b`（`_full42` 是同設定的第一次結果） | **`03-mv-out/<書>_1080p.mp4` 已完成** | **S9、G3 已登記**（使用者說「這本可以  請完成」） |
| dear-xiao-yangtao | small | 34 ✔ | 未合成 | S9／G3 未登記 |
| if-normals-story | small | 26 ✔ | 未合成 | 同上 |
| leap-like-a-fish | large | 30 ✔ | 未合成 | 同上 |
| the-people-i-love-the-songs-i-love | small | 34 ✔ | 未合成 | 同上 |
| bouncing-jumping-me | small | 35 ✔（用原版 timeline.json） | 未合成 | **沒有 status.json**（S1–S7 未登記） |

每本 clip 都是「新運鏡」（`camera_script.json` 的敘事運鏡＋破圖檢查），不是舊 Drift；深度圖短邊 518 是 Depth Anything V2 固定行為（不是錯誤，1080 只讓畫面變清楚）。核對只做了數字（尺寸、幀數、深度圖形狀、NVIDIA GL、運鏡與劇本一致、總長）；除想回去的地方外**沒有逐鏡頭目視**（該書由 subagent 抽 15 格、我逐張看了 3 張＋縮圖總覽）。

## 已決定（不要重做、不要再問）
- 授權不用糾結；預覽一律先 480p，**1080p 本機版**使用者已核可；歌詞字 1.5 倍、每行 ≤14 字；crf18＋bframes=0；片頭 3／片尾 5 秒封面（book_cover）。
- 運鏡：六本 `camera_profile` 已定（各書 timeline.json，不要改）；fusion 深度不用；不把網從深度圖抹平；破圖上限依畫風。
- 《蹦蹦跳跳的我》：使用者 **2026-11-29 同意**用**原版 `timeline.json`**（不是 `timeline_clean.json`）做 1080p；c18 仍無 focus、使用者標「暫定」，不要改它。`make_hires_timeline.py` 預設仍拒絕這本，我是在記憶體裡略過 `REFUSED` 清單產生 `timeline_hires.json`（沒改工具檔）。
- G1／G2／**G3** 只有使用者在聊天明說 OK 才能 `approve ... --user-approved --note "<原話>"`；其餘五本還沒有 G3 核可。
- 不覆蓋成品：`03-mv-out/` 用 `make_final.py`（拒絕覆蓋）；合成用新檔名。
- 本機 1080p 流程：skill `leabook-depth-1080-local`，腳本 `tools/local_depth_hires.py <book> --fps 60 --ssaa 2.0 --outdir 02-mv/<book>/depth_local1080`（有 `[1/3]–[3/3]` 進度；算深度那段約 2 分鐘沒輸出是正常的；中斷後同指令重跑會續做）。合成：`python -X utf8 tools/render_mv.py 02-mv/<book>/timeline_hires.json --height 1080 --depth-dir 02-mv/<book>/depth_local1080 --out 02-mv/<book>/preview/mv_local_depth_1080p.mp4`（第一本整本實測約 12 分鐘（23:42 開始、23:54 完成）；想回去的地方是用 `depth_local1080_full42b`）。
- pipeline 現在有 **S9**（`verify --stage S9`、`record <book> S9 --cmd ...`）與 **G3**（`verify --stage G3`、`approve <book> G3 --user-approved --note ...`）；`make_final.py <book> --p1080` 出 `<書>_1080p.mp4`。單獨 `verify <書>` 仍只跑到 S7（480p 流程不變）。BOOK_S9 覆寫在 `tools/pipeline/config.py`（想回去的地方指向 `depth_local1080_full42b`）。

## 2026-11-29 01:30 更新（比上表新）
- **小楊桃已完成**：S9、G3 登記，`03-mv-out/dear-xiao-yangtao_1080p.mp4`。
- **如果、像魚、我愛的人、蹦蹦跳跳**：1080p 已合成在 `02-mv/<書>/preview/mv_local_depth_1080p.mp4`，**等使用者看片確認**；確認一本才對那本 `record S9`、`approve G3 --note "<原話>"`、`make_final.py --p1080`。如果已補片頭片尾封面（186.68 s，封面 Colab 放大一張，見 PROGRESS）、蹦蹦跳跳要先補登 S1–S7 並問 c18，細節見 PROGRESS.md 最上節。

- **2026-11-29 稍後**：使用者說「四本都可以」→ 如果、像魚、我愛的人 S9／G3 已登記、1080p 成品已進 `03-mv-out/`。之後蹦蹦跳跳：c18 加進 config.py 例外表（`skip: {"focus"}`，使用者同意），S1–S7 補登、G1／G2／G3 使用者核可、1080p 成品完成。**六本 1080p 全部完成**（report 全 ok）。上面的現況表與下一步選項 1 已過時；剩下的是選項 2–6（整理資料夾、工具小改、skill 收尾等），都要先問使用者。

## 2026-11-30 更新（最新）
- 資料夾整理 A／B／C1 已刪（清單見 PROGRESS）；C2（`depth_choreo480`、`_stretch360`、`camera_style_probe`、蹦蹦跳跳原版 480p）保留。
- skill 收尾：新書完整流程寫進 `leabook-mv-pipeline`（S8 與畫風在 G1 後、S5 前；S5 改本機新運鏡 `depth_choreo480`）；pipeline S5 加 camera 模式（六本 legacy 不變）。camera 模式已用暫存假新書測過 8 種情境（見 PROGRESS）。`trigger_check.py` 重新登入後重跑 **20/20 PASS**（2026-11-30）。重跑指令：`python -X utf8 ~/.claude/skills/leabook-camera-style/scripts/trigger_check.py ~/.claude/skills/leabook-camera-style/evals/trigger_eval.json --runs 2 --cwd <暫存資料夾> --out <暫存>/trigger_result.json`。4 個 eval 未跑。
- **節拍＋轉場**（2026-11-30 使用者採用）：新書 S3 後、G1 前跑 `beat_grid.py` → `beat_snap.py --in-place`（見 skill S3 reference）。測試版在想回去的地方 `preview/mv_beat480_test.mp4`；該書 1080p 成品仍是舊版。使用者說**六本先不要重做；要重做時使用者會一本一本指定**（不要主動提議整批重做）；S3 新檢查碼等下一本新書實跑時驗證。
- **音量**：新書合成一律 `--loudness -16`（G2／S9 verify 會檢查）。六本成品音量未統一（-11.5～-16.7 LUFS），使用者指定才逐本換音軌另存。
- 參考過的外部專案：cinecode（已採用節拍＋轉場）、agent-video-toolkit（已採用音量；歌詞兩行顯示試過，使用者不採用；其餘候選：成片定格偵測、審片清單、模糊淡化）。
- **下一本新書直接照 skill `leabook-mv-pipeline` 的 11 步表做。**

## 下一步選項（每項先問使用者）
1. **逐本合成其餘五本的 1080p 成品**：每本 → `render_mv.py`（新檔名、背景執行）→ 抽格＋聲音音量檢查 → 給使用者看 → **使用者說 OK 才** `record S9`、`approve G3`、`make_final.py --p1080`。**一本做完再做下一本。**
   - 小楊桃、如果、像魚、我愛的人：status.json 已有 S1–S7，可直接 `record S9`。
   - 蹦蹦跳跳：要先補登 S1–S7（`verify`／`record`，該書 S3 有 `S3_FOCUS_MISSING` c18＝暫定，**不要當成擋路也不要改**；進 G3 前再問 c18 複查完沒），且 G2 來源是 `mv_clean_depth_gpu_480p_cover.mp4`（`timeline_clean.json`），與這次 1080p（原版 timeline）內容不同，記得告訴使用者。
2. **目視其餘五本的 1080p clip**（抽格＋縮圖總覽）。
3. **整理資料夾**（2026-11-29 已做 A＋B 類，見 PROGRESS；其餘未動）：想回去的地方有 `depth_local1080_full42`／`_full42b`（相同設定，兩份）、`depth_local1080_skilltest`／`_progresstest`（小測）、`preview/mv_local_check`、`preview/codex_check`；暫存測試複本在 `C:\Users\user\AppData\Local\Temp\claude\...\scratchpad\s9test_run2`（337 MB，可刪）。
4. **S9 工具小改進**（選做）：`local_depth_hires.py` 的深度階段無逐張進度；`camera_script.json` 不存 `THN`／`!!` 旗標（目視時改看 `stretch.steps` 最後一步 `green_pct` > `max_green`；想回去的地方的候選：shot 16、28、31、36）；顯存尖峰量不到（nvidia-smi 在 Windows 筆電上讀 0–141 MiB，用工作管理員）。
5. **Skill 收尾**（`leabook-camera-style`）：使用者重新登入 claude CLI 後跑 `trigger_check.py`、執行 4 個 eval；規劃器改進（方向一致性、BPM、副歌斜推）。
6. Colab 版 S9／`--camera` 實跑：使用者說先不考慮，**要做先問**（T4 only）。

## 已知問題與注意事項
- **五本 `verify <書>` 在 G2 報 `STALE`**（改動前就有）：11/28 12:10 `timeline.json` 被程式重寫（加入 camera_profile、內容沒變），比 480p 成品新；各階段已登記 done，狀態不會翻成失敗，未處理。
- 想回去的地方的 log `render_local_depth_1080p.log` 結尾的 `Broken pipe` 是讀 clip 的 ffmpeg 子程序被刻意中止的雜訊（主程序印 `done ->`、結束碼 0），不是錯誤。
- `pipeline.py` 的 `--dry-run`／`--mv-dir` 是**全域選項，要放在子指令前面**（`pipeline.py --dry-run verify <book>`）。
- Bash 指令加 `&` 又 `run_in_background` 會讓「完成通知」提早出現（外層指令結束、程式還在跑）：長工作直接用 `run_in_background`，不要自己再加 `&`。
- 安全檢查會擋含變數的 `rm -rf`；刪東西請用字面絕對路徑並先問使用者。
- SendUserFile 單檔上限 30 MiB：1080p mp4（約 265 MiB）只有桌面版看得到；要在手機看需另壓小檔。
- 本機 4 GB：一次只跑一個 GPU 工作；Codex 之前跑過五本的 480p（`depth_choreo480/`、`CODEX-DEPTH-PROMPT.md`），別同時用顯卡。
- 使用者前一輪對話的決策流程：測試用 subagent（提示詞 `SUBAGENT-FULLBOOK-TEST-PROMPT.md`）、結果必須自己核對再報；回報要誠實列出「沒驗證的部分」。
- 備份檔：`tools/pipeline/*.orig-pre-s9g3`、`02-mv/the-place-i-want-to-go-back-to-isnt-called-home/status.json.bak-pre-s9g3`、舊交接提示 `NEXT-SESSION-PROMPT.old-2026-11-29.md`（含 Colab 版 S9 的原始交接內容，目前不採用）。

## 你的任務（接續）
1. 讀上面的檔案；`python -X utf8 tools/pipeline/pipeline.py report`（應看到想回去的地方 S9、G3 為 ok、其餘 S9／G3 為 pending）；確認 `nvidia-smi` 沒有別的 GPU 工作。
2. 用幾句話回報現況，列出上面的下一步選項，**等使用者決定再動手**。
