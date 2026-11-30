# 新 session 提示詞（整段貼給新的 Claude session）

工作目錄 C:\Users\user\claudecode\leabook-MV（Windows、PowerShell／Git Bash，不是 git repo，不要 commit）。學校教育用繪本 MV 專案。回覆用繁體中文、簡潔。專案有兩條工作線：**A. 2.5D 敘事運鏡（最新，接續這條）**、**B. S9 1080p（原交接，內容未變）**。

## A. 2.5D 敘事運鏡系統

**先讀**：`PROGRESS.md` 最上面「2026-11-28 2.5D 敘事運鏡系統（交接）」；`CAMERA-NARRATIVE.md`（尤其 §8、§8.1、§9）。評估新書畫風時載入 skill `leabook-camera-style`。記憶會自動載入（local-gpu-depthflow、camera-style-profiles）。

**已決定（不要重做、不要再問）**：六本 `camera_profile` 已定（各書 timeline.json，不要擅自改）；fusion 深度不用；把網從深度圖抹平不用（實測更糟）；細網頁改 push_in；破圖上限依畫風、不用單一全域值；預覽一律 480p，1080p 要使用者確認；本機 RTX 3050 可跑渲染＋深度，480p 不必開 Colab；開 Colab 前先問（T4 only）。

**現況**：工具、六本 profile、skill（規則樣本內 6/6、留一法 5/6）都完成並驗證；預檢 PREFLIGHT OK。

**下一步選項（每項先問使用者，再做；大工作用 subagent）**
1. 用新運鏡整本渲染一本 480p，並與舊版 Drift 對照：`camera_planner.py` → `camera_stretch_check.py --apply` → `camera_render_local.py <camera_script.json>`（輸出 depth_choreo480）→ `render_mv.py --depth`（深度資料夾指向 depth_choreo480）→ 抽格、SendUserFile。
2. 其餘三本（如果、像魚一樣跳、我愛的人）跑 camera_planner＋破圖檢查。
3. 規劃器改進：方向一致性改看主體螢幕位移、從音樂偵測 BPM、減少副歌重複的斜推。
4. Skill：使用者重新登入 claude CLI 後跑 `python -X utf8 ~/.claude/skills/leabook-camera-style/scripts/trigger_check.py ~/.claude/skills/leabook-camera-style/evals/trigger_eval.json --runs 2`；執行 4 個 skill eval。
5. `--camera` 在 Colab 1080p 實跑（要先問）。

## B. S9 1080p（原交接內容，未變）

工作目錄 C:\Users\user\claudecode\leabook-MV（Windows、PowerShell／Git Bash，不是 git repo，不要 commit）。學校教育用繪本 MV 專案：只做有歌曲的 6 本書，畫面只用插畫（DepthFlow 2.5D、全畫面 cover、60fps），螢幕下方顯示歌詞。回覆用繁體中文、簡潔。

**先讀**：`PROGRESS.md` 最上面「2026-11-28 S9 進度（交接）」那節；`PIPELINE-S9-RESEARCH.md`（設計、量測、審查、Colab 試跑全紀錄）；再載入 skill `leabook-mv-pipeline`（`~/.claude/skills/leabook-mv-pipeline/`，含 references/s8-upscale.md、s9-unimplemented.md〔已更新為 S9 現況〕、troubleshooting.md）。Colab 細節在 `COLAB-DEPTHFLOW-NOTES.md`。記憶索引（MEMORY.md）會自動載入。

**已決定的事（不要再問、不要重做）**
- 授權不用糾結（內部、非營利教學）。預覽一律 480p，使用者確認後才做 1080p。
- 歌詞字 1.5 倍、每行 ≤14 字；編碼 crf18＋bframes=0；每本片頭 3 秒／片尾 5 秒完整封面（book_cover），柔和淡出淡入。
- Colab：**只用 T4**（`--gpu T4`；L4 試過一次 VM 看門狗驗證失敗、使用者決定先不測；A100 不測）；session 名稱唯一（不含 colab/active/sessions/found/server/T4/L4/book 等詞）；只停自己的 session；開機前 preflight；結束確認自己的 session 已停；**安裝任何新東西前先問使用者**；開 Colab 前先跟使用者確認。餘額 515.44（2026-11-28 試跑後）。
- G1／G2（以及未來 G3）只有使用者說 OK 才能 approve，不得自行通過。
- 放大：4x＝《如果》《我們的故事》《像魚一樣跳躍》《我想回去的地方不叫家》；2x blend＝《親愛的小楊桃》《蹦蹦跳跳的我》。放大圖在 `_hires_stage/<book>/out/`（六本都已完成、S8 全 PASS）。
- S9 設計（使用者 2026-11-28 確認）：衍生 `timeline_hires.json`（`make_hires_timeline.py` 產生，原 timeline 不動）、1080p 深度全 42 鏡頭用 T4 重算、S9＋G3 進 pipeline、成品 `03-mv-out/<book>_1080p.mp4`（含封面縮圖，不覆蓋）。同圖重複出現的鏡頭差異屬前半段（S3／S5），S9 不處理。

