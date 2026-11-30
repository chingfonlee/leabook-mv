# Colab 上跑 DepthFlow：目前做法、遇到的問題、待辦（2026-11-26 整理）

給接手的 session 看。專案背景在 `PROGRESS.md`、`TASKS.md`（任務 3 結果在那裡）、`COLAB-L4-PLAN.md`。本檔只講「怎樣用最短的 Colab 時間把一本書的 DepthFlow 鏡頭做完」。

## 0. 使用者的決定與偏好（照做，不要再問）
- 使用者要的是「畫面簡單動一下、和原插畫一致」。任務 3 對照後方向：DepthFlow（或日式分層）；Wan2.2 會重畫人物，不採用。
- **授權不用糾結**：內部、非營利教學，台灣，任何開源模型都可用（已存記憶 `leabook-mv-usage-license`）。不要再提授權警告。
- **重點是縮短 Colab 的 VM 時間（units）**。預覽一律 480p，確認後才做 1080p。
- DepthFlow 只需要輕量 GPU，**預設用 T4**（約 1.24 units/小時，L4 是 2.33），L4 當備援；SAM2／Wan2.2 才需要 L4。
- 結束一定關機，並用 `colab sessions`／`colab usage` 確認自己的 session 已消失（只有沒有別的 run 時才看 `Active assignments: 0`；別的 run 在跑時 0 不成立），本地 watchdog 也要結束。開機前先看 `colab sessions`，`-s` 名稱不可與活著的相同（失敗的開機會 force-stop 該名稱）。
- 做完要先傳結果給使用者看，等使用者決定，不要自行進行下一步。
- 還沒決定：「做一本 480p 確認」到底是哪一本（《如果》本地已有 480p 2.5D 版 `preview/mv_cover_depth_480p.mp4`；另四本未開始）。**先問使用者**。

## 1. 現行流程（一個指令）
```powershell
python -X utf8 tools/colab_depthflow_book.py 02-mv/<書>/timeline.json [--only 1,5,7] [--redo] [--outdir DIR] [-s <未被使用的名稱，如 book2>] [--gpu T4] [--pack-mb 20]
python -X utf8 tools/colab_depthflow_book.py --preflight-only                     # 0 units、約 1 秒
python -X utf8 tools/colab_depthflow_book.py --download-only -s <自己的名稱> [--outdir DIR] # 救援：成品已在 VM 但下載失敗
```
預檢會印出刻意的 `BG FAILED` 行，只看最後 `PREFLIGHT OK/FAILED`。預設輸出 `<書>/depth/shot_XX.mp4`（`render_mv.py --depth` 讀這裡）；已存在的鏡頭會跳過，`--redo` 重做。合成 MV：`python -X utf8 tools/render_mv.py 02-mv/<書>/timeline.json --layout cover --depth --height 480 --out ...`（見 PROGRESS.md）。

流程：**預檢**（本地假 VM 跑通：語法、VM 端驅動、分包、下載驗證；不過就不開機）→ 本機裁切每個鏡頭到 480p → 開 GPU（T4 重試，最後 2 次改 L4；每次失敗後檢查孤兒）→ `putdir` 上傳（一包）→ `prep`（DepthFlow venv ＋ NVIDIA EGL，確認 GL renderer 是 GPU）→ `run`（深度圖一次算完、3 個乾淨程序平行渲染、完成一批就打成 ≤20 MB 小包寫進 `packs.txt`）→ 本機每 10 秒 `getpacks --partial`（每包驗 sha256、讀完整個 tar、可重複呼叫）→ 全部檢查 → 關機。

