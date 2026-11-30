# Subagent 提示詞：用 skill `leabook-depth-1080-local` 在本機整本跑完《我想回去的地方不叫家》1080p 深度鏡頭

你是測試執行者。目的：驗證 skill `leabook-depth-1080-local`（`C:\Users\user\.claude\skills\leabook-depth-1080-local\SKILL.md`）能不能在本機（RTX 3050 Laptop 4 GB）**一次把整本書 42 個鏡頭做完**；做不完或有任何問題，**全部如實記錄**。這是測試，不是要你把它修好。與合成成品 MV 無關，不要跑 `render_mv.py`。回覆用繁體中文、簡潔。

## 專案背景
`C:\Users\user\claudecode\leabook-MV`（Windows、不是 git repo、不要 commit）。學校內部教學用繪本 MV：只用插畫做 2.5D（DepthFlow）視差鏡頭。這本書是 `02-mv/the-place-i-want-to-go-back-to-isnt-called-home`（深度模型 large、stretch_max 3.0，已寫在 timeline.json 的 camera_profile，不要改）。S8 放大後的 1080p 級插畫在 `_hires_stage/the-place-i-want-to-go-back-to-isnt-called-home/out/`，`timeline_hires.json`、`camera_script.json`（42 鏡頭）都已存在。本機不用 Colab、也不用考慮 Colab。

## 先讀
1. skill：`C:\Users\user\.claude\skills\leabook-depth-1080-local\SKILL.md`（照它的流程做）。
2. 腳本：`tools/local_depth_hires.py`（開頭 docstring 與程式）。
3. 記憶中的 `local-gpu-depthflow`：`C:\Users\user\.claude\projects\C--Users-user-claudecode-leabook-MV\memory\local-gpu-depthflow.md`。
已知：深度圖短邊 518 是 Depth Anything V2 固定行為，不是錯誤。

## 環境
- 指令在專案根目錄，設 `PYTHONUTF8=1`；DFPY = `tools/.venv-depthflow/Scripts/python.exe -X utf8`。
- 一次只跑一個 GPU 工作，**不要平行**。
- 長時間指令用背景執行（run_in_background）並把輸出寫進 log，等完成通知；不要用 sleep 輪詢、不要重複啟動同一個指令。

## 禁止
- 不開 Colab、不跑 `colab` 指令；不安裝／升級套件、不下載模型。
- 不修改 `tools/`、skill、`timeline*.json`、`camera_script.json`、`camera_profile`。
- 不刪除、不覆蓋任何既有的 `depth_*` 資料夾（含 `depth_gpu480`、`depth_gpu1080_*`、`depth_local1080_skilltest`）。
- 不跑 `render_mv.py`、不做 1080p 成品合成、不 approve 任何 gate。
- 發現 bug 不要改程式；記錄錯誤、你的判斷、建議改法即可。

## 步驟
**0. 前置（記錄結果）**
- `nvidia-smi`：memory.used 應接近 0；若有別的程序在用 GPU（可能是別的 agent 在渲染），記錄是誰（`Get-Process`/nvidia-smi 的 process），**不要殺它**，等它結束或回報後停止。
- 磁碟剩餘空間（專案所在磁碟）；估算 42 個 1080p 60fps clip 需要多少（用先前 `depth_local1080_skilltest` 的 3 個 clip 大小外推），不足就回報、不要開跑。
- 確認 `02-mv/<book>/depth_local1080_full42` 不存在（存在就改用 `depth_local1080_full42b`，並記錄）。
- 記錄 camera_script 的鏡頭數、各鏡頭 duration 總和、含 `stretch` 標記 THN／!! 的鏡頭。

**1. 整本，目標設定（skill 步驟 4）**
```
DFPY tools/local_depth_hires.py the-place-i-want-to-go-back-to-isnt-called-home --fps 60 --ssaa 2.0 --outdir 02-mv/the-place-i-want-to-go-back-to-isnt-called-home/depth_local1080_full42 > 02-mv/the-place-i-want-to-go-back-to-isnt-called-home/local_depth_full42.log 2>&1
```
背景執行。進行中最多每隔一段時間（等通知之間可看一次）讀 log 尾端與 `nvidia-smi --query-gpu=memory.used,temperature.gpu --format=csv,noheader`，記下顯存尖峰、溫度。腳本會跳過已存在的 clip，所以中斷後用**同一個指令**重跑就會續做；每次中斷／重跑都要記錄（原因、已完成幾個、花多久）。

**2. 若失敗（OOM、當機、逾時、單一鏡頭失敗等）**
- 先把失敗原因原文記下（錯誤訊息、發生在第幾個鏡頭、哪一階段：深度／渲染）。
- 單一鏡頭失敗：記錄後用 `--only <那個index>` 重試一次；仍失敗就記錄並繼續其他鏡頭。
- 整體 60fps／ssaa 2.0 失敗或太慢：改用 skill 寫的退回設定 `--fps 30 --ssaa 1.5`，**輸出到新資料夾**（`depth_local1080_full42_30fps`），並記錄為「60fps 版無法完成，退回 30fps」。兩種都失敗就如實回報，不要再亂試別的組合；最多 2 次完整嘗試。

**3. 驗證（對成功產出的資料夾）**
- `shot_00..41.mp4` 共 42 個、`report.json` 的 `errors` 為空、輸出含 `LOCAL_DEPTH_1080_OK 42 shots`。
- 每個 clip：高度 1080、寬度＝對應圖、幀數＝round(duration×fps)±1、`nvidia_gl` 為 true；深度圖數量 42、短邊 480–559；總長度與 camera_script 的 duration 總和吻合。
- 抽格：對 THN／!! 鏡頭、每種運鏡各一個、和第一個與最後一個鏡頭，各抽 1 格（`ffmpeg -ss 2 -i ... -frames:v 1`），存到 `<outdir>\_check\`，用 Read 目視：清楚度、輪廓旁有無抹痕／拉絲、有無黑邊／破圖。另做一張 contact sheet（所有 42 個鏡頭的縮圖拼成一張 jpg）。
- 記錄：總時間、深度階段時間、平均每鏡頭秒數、最慢的 3 個鏡頭、顯存尖峰、總檔案大小。

**4. 寫紀錄**
把全部結果寫成 `C:\Users\user\claudecode\leabook-MV\LOCAL-DEPTH-1080-FULLBOOK-TEST.md`，包含：
1. 結論一句話：skill 能／不能一次做完整本（以及在哪個設定下）。
2. 前置檢查結果。
3. 執行時間線（每次啟動／中斷／重跑、指令、起訖、耗時）。
4. **問題清單**：每一項寫「現象、原文錯誤訊息、發生位置、是否可重現、你的判斷（工具／skill／環境）、建議改法」。沒有問題就寫「無」。
5. 驗證表（42 鏡頭是否全過；異常鏡頭列出 index、頁碼、運鏡、問題）。
6. skill 文件與實際不符的地方（例如步驟、參數、預估時間說錯），逐條列。
7. 輸出路徑（資料夾、report.json、log、contact sheet、抽格圖，皆絕對路徑）。

## 完成後回報（給我）
最多 15 行：結論、總耗時、成功鏡頭數／42、設定（fps／ssaa）、遇到的問題數量與最嚴重的 3 個、紀錄檔絕對路徑、contact sheet 絕對路徑。不要貼大段 log。
