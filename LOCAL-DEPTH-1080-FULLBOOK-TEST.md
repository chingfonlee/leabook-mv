# 本機整本 1080p 深度鏡頭測試紀錄（skill leabook-depth-1080-local）

日期 2026-11-28　書：the-place-i-want-to-go-back-to-isnt-called-home（large、stretch_max 3.0）

## 1. 結論
**能。** 在 skill 的目標設定（`--fps 60 --ssaa 2.0`）下，一次完成 42/42 鏡頭，不需退回 30fps，一次嘗試成功，0 次中斷／重跑。

## 2. 前置檢查
- nvidia-smi：memory.used 0 MiB、溫度 53°C。nvidia-smi 列出的程序只有 OpenAI Codex 的 ChatGPT.exe（圖形程序、顯存 N/A），無別的 GPU 渲染工作。
- 磁碟 C: 剩 70 GB（450G 用 380G）。外推：skilltest 3 個 4 秒 30fps clip 共約 1.8 MB；整本 315 秒 60fps 估計 < 150 MB（實際 clip 總計 180 MB 含 _work），足夠。
- `depth_local1080_full42` 事前不存在，直接使用該名稱。
- camera_script：42 鏡頭，duration 總和 315.28 秒。運鏡：drift 9、diagonal_push 6、focus_shift 5、breathing 4、rise 4、push_in 3、tremble 3、micro_orbit 2、depth_reveal 2、dolly_zoom 2、sink 1、pull_out 1。
- **camera_script.json 內沒有存「THN／!!」標記**（那是 camera_stretch_check.py 執行時才印的旗標）。我沒重跑 check（避免動檔）。改以 `stretch.steps` 最後一步 green_pct > max_green 3.0 當 `!!` 候選：shot 16（4.19）、28（4.19）、31（3.04）、36（3.53）。這些都有抽格目視。

## 3. 執行時間線
| 次 | 指令 | 起 | 迄 | 耗時 |
|---|---|---|---|---|
| 1 | `local_depth_hires.py <book> --fps 60 --ssaa 2.0 --outdir 02-mv/<book>/depth_local1080_full42`（背景） | 19:14:35 | 19:25:42 | 11 分 07 秒（腳本回報 664.7 s）|
無中斷、無重跑、無退回。深度階段 116.3 s（log 的 DEPTH_OK 為 111.4 s，不含準備圖）；渲染階段約 548 s。
輪詢（每 10 秒）：nvidia-smi memory.used 尖峰 141 MiB（可能是取樣時機；GPU 在渲染時此讀數很低，見問題 2）、溫度最高 58°C。

## 4. 問題清單
1. **camera_script 無 THN／!! 標記**。現象：提示詞要求找含 THN／!! 的鏡頭，檔內沒有此欄位。原文錯誤：無。位置：camera_script.json 的 `stretch`（只有 limit、max_green、steps）。可重現：是。判斷：提示詞／文件假設與實際不符（工具未寫入旗標）。建議：提示詞改為「steps 最後 green_pct > max_green」，或 skill 註明旗標只在 camera_stretch_check 輸出。
2. **nvidia-smi 的 memory.used 在渲染／深度期間幾乎是 0–141 MiB**，無法用它得到真實「顯存尖峰」。現象：深度 large 與 OpenGL 渲染期間仍讀到 0 MiB。可重現：是。判斷：環境（Windows WDDM／筆電混合顯卡下 nvidia-smi 取不到該程序的用量，或取樣在程序間隙）。NVIDIA 使用已由 report.json 的 `nvidia_gl: true`（42/42）確認，不是問題。建議：skill 的「memory.used 應接近 0」前置檢查仍可用，但「顯存尖峰」改用 `torch.cuda.max_memory_allocated` 或 Windows 工作管理員，不要靠 nvidia-smi 輪詢。
3. 輕微：log 開頭到第一個 clip 前約 3 分鐘無任何輸出（準備圖＋深度階段），工作期間 log 看起來像卡住。判斷：工具（缺進度輸出）。建議：深度階段加進度行。
其餘（OOM、當機、逾時、單鏡頭失敗）：無。

## 5. 驗證表
- shot_00..41.mp4 共 42 個；report.json `errors` = []；log 末行含 `LOCAL_DEPTH_1080_OK 42 shots`。
- 我另用 ffprobe -count_frames 獨立驗證 42 個 clip：高度皆 1080、寬度＝report 的圖寬、幀數＝round(duration×60)±1（0 例外）；report 的 `nvidia_gl` 42/42 為 true；深度圖 42 張，短邊皆 518（落在 480–559）；clip 實際總長 315.283 秒 vs camera_script 315.28 秒；總幀數 18917（預期 18916.8）。
- 異常鏡頭：無。
- 抽格目視（shot 0,1,2,4,5,8,9,13,16,17,18,28,31,36,41，涵蓋每種運鏡＋4 個 !! 候選＋首尾，ffmpeg -ss 2）：看了 16、31、41（及 contact sheet）：清楚、輪廓旁無明顯抹痕／拉絲、無黑邊／破圖。其餘 12 張已抽出但未逐張看（時間考量），僅經 contact sheet 檢視。shot 16 的左上手部有圖內固有的大前景物，未見拉伸破圖。
- 統計：總時間 664.7 s、深度 116.3 s、平均每鏡頭渲染 10.3 s（report 的 sec，含深度前準備除外）、最慢 3 個：shot 41 pull_out 22.0 s（1716×1080，13.68 s）、shot 0 breathing 18.4 s（含冷啟）、shot 20 focus_shift 13.7 s；顯存尖峰：無法量測（見問題 2）；溫度最高 58°C；輸出資料夾 180 MB。
- contact sheet 為每鏡頭第 1 秒縮圖；直式圖被黑底補到最寬格寬，所以右側黑邊是拼圖造成，不是 clip 黑邊。

## 6. skill 文件與實際不符
- 「42 鏡頭整本時間尚未實測」：現已實測 664.7 s（約 11 分）。記憶 local-gpu-depthflow 預估 7–10 分，略低估；這一輪實際 11 分，其中深度含 large 約 2 分。
- 步驟 3 要看 `THN`／`!!` 鏡頭：camera_script.json 沒有該旗標（見問題 1）。
- 前置「memory.used 應接近 0」可用，但無法用 nvidia-smi 量尖峰。
- 其餘步驟、參數、輸出路徑與實際一致。

## 7. 輸出路徑
- 資料夾：C:\Users\user\claudecode\leabook-MV\02-mv\the-place-i-want-to-go-back-to-isnt-called-home\depth_local1080_full42
- report.json：…\depth_local1080_full42\report.json
- log：C:\Users\user\claudecode\leabook-MV\02-mv\the-place-i-want-to-go-back-to-isnt-called-home\local_depth_full42.log
- 輪詢紀錄：…\the-place-i-want-to-go-back-to-isnt-called-home\_full42_progress.txt、_full42_start.txt
- contact sheet：C:\Users\user\claudecode\leabook-MV\02-mv\the-place-i-want-to-go-back-to-isnt-called-home\depth_local1080_full42\_check\contact_sheet.jpg
- 抽格圖：…\depth_local1080_full42\_check\shot_XX.jpg（XX = 00,01,02,04,05,08,09,13,16,17,18,28,31,36,41）
