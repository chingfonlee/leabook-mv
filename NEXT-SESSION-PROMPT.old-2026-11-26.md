# 新 session 提示詞（整段貼給新的 Claude session）

工作目錄 C:\Users\user\claudecode\leabook-MV（Windows、PowerShell／Git Bash，不是 git repo，不要 commit）。這是學校教育用繪本 MV 專案（歌曲＋插畫＋螢幕歌詞）。

**先讀這三份，再動手**：`COLAB-DEPTHFLOW-NOTES.md`（現行做法、遇到的問題、實測數字、待辦——最重要）、`PROGRESS.md`（專案現況）、`TASKS.md`（任務 3 的對照結果）。

**已決定的事（不要再問、不要重做）**
- 畫面效果走 DepthFlow 2.5D（和原插畫一致最重要）；Wan2.2、SHARP 不做。
- 授權不用糾結（內部、非營利教學，台灣），不要再提授權警告。
- 使用者最在意的是**盡量縮短 Colab 的 VM 時間（units）**。預覽一律 480p，使用者確認後才做 1080p。
- DepthFlow 預設用 **T4**（L4 當備援）。結束一定關機，並用 `colab sessions`／`colab usage` 確認 `Active assignments: 0`，且沒有殘留的 colab 相關 python 程序。回報起訖 units（目前餘額約 517.92）。
- 做完先把結果（檔案用 SendUserFile 傳）給使用者看，**停下來等使用者決定**，不要自行進行下一步。

**你的任務（依序，做完一項回報再做下一項）**
1. 先問使用者：要做哪一本的 480p 確認？（《如果》本地已有 480p 2.5D 版；另四本 `dear-xiao-yangtao`、`leap-like-a-fish`、`the-people-i-love-the-songs-i-love`、`the-place-i-want-to-go-back-to-isnt-called-home` 還沒有 timeline.json，要先抽歌詞、辨識歌詞時間、寫 timeline，流程見 PROGRESS.md）。
2. 開機前先跑 `python -X utf8 tools/colab_depthflow_book.py --preflight-only`，必須通過。
3. 用三張《如果》圖驗證「縮短環境準備」：
   `python -X utf8 tools/colab_depthflow_book.py 02-mv/if-normals-story/timeline.json --only 1,5,7 --redo --outdir 02-mv/if-normals-story/depth_gpu480_test9 -s book`
   跑完讀 `/content/prep_times.log` 印出的各子步驟秒數（DepthFlow 環境＝`depthflow.sh fast`／EGL 函式庫／GL 檢查），以及 `tools/.colab_calls.log` 裡的逾時與耗時；`fast` 若失敗會自動退回完整安裝，要記下失敗原因。回報這輪 VM 時間、units，和下一個最大瓶頸。
4. 依數字決定要不要做 NOTES 第 5 節的縮短項目（EGL 快取、`h264_nvenc` 或調整平行數等），一次只改一項、改完先跑預檢再實測，並把結果寫回 `COLAB-DEPTHFLOW-NOTES.md`。
5. 在使用者選定的那一本上跑完整的 480p DepthFlow，合成 480p MV（`tools/render_mv.py`，見 PROGRESS.md），抽每鏡頭一格做 contact sheet 檢查沒有破圖，再傳給使用者。

**要特別小心的地方（都踩過）**
- 偶發的 `colab exec` 單次呼叫卡住（Windows 上）；用短逾時＋重試，不要設長逾時。
- 成品只在 VM 上時**不要關機**；下載失敗用 `--download-only` 救援。不要把下載和 `stop` 串在同一行。
- 不要在流程執行時修改 `tools/colab_l4.py`；改了任何啟動／下載邏輯就把測試加進 `tools/colab_preflight.py`。
- 寫 Python 字串含 `\n` 時用 Write／Edit 工具，不要用 bash heredoc 裡的 python 程式碼，易變成真換行造成語法錯誤。
- 回覆用繁體中文、簡潔，直接講結果；不要貼大段程式碼。
