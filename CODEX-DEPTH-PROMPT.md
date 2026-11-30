# 給 Codex 的提示詞：leabook-MV 六本書 2.5D 敘事運鏡＋深度圖（480p，本機）

（下面整段貼給 Codex）

---

你在 Windows 上工作，專案目錄 `C:\Users\user\claudecode\leabook-MV`（不是 git repo，不要 commit，不要 git init）。回覆用繁體中文、簡潔。

## 這個專案在做什麼
學校內部、非營利的教學用繪本 MV。共 6 本有歌曲的繪本，每本做成一支 MV：畫面只用書裡的插畫，用 DepthFlow 做成 2.5D 視差動態鏡頭（全畫面、60fps），螢幕下方顯示歌詞，片頭 3 秒、片尾 5 秒放完整封面。不重畫人物，也不用 AI 影片模型。

這次的工作是「2.5D 敘事運鏡系統」。以前每個鏡頭都是「每兩鏡換一次方向的 Drift」，現在改成依劇本決定：依歌詞情緒、歌曲段落、同一頁第幾次出現來選 15 種運鏡之一。另外依每本書的畫風，決定深度模型（small／large）和破圖上限（stretch_max）。這一步的目的，是用新運鏡把每本書的深度圖和 480p 鏡頭在本機做出來，讓使用者和舊版 Drift 比較。

## 先讀（依序）
1. Skill（照它做事）：`C:\Users\user\.claude\skills\leabook-camera-style\SKILL.md`；規則細節在同資料夾的 `references\rule.md`。這是 Claude Code 的 skill 格式，你直接讀 SKILL.md 當作作業規範就好。
2. `PROGRESS.md` 最上面「2026-11-28 2.5D 敘事運鏡系統（交接）」那一節。
3. `CAMERA-NARRATIVE.md` §8、§8.1、§9（深度圖 518、破圖、六本書的畫風設定）。

## 環境
- 所有指令都在專案根目錄執行，並設定環境變數 `PYTHONUTF8=1`。
- DepthFlow venv：`tools\.venv-depthflow\Scripts\python.exe -X utf8`（以下簡寫 `DFPY`）。torch 版本是 cu132，跑在本機 RTX 3050 Laptop（4 GB）上。
- 確認真的用到 GPU：渲染 log 要出現 `OpenGL Renderer: NVIDIA GeForce RTX 3050`。如果是 Intel Iris，停下來回報。
- 一次只跑一本書，不要平行跑（只有 4 GB VRAM）。每本可能要幾分鐘到十幾分鐘，請在背景執行並把輸出寫進 log 檔。

## 六本書（`02-mv\` 下的資料夾）與已定的 camera_profile
| 資料夾 | 書名 | depth_model | stretch_max |
|---|---|---|---|
| dear-xiao-yangtao | 親愛的小楊桃 | small | 1.5 |
| the-place-i-want-to-go-back-to-isnt-called-home | 我想回去的地方不叫家 | large | 3.0 |
| bouncing-jumping-me | 蹦蹦跳跳的我 | small | 1.5 |
| if-normals-story | 如果 | small | 1.2 |
| leap-like-a-fish | 像魚一樣跳躍 | large | 1.5 |
| the-people-i-love-the-songs-i-love | 我愛的人我愛的歌 | small | 1.2 |

各書的 `timeline.json` 裡都已經有 `camera_profile`，工具會自動讀。**不要改、不要覆寫**，也不要重跑 style probe（`preview\camera_style_probe\` 都已完成）。

## 每本書的步驟
每本先看狀態，再決定從哪一步開始：
- `camera_script.before_stretch.json` 已存在 → 規劃和破圖檢查都已做完，直接跳到步驟 C（目前只有 dear-xiao-yangtao 是這樣）。
- 只有 `camera_script.json`、沒有 before_stretch → 從步驟 B 開始（the-place…、bouncing-jumping-me）。
- 兩個都沒有 → 從步驟 A 開始（if-normals-story、leap-like-a-fish、the-people-i-love…）。
- 已經有 `camera_script.json` 的書，**不要重跑規劃器**，否則會蓋掉已經套用的結果。

A. 規劃：`python -X utf8 tools\camera_planner.py 02-mv\<book>\timeline.json --seed 7`，會產生 `camera_script.json`。
B. 破圖檢查：`DFPY tools\camera_stretch_check.py 02-mv\<book>\camera_script.json --apply`（會自動留 `.before_stretch.json` 備份）。記下輸出裡的 `FIX`（強度已調降）、`THN`（細線結構改成 push_in）、`!!`（仍超標）各是哪幾個鏡頭。
C. 深度圖＋480p 鏡頭：`DFPY tools\camera_render_local.py 02-mv\<book>\camera_script.json`
   - 深度圖會寫到 `02-mv\<book>\depth_choreo480\_work\depth\shot_XX.npy`；depth_model 是 large 的書，資料夾名稱是 `depth_large`。
   - 鏡頭會寫到 `02-mv\<book>\depth_choreo480\shot_XX.mp4`，另外產生 `grid.mp4`。
D. 驗證：
   - `.npy` 的數量要等於 camera_script 的鏡頭數；每張是 float32、數值 0..1、短邊約 504–518（518 是 Depth Anything V2 固定的推論尺寸，這是正常的，不是錯誤）。
   - 每個 mp4 都能用 ffprobe 讀，高度 480，片長和 camera_script 裡的 duration 相符。
   - 對 `THN` 和 `!!` 的鏡頭各抽 2–3 格存成 jpg，放在 `02-mv\<book>\preview\codex_check\`。

**整本 MV 合成（`render_mv.py --depth --depth-dir ...depth_choreo480`）先不要做**，等使用者看過鏡頭再說。

## 不能做的事
- 不開 Google Colab，不跑任何 1080p（1080p 一定要使用者先核可）。不花 Colab units。
- 不安裝、不升級任何套件，不下載新模型（small／large 都已經在 HuggingFace 快取裡）。
- 不修改 `tools\` 下的程式。真的有 bug 就停下來回報，附上錯誤訊息和你建議的改法，等使用者決定。
- 不改 `timeline.json`、`timeline_clean.json`、`timeline_hires.json`、`camera_profile`。不刪除、不覆蓋任何既有的 `depth_*` 資料夾或 mp4。
- 不用 `--depth-method fusion`，不把網子從深度圖抹平（都試過，效果更糟）。
- 不要用一個全域的破圖上限套所有書。
- bouncing-jumping-me 的 c18 沒有 focus，使用者標記為「暫定」，照常跑，但在回報裡註明。

## 做完回報（每本一段，最後總表）
- 從哪一步開始、跑了哪些指令、各花多久。
- 鏡頭數、`.npy` 數、mp4 數是否一致；深度圖尺寸範圍。
- `FIX`、`THN`、`!!` 各是哪些鏡頭（shot_id、頁碼）。
- 輸出資料夾和抽格圖的絕對路徑。
- 任何錯誤、警告，或和本提示詞不一致的地方。

建議順序：先做 dear-xiao-yangtao（只要步驟 C）。驗證通過、回報之後，再一本一本做下去。