關鍵檔案（都在 `tools/`）：
| 檔案 | 用途 |
|---|---|
| `colab_depthflow_book.py` | 整本書的一鍵流程／救援 |
| `colab_preflight.py` | 0 units 預檢（假 VM、假渲染腳本；含 bg／wait 失敗情境） |
| `colab_l4.py` | Colab 封裝：`start`（`--no-hf`、watchdog 參數）、`sh`、`bg`（可驗證、可重複）、`put`、`putdir`、`getpacks`、`getdir`、`wait`、`fuse`、`stop`（有未下載檔案會拒絕）；每個 colab CLI 呼叫記在 `tools/.colab_calls.log`（耗時／逾時） |
| `colab_watchdog.py`／`colab_vm_watchdog.py` | 本地／VM 內看門狗（任務 1）。這個流程傳 `--vm-hb-min 5 --vm-max-min 45 --local-idle-min 4 --local-max-min 50` |
| `colab_setup/depthflow.sh` | `install`（完整 venv，約 1–2 分，備援）、`fast`（不建 venv，直接 `pip install depthflow` 到 Colab 內建 python，約 6 秒；2026-11-26 已實測、現為預設） |
| `colab_setup/egl_nvidia.sh`、`gl_diag.sh` | 補 NVIDIA EGL（見 2.1）與檢查 |
| `colab_setup/depthflow_book.sh` | VM 端 `prep`／`run` 入口；prep 子步驟秒數寫在 `/content/prep_times.log` |
| `colab_setup/depthflow_depth.py`／`depthflow_shot.py`／`depthflow_run.py` | 深度圖一次算完／單鏡頭渲染（Drift 鏡頭同 `depth_clips.py`）／VM 端驅動（平行、分包） |

相機設定：height 0.18、steady 0.30、focus 0.30、isometric 0.55、offset 0.6、dolly 0.04；ssaa 預設 2.0（官方說 2.0 對最終輸出已足夠）；480p、60fps。

