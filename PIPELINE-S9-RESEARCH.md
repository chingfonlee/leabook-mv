# S9（1080p）設計與渲染加速研究紀錄（2026-11-28）

第一本：《我想回去的地方不叫家》（the-place-i-want-to-go-back-to-isnt-called-home，4x 放大）。
輔助腳本與試驗版在 `S9-research/`（verify_s9_speed.py、bench_single.py、gpu_proxy.py、render_prof.py、render_mv_fast.py）。

## 1. 已定設計（使用者 2026-11-28 確認）
- **放大圖接法**：衍生 `02-mv/<book>/timeline_hires.json`（由 `tools/pipeline/make_hires_timeline.py <book>` 產生，不手寫；原 timeline.json 不動）。新增欄位 `hires_dir`（`_hires_stage/<book>/out`）、`hires_scale`（4x→4、2blend→2）。有 `hires_dir` 時 `render_mv.py`、`colab_depthflow_book.py` 直接讀 `<hires_dir>/<key>.webp`（封面讀 `cover.webp`），不再用 pages_dir＋crops；沒有 `hires_dir` 時行為與原本完全相同。
- **產生器檢查**：每個 shot key 的放大圖存在、尺寸＝manifest size×scale、長寬比＝timeline crop；cover.webp 存在；已有 timeline_hires.json 拒絕覆蓋（`--force` 舊檔改名 `.bak-<時間>`）；bouncing-jumping-me 直接拒絕（要用原版 timeline.json、c18 暫定，另案）。
- **1080p 深度**：全 42 鏡頭用 T4 重算，`colab_depthflow_book.py` 讀 timeline_hires.json、`--height 1080`、輸出 `depth_gpu1080/`。鏡頭方向、推拉、時長沿用 480p 規則。
- **關卡與成品**：S9（深度＋合成 1080p）＋ G3（使用者看過才 approve）進 pipeline；成品 `03-mv-out/<book>_1080p.mp4`（含封面縮圖，不覆蓋）。**尚未實作 pipeline.py 的 S9／G3／verify。**
- 同一張圖重複出現時鏡頭動作由「鏡頭編號 i」決定（方向 `(i//2)%2`、推拉 `i%2==0`、平移軸由長寬比決定）；此書 42 鏡頭只用 17 張圖。沒有程式檢查重複畫面的鏡頭差異，使用者指示這屬於前半段（S3／S5）的事，S9 不處理。

## 2. 第一步程式實作結果
- 新增 `tools/pipeline/make_hires_timeline.py`；改 `tools/render_mv.py`、`tools/colab_depthflow_book.py` 支援 `hires_dir`。
- 測試：timeline_hires.json 除新增兩欄位外與原檔逐項相同；1080p 平面片段 1920×1080、60fps；封面段正常；`--preflight-only` PREFLIGHT OK；480p 舊流程無回歸。
- 未測：1080p 深度合成（無 depth_gpu1080）、2blend 的書（dear-xiao-yangtao）。

## 3. 渲染為何慢（量測）
- 瓶頸是 `render_mv.py` 每格單執行緒 `Image.transform(EXTENT, BICUBIC)`（約 0.25 秒／格，交叉淡化算兩次），只跟輸出像素數有關，與來源圖大小無關（放大圖只讓啟動多約 16 秒）。ffmpeg 編碼、管線寫入、ass 燒入都跟得上。
- 分項（原版單執行緒，120 格 32.5 秒）：啟動 29%、transform 60%、漸層合成 3%、tobytes 2%、管線 2%、收尾 2%。
- 平面與深度路徑瓶頸相同（深度鏡頭還要多解碼 1080p rawvideo，未測）。
- **計時注意**：電腦忙碌時數字約差 3 倍（背景負載來源未查出）。量測要看 CPU 基線、重複 3 次取中位數。

## 4. 加速方案與結果
| 方案 | 實測（安靜時段，2 秒片段） | 畫面 |
|---|---|---|
| 原版 | 32.8 秒 | 基準 |
| 多執行緒 jobs 4 | 11.9 秒（2.77×） | 逐位元相同 |
| jobs 8 | 8.8 秒（3.73×） | 逐位元相同 |
| jobs 14 | 7.6 秒（4.32×） | 逐位元相同 |
- 單張大圖 1080p（120 格）：cover.webp（6400×3108）原版 95.5 ms／格、jobs 14 約 12.4 ms；p03.webp（3144×3076）93.3→12 ms。
- 改重取樣（resize box、BILINEAR、reduce(2)）：PSNR 33–42 dB（門檻 50），會改畫面且速度不穩，**不採用**。
- 全曲外推（未實測整首）：原版約 39 分、多執行緒約 9–10 分。
- 驗證（verify_s9_speed.py）：framemd5／sha256 逐位元、PSNR=inf、SSIM=1.0、crf=18／bframes=0（x264 SEI）、歌詞 Fontsize 93、480p 平面與深度無回歸、19 個抽格時間點 md5 相同、記憶體峰值 2.9 GB（上限 8 GB）、89 個既有檔 sha256 前後相同。
- **決定（使用者）：套用多執行緒版，jobs 預設 8。**