**目前狀態（S9 第一本：《我想回去的地方不叫家》）**
- 已完成並驗證：`tools/pipeline/make_hires_timeline.py`；`tools/render_mv.py`（hires 支援＋多執行緒 `--jobs` 預設 8，輸出與原版逐位元相同，備份 `render_mv.py.orig-pre-threads`）；`tools/colab_depthflow_book.py`（hires、GPU 型號斷言、`--fallback-gpu none`／`--no-fallback`、看門狗驗證、session 唯一性、stop 確認、check_clips 驗寬高幀數、VM 日誌、失敗保留 VM＋自動救援迴圈、STOP REFUSED 救援、save_vm_logs 保活）；`tools/colab_l4.py`（下載期間 `vm_keepalive` 保活、pack 下載逾時依大小）；兩個看門狗 salvage 納入 `/content/deliver`。各檔有 `.orig-pre-*` 備份。
- Colab 實測（T4）：3 鏡頭試跑成功（0.05 units）；9 鏡頭＋中斷再續跑救援演練成功（成品救回、framemd5 逐一相同）；整本渲染預估約 8 分鐘、總計 12–14 分鐘、約 0.15–0.3 units（外推，未實測）。
- **尚未做**：整本 42 鏡頭 1080p 深度（等使用者說開）；合成 1080p（`render_mv.py timeline_hires.json --height 1080 --depth-dir <depth 資料夾>`，預計約十分鐘等級，未實測全曲）；`pipeline.py` 的 S9／G3／verify 與 skill 的 s9 文件正式化；G3 使用者審片；`make_final.py` 出 `_1080p.mp4`。
- 已知未驗證：1080p 深度合成路徑（`--depth-dir` 配真實 1080 鏡頭）、保活與大檔下載並行在真 VM 的影響、2blend 書的 hires 產生器、整本記憶體／時間。
- 蹦蹦跳跳的我 c18 無 focus，使用者標「暫定」；進 1080p 前先問審查完了沒；它的 hires 版要用原版 timeline.json（與使用者核可的 480p `timeline_clean` 不同），需先徵求同意。

**你的任務（接續）**
1. 先確認現況：`colab sessions`（應為空）、`colab usage`、`pipeline.py report`。
2. 問使用者：開整本 42 鏡頭 T4 1080p 深度嗎？核可後依 `PIPELINE-S9-RESEARCH.md` 與 PROGRESS 交接節的指令跑（`--only` 不加、`--outdir depth_gpu1080_full42`、`--timeout-min 25`、唯一 `-s` 名稱）；結束確認 session 已停、回報起訖 units、檢查 42 個 shot 與 check_clips。
3. 合成 1080p（新檔名，不覆蓋）、抽格檢查，用 SendUserFile 傳給使用者，停下來等 G3 決定。
4. 使用者核可後：把 S9／G3 寫進 `pipeline.py` 並讓 `verify` 能檢查、更新 skill 的 s9 文件、`make_final.py` 出 `03-mv-out/<book>_1080p.mp4`。實作用 subagent（程式、審查、測試分開），每步完成傳結果後停下等使用者決定。
- 選做（要先問）：整本前再修的低風險項（看門狗 salvage 條件補 `deliver/depth`、`budget_warning` 高估開機時間、`VM_HB_MIN` 5→8–10、`RESCUE_LOOP_MIN` 10→15）；S8 小補強（webp 16383px 檢查、manifest-vs-in 比對）；準備流程優化（合併 putdir、準備與上傳重疊、驗證挪到停機後，約省 1–2 分鐘，使用者說先不優化）。