## 2. 已解決的問題（以及原因）
1. **DepthFlow 在 L4 上只有約 4 fps**：Colab VM 的 `NVIDIA_DRIVER_CAPABILITIES=compute,utility`，沒有 NVIDIA EGL，OpenGL 掉到 Mesa `llvmpipe`（CPU 軟體渲染）。修：`egl_nvidia.sh` 從 NVIDIA 官網抓**同版驅動**（VM 目前 580.82.07，T4／L4 同版）的 `.run` 解出 `libEGL_nvidia`／`libGLX_nvidia` 等，寫 EGL vendor json，設 `__EGL_VENDOR_LIBRARY_FILENAMES`、`LD_LIBRARY_PATH`。修好後 renderer＝`NVIDIA L4/PCIe/SSE2`，ssaa 2.0 約 280 fps。注意：該腳本會 `cd`，已改成子 shell。`prep` 若仍是 llvmpipe 會直接失敗。
2. **`colab exec` 預設 30 秒沒輸出就失敗**（長指令卡住的主因）：`vm_sh` 現在傳 `--timeout`。
3. **偶發「單次呼叫永遠不回」**（完成訊息遺失，疑似與官方只支援 Linux/macOS、我們跑在 Windows 有關；也見 googlecolab/google-colab-cli issues #220、#285）：正常呼叫約 2.5–3 秒，卡住時等到我們設的逾時。曾因逾時設 180／240／900 秒，把約 3 分鐘的計算放大成 20 分鐘以上。修：一般呼叫預設逾時 45 秒＋逾時重試（idempotent 的才重試）、下載每包 90 秒×3 次。仍會偶發（約 35 次呼叫 1–3 次逾時），但被重試吸收。
4. **假成功**：解壓失敗卻印 `PUTDIR OK`；`run` 在工作清單為空時印 `ALL_DONE`；`bg` 啟動答案遺失回「BG FAILED」而流程沒中止，之後一直等一個不存在的 log。修：`putdir` 驗證檔案數、`run` 檢查數量、`bg` 以另一次呼叫確認 log 存在且可安全重試、`wait` 在 100 秒內 log 不存在就失敗，orchestrator 依回傳碼中止。
5. **算完卻因關機掉檔**（兩次）：一次是我在下載前就串接 `stop`；一次是下載函式簽名改錯（修改沒套用）而流程仍強制關機。修：`stop` 在 `/content/deliver` 有尚未驗證下載的檔案時拒絕；成品已就緒但下載失敗時**保留 VM**（短保險絲 `fuse`）並提供 `--download-only` 救援；預檢在開機前先跑完整下載鏈路；邊算邊拉。
6. **CRLF**：Windows 寫的 `.sh` 在 VM 上 `syntax error near unexpected token $'in\r'`。修：`put`／`putdir` 自動把文字檔轉 LF。
7. **逐檔上傳很慢**（每檔 1–2 分鐘）：改 `putdir`／`getdir` 單檔 tar。
8. **HF token**：DepthFlow 不需要；`start --no-hf` 不推 token，也沒有關機前的移除呼叫（該呼叫曾卡 300 秒）。
9. **開機失敗**：L4 常回 `Service Unavailable`（官方 issues #282、#273）；T4 較容易。`COLAB_CLI_ASSIGN_RETRIES=1`、`COLAB_CLI_REQUEST_TIMEOUT=90` 讓失敗較快（每次失敗約 75 秒，未計費）。失敗的 `new` 可能留下計費的孤兒（#263），所以每次失敗後檢查 `colab usage`。
10. **`depthflow.sh fast` 原本是壞的（2026-11-26 發現並修好）**：uv 的 `--system-site-packages` 看不到系統套件，會重新下載 5.6 GB 的 torch 2.15+cu132（約 130 秒、沒省時間），且與 Colab 內建 torchaudio（cu130）CUDA 版本不合，載入深度模型時出現 `ModuleNotFoundError: Could not import module 'AutoImageProcessor'`。原因之二：`fast` 的匯入測試只測 `import depthflow,torch,transformers`，沒測 `AutoImageProcessor`，所以假成功、到渲染才失敗（白花約 0.1 units）。修法：不用 uv／venv，直接 `pip install depthflow==1.0.1`（只多裝約 16 個小套件，torch 不動，6 秒）；`/content/venv-depthflow/bin/python` 改成指向系統 python 的符號連結，其他程式不用改；匯入測試加上 `AutoImageProcessor`。
11. **預檢抓不到環境相容性**：預檢是假 VM，測不到 Colab 實際的套件組合。新增套件／換環境準備方式後，要用一張圖在真 VM 上驗證（約 0.05 units）。
12. 診斷方法：開一個 `-s dbg` 的 VM，用 `sh` 直接看 `pip list`、完整 traceback、`pip install --dry-run`，比盲目重跑整個流程便宜。

## 3. 實測數字
- 三張《如果》圖（鏡頭 1、5、7；p02／p05／p07）：成功一次（`depth_gpu480_test7/`）：VM 約 7 分鐘、0.06 units（餘額 518.16 → 518.10）；環境準備 ≈ 3.5 分（venv＋EGL）、深度＋渲染＋打包 < 1 分、下載 ≈ 1 分。
- **2026-11-26 單張圖（鏡頭 5，fast=pip 版）**：總 4.0 分、0.05 units。prep 由約 3.6 分降到 1.0 分（depthflow env 133→35 秒；EGL 44→13 秒，兩者平行）。
- **2026-11-26 《如果》整本 26 鏡頭 480p/60fps/ssaa 2.0（現行流程，T4）`depth_gpu480_full/`**：全程 4.5 分、約 0.02–0.05 units（餘額 517.64→517.62）。開機 0.4 分、上傳 0.6 分、prep 0.8 分（EGL 34 秒、環境 38 秒、GL 檢查 0 秒，GL renderer=Tesla T4）、深度＋3 程序平行渲染＋邊算邊拉約 2.3 分、關機 0.2 分。26 支全數驗證，共 18 MB，本次沒有 `colab exec` 逾時。**尚未逐支看過畫面。**
- 《如果》26 鏡頭 480p/60fps/ssaa 2.0（舊版逐鏡頭單程序）：渲染 178 秒、0.59 units（`depth_gpu480/`，尚未拿去合成）。
- 目前餘額 **517.92**。（本次調查／測試總共約用 5 units。）