## 5. render_mv_fast.py 程式審查發現
- 高：`ClipReader.close()` 沒清 `cache`，關閉後仍留 48 格；1080p 深度鏡頭 42 支約 11.7 GB，超過上限 → 要在 close() 加 `self.cache.clear()`。
- 中：jobs≥25 時（pending 視窗 jobs×2 ≥ 快取 48）取到視窗外的格會悄悄回傳錯誤畫面 → 限制 jobs 範圍。
- 鎖、輸出順序、殘留程序皆正常（錯誤路徑測過無殘留 ffmpeg）。

## 6. GPU 評估（只評估，沒開 Colab）
- 本機 RTX 3050 代理測試約 14 ms／格，與 14 執行緒 CPU（12 ms）相當；x264 與 ass 燒入必須留在 CPU，GPU 最多把全曲從約 10 分縮到約 5 分。
- units／小時：T4 約 1.24、L4 約 2.33（COLAB-DEPTHFLOW-NOTES.md）；A100 文件找不到，需使用者提供。
- 傳輸：上傳約 125 MB（放大圖 119.3＋歌 5.3），下載成品約 640 MB（±30%）。
- NVENC：T4、L4 有，A100 沒有（憑記憶，未核對）；改用 NVENC 會違反 crf18／bframes=0，不採用。
- 結論：T4（約 2 vCPU，x264 反而可能比本機慢）、L4（省不到 5 分卻要付傳輸與 units）、A100（無 NVENC、資訊不足）都**不建議**；GPU 搬運亦無法與原版逐位元一致。
- 憑記憶、未連網核對：GPU 規格、A100 無 NVENC。

## 7. 待辦／風險
- **已套用**多執行緒版到 `tools/render_mv.py`（jobs 預設 8、允許 1..16 且 jobs×2<48；`ClipReader.close()` 清快取）。備份 `tools/render_mv.py.orig-pre-threads`。驗證 76 PASS／0 FAIL：1080p 封面／淡化／歌詞／片尾與 480p 平面／深度，對原版皆逐位元相同（jobs=8 與 `--jobs 1`）；jobs 30／0／17 報錯退出；記憶體峰值 2.6 GB；無殘留 ffmpeg；89 個既有檔不變。1080p xfade 2 秒片段 77.9→17.0 秒。僅測短片段，全曲未實測，1080p 深度路徑仍待真實鏡頭驗證。
- 1080p 深度路徑（`--depth-dir`）只在 480p 驗過，需用真實 depth_gpu1080 再驗記憶體與逐格。
- Colab 驗證：預檢→唯一 session 名、T4、看門狗、先少量鏡頭試跑 1080p，再全 42 鏡頭；用完確認停機並記 units。
- pipeline.py 的 S9／G3／verify、skill 的 s9 文件尚未寫。
- 全曲實測時間、2blend 書的產生器未測。

## 8. Colab 試跑與救援演練（2026-11-28，T4）
- **T4 3 鏡頭（--only 0,3,12）**：Tesla T4 斷言通過、兩層看門狗驗證通過；658×1080／1104×1080／1062×1080，幀數 516／498／396；渲染 43 秒；開機到結束 4.7 分；0.05 units；STOP CONFIRMED。（log：02-mv/<book>/depth_run_1080_t4.log、輸出 depth_gpu1080_t4/）
- **L4 3 鏡頭**：GPU 型號斷言通過（NVIDIA L4），但 VM 看門狗驗證失敗（start 輸出沒有 VMWD 行），腳本依設計中止並 stop；未產出鏡頭；開機 3.5 分；0.09 units。原因未查明（當時沒存 start 完整輸出）。**使用者決定 L4 先不測**。
- **T4 9 鏡頭正常跑（第一次演練，中斷機制因 wrapper 觸發字串錯誤未啟動）**：9 鏡頭平行渲染 104 秒（每鏡頭 23–38 秒、平均約 11.6 秒）；整本 42 鏡頭渲染預估約 8 分鐘；0.09 units。
- **T4 中斷＋救援演練（第二次，session rescue-dr1128b）**：VM 上出現 1/9 個鏡頭時模擬 Ctrl-C → 腳本保留 VM＋fuse＋印救援指令（BOOK_DEPTH_INCOMPLETE）→ 約 1 分內用 `--download-only` 救回 pack_01（9 檔 16 MB），9 個鏡頭 check_clips 通過、STOP CONFIRMED；累計 0.03 units。9 個鏡頭的 framemd5 與第一次演練逐一相同（0／3／12 號也與 3 鏡頭試跑相同）→ 鏡頭輸出可重現。
- 目前 Colab 無 session、餘額 515.44。
- **整本前待修（複審建議，尚未做）**：R3 下載重試期間不續 VM 心跳（單一卡住 pack 重試約 5.4 分鐘會超過 5 分鐘心跳）；R2 fuse 12 分鐘不等於救援窗口（實際是最後一次 VM 呼叫起 5 分鐘）；R1 STOP REFUSED 路徑沒有 fuse；看門狗 salvage 條件補 `deliver/depth`；budget_warning 的開機估計過高（實測約 2–3 分）；整本建議 `--timeout-min 25`。