## 4. 尚未驗證／已知缺口
- `fast` 已改成 pip 直裝並實測通過（第 2 節 #10）。若 Colab 日後更換內建 torch／transformers 版本，可能再壞；`fast` 失敗會退回 `install`，但要看 `/content/df_install.log`。
- 「成品已就緒但下載失敗 → 保留 VM → `--download-only`」只在預檢假 VM 裡走過，沒有實戰過。
- 26 鏡頭已驗證可跑完（約 2.3 分渲染）；3 對 2 程序平行、x264 是否塞車仍沒有比較。
- 本地 watchdog「超過最長時間」分支、斷網情境未測。
- 品質：只看過 ssaa 1.5 對 2.0 的單格，差異小；沒有逐支看過新版畫面。

## 5. 還可以再縮短的方向（另一位 agent 的評估＋我的備註，按報酬率）
0. **目前最大瓶頸是上傳與 CLI 呼叫，不是 GPU**：`putdir` 兩次共約 0.6–3 分（受 `colab exec` 逾時影響大）。可只傳 `depthflow_*`、`egl_nvidia.sh`、`common.sh` 等必要檔（`colab_setup` 共 22 個檔），並把兩包合成一次上傳。
1. **EGL 函式庫快取**：把需要的幾個 `.so` 抽出來壓成小檔（本機快取，依驅動版本命名，版本變了就退回現行下載），省 ≈40 秒。要先看 `prep_times.log` 的 `egl libs` 秒數再決定。
2. **確認編碼器**：DepthFlow 預設 `h264`（CPU x264）。T4 VM 只有約 2 顆 vCPU 時，3 個程序平行可能搶 CPU。可試 `h264_nvenc`（注意 Colab T4 是否有 NVENC；資料中心卡常沒有，要實測 `ffmpeg -encoders | grep nvenc` 與實際能否編碼）或比較 2 對 3 平行。
3. **預抓深度模型權重**（約 95 MB，Depth-Anything-V2-Small）與裝套件、EGL 三線平行；`HF_XET_HIGH_PERFORMANCE=1`。
4. **推論與渲染重疊**（深度圖算完一張就丟給渲染 worker）；現在是深度全部算完才渲染，但深度只有幾秒，報酬低。
5. **減少 `colab exec` 次數**：把 prep 的多步寫進單一入口。
6. 官方 CLI 說只支援 Linux/macOS；若可用 WSL 或 Linux 環境執行 orchestrator，偶發卡住可能會減少（這台電腦沒有 WSL、沒有預設 ssh 金鑰，**未驗證**）。

## 6. 不要再犯
- 長等待不要用單次長逾時；用短逾時＋重試，或輪詢 log。
- 任何新改的程式在開機前先跑 `--preflight-only`；改了下載／啟動邏輯就把它加進預檢。
- 不要把「下載」和「`stop`」串在同一行用分號；不要在成品還只在 VM 上時關機。
- 不要在 orchestrator 跑的時候改 `colab_l4.py`（它每次呼叫都重新讀檔）。
- 在 bash heredoc 裡寫含 `\n` 的 Python 字串很容易變成真的換行，造成語法錯誤；寫檔改用 Write／Edit 工具，或先跑預檢。
- 檢查背景程序：被中止的 task 底下的 python 可能還在跑（曾有殘留的 `colab_depthflow_book.py`），收尾時用 `Get-CimInstance Win32_Process` 確認沒有 colab 相關 python。
- 不要用 `uv venv --system-site-packages` 期待重用系統套件（uv 看不到）；要重用 Colab 內建 torch 就直接用系統 python 的 pip。
- 環境準備的匯入測試要涵蓋實際會用到的模組（例如 `AutoImageProcessor`），否則會假成功。
