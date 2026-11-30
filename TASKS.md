# leabook-MV 任務清單（依序執行，不要同時進行）

背景請先讀：`PROGRESS.md`（專案現況）、`COLAB-L4-PLAN.md`（Colab 研究結論、版本、授權）。
共同規則：
- Colab 用 `tools/colab_l4.py`（start/sh/bg/put/get/stop）。開 VM 會花使用者的 compute units；**每個任務結束前一定關機**，並用 `colab sessions` 和 `colab usage`（Active assignments: 0）確認。
- 環境：Windows、Git Bash。VM 路徑在 Git Bash 會被改寫，用 `MSYS_NO_PATHCONV=1` 或交給 colab_l4.py 處理。Python 一律 `PYTHONUTF8=1 python -X utf8`。
- HF 登入由 `~/.claude/skills/colab-hf/colab_hf.py` 送上 VM；不要詢問、印出或傳遞 token。
- 新增的程式放 `tools/`，紀錄寫回本檔的「結果」欄和 `PROGRESS.md`。
- 不要 commit（不是 git repo）。

---

## 任務 1：Watchdog（三層防護）　狀態：完成（2026-11-25）

目標：不論對話中斷、程式卡住、筆電睡眠或斷網，Colab L4 都一定會關機。

要做的：
1. **VM 內 watchdog**（`tools/colab_vm_watchdog.py`，由 `colab_l4.py start` 自動上傳並背景啟動）
   - 硬性時限（預設 3.5 小時，可用參數改）。
   - 心跳：本地每次呼叫 `colab_l4.py`（sh/bg/put/get）就更新 VM 上的 `/content/.heartbeat`；超過 20 分鐘沒更新 → 關機。
   - 關機方式：`from google.colab import runtime; runtime.unassign()`。**這個方法要實測**；若從背景程序呼叫無效，改成在 kernel 裡用執行緒（同一個 kernel 會一直保留，見 `colab skill`），兩種都失敗就記錄下來，改為只靠本地 watchdog。
   - 關機前把 `/content/out*` 打包成 tar（如果有的話），方便下次確認有沒有遺失。寫 log 到 `/content/watchdog.log`。
2. **本地 watchdog**（`tools/colab_watchdog.py`，`start` 時以獨立背景程序啟動，關掉 Claude 對話也會繼續跑；Windows 用 `pythonw` 或 `start /b` 之類的分離方式）
   - 每 2 分鐘檢查：超過最長時間（預設 3 小時），或 VM 上 GPU 使用率 0 而且沒有工作程序連續 15 分鐘 → 先嘗試 `get` 成果 tar，再 `colab stop`。
   - `colab stop` 遇到重新驗證失敗時，記錄並再試；最後用 `colab sessions` 確認。
   - session 停掉後 watchdog 自己結束。寫 log 到 `tools/.colab_watchdog.log`。
3. `colab_l4.py stop` 也要順便結束本地 watchdog。
4. 跑長工作時保持電腦不睡眠（Claude app 有保持喚醒的工具 `request_keep_awake`，或用 Windows 電源設定的 API）。
5. **測試**（開一台 L4，越短越好）：
   - 開機 → 確認兩個 watchdog 都在跑。
   - 用很短的時限（例如 VM 時限 5 分鐘、心跳 3 分鐘）測 VM 內 watchdog 能否自己關機。
   - 再開一台，用本地 watchdog 的短時限測它能否關機。
   - 每次都用 `colab sessions`／`colab usage` 確認 Active assignments: 0。
   - 回報用了多少 units。

結果：
- **有效的關機方式**
  - VM 內 `runtime.unassign()`：**有效**。它其實是對 VM 內的 `TBE_RUNTIME_ADDR/unassign` 送 HTTP POST（不需要瀏覽器前端），從 kernel 裡的 daemon 執行緒呼叫就能關機。`start` 用 kernel 執行緒方式啟動（`colab exec` 共用同一個 kernel，執行緒會一直在）。獨立背景程序方式沒有另外測，理論上只要環境變數在也行，但沒必要。
  - 本地 `colab stop`（由本地 watchdog 呼叫）：**有效**，第 1 次就成功，`colab sessions` 確認消失。
- **程式**：`tools/colab_vm_watchdog.py`（VM 內，log：`/content/watchdog.log`，關機前把 `/content/out*` 打包成 `/content/watchdog_salvage.tgz`）、`tools/colab_watchdog.py`（本地，log：`tools/.colab_watchdog.log`，成果 tar 下載到 `tools/.watchdog_salvage/`，執行期間用 `SetThreadExecutionState` 讓電腦不睡眠）。`colab_l4.py`：`start` 自動上傳並啟動兩個 watchdog（參數 `--vm-max-min 210 --vm-hb-min 20 --local-max-min 180 --local-idle-min 15 --local-interval 120 --no-local-watchdog`），開機失敗就不啟動；`sh/bg/put/get` 每次更新 `/content/.heartbeat`；`bg` 工作執行中會留 `/content/.bgjobs/<pid>`，本地 watchdog 不會把它當成閒置；`stop` 會結束本地 watchdog（`taskkill`）。本地 watchdog 自己的檢查**不會**更新心跳。
- **測試紀錄**（L4 連試 4 次都是 `Service Unavailable` 沒機器，改用 T4；關機機制和 GPU 種類無關）
  1. VM 內 watchdog：`start -s wdt1 --gpu T4 --vm-max-min 8 --vm-hb-min 3`。14:33:09 最後一次心跳 → 14:36:31 VM 自己消失，`colab usage` Active assignments: 0。
  2. 本地 watchdog：`start -s wdt2 --gpu T4 --local-max-min 6 --local-idle-min 2 --local-interval 30`。14:44:41 啟動 → 14:47:48 判定閒置（util=0、無 GPU 程序、無 bg 工作）→ 沒有成果可下載 → 14:48:06 `colab stop` 成功 → 14:48:23 確認消失，watchdog 自己結束；Active assignments: 0。
  3. 不開 VM：本地 watchdog 分離啟動、session 不存在時自己結束、`stop_local_watchdog` 能結束程序，都確認正常。
  - 測試中修掉的問題：`colab sessions` 的格式是 `[名稱] ...`，原本用空白切字比對會誤判 session 已消失（第 1 次測試時本地 watchdog 因此提早退出）；已改用正規表示式。開機失敗（L4 沒機器）時原本仍會啟動本地 watchdog，已修正。
- **未測**：本地 watchdog 的「超過最長時間」分支（和閒置分支共用同一個關機函式）、`colab stop` 驗證失敗時的重試、斷網情境。
- **用掉的 units**：525.79 → 525.70，共 **0.09 units**（兩台 T4，各約 3–4 分鐘）。

---

## 任務 2：在 L4 上測試所有安裝方式　狀態：完成（2026-11-25）

目標：確認四種 2.5D 方案都能在 Colab L4 上裝好、跑出一張測試結果，**還不做正式對照片**。全程有 watchdog 保護，結束確認關機。

一次開機完成，不要開開關關。每一項記錄：安裝時間、下載量、是否成功、錯誤訊息。
1. **DepthFlow**（基準）：VM 上 `uv` venv 安裝 depthflow 1.0.1，用 Depth Anything V2 **Small**（Apache 2.0）跑 1 張插畫、2 秒。
2. **Apple SHARP**：`git clone https://github.com/apple/ml-sharp`，uv venv（Python 3.13），照 `requirements.txt` 安裝（torch 2.8.0、gsplat 1.5.3）；模型從 Apple CDN 下載到 VM。跑 1 張 predict＋render。gsplat 第一次編譯後，把編好的結果存成 wheel（`TORCH_CUDA_ARCH_LIST=8.9`）下載到本地 `tools/wheels/`，下次直接用。
3. **日式分層**：SAM2（Apache 2.0）切前景／中景／背景，LaMa（Apache 2.0）補背景。各自一個 venv 或共用一個，裝好後在 1 張插畫輸出分層 PNG。
4. **Wan2.2 I2V-14B（Wan2GP）**：參考 `COLAB-L4-PLAN.md` 4b 節。
   - `git clone https://github.com/deepbeepmeep/Wan2GP`，**記下 commit hash**；照使用者提供的 notebook（Square-Zero-Labs/Wan2GP-on-Colab）的步驟裝在系統 Python（torch 2.10 cu128）。
   - 模型只下載 int8：`wan2.2_image2video_14B_high_quanto_mbf16_int8`、`..._low_quanto_mbf16_int8`、UMT5-XXL int8、Wan2.2 VAE，從 HF `DeepBeepMeep/Wan2.2` 直接下載到 `ckpts/`，和 pip 安裝同時進行，設 `HF_XET_HIGH_PERFORMANCE=1`。
   - `wgp_config.json` 把量化設成 int8；先 `--process settings.json --dry-run`，再實際生成 1 段 480p、約 2 秒的測試影片（無介面模式，不開 `--share`）。
5. 把 4 個測試結果打包下載到 `02-mv/if-normals-story/lab/install-test/`，比對 sha256。
6. 關機，確認 Active assignments: 0，回報 units。
7. 把可以重複使用的安裝腳本存到 `tools/colab_setup/`（每個方案一支 `.sh`），之後的對照任務直接用。

結果：
- **四項都成功**，同一台 L4 一次開機完成（15:00 開機 → 15:59 關機，約 59 分鐘）。測試圖：《如果》p03 插畫（760×777，`lab/install-test/test_p03.png`）。
- **用掉的 units**：525.70 → 523.60，共 **2.10 units**。關機後 `colab sessions`：No active sessions；`colab usage`：Active assignments: 0；本地 watchdog（pid 7496）已結束。
- **總下載量**：VM 網卡收到 56.6 GB（含第一次裝錯到系統 Python 的重複下載，見下方「踩到的問題」）。

| 方案 | 版本 | 安裝時間 | 硬碟／下載 | 測試 | 結果 |
|---|---|---|---|---|---|
| DepthFlow | depthflow 1.0.1、torch 2.8.0（venv） | 87 秒 | venv 6.7 GB；DA-V2 **Small** 95 MB（已確認 estimator = DepthAnythingV2 small） | 2 秒 60fps 704×720，45 秒（含模型下載） | ✅ |
| Apple SHARP | ml-sharp `aed6527`，requirements.txt 原樣（torch 2.8.0、gsplat 1.5.3） | 52 秒（venv＋checkpoint） | venv 6.8 GB；checkpoint 2.7 GB（Apple CDN，sha256 `94211a75…`） | predict＋render 41 秒（用預編 gsplat，不用現場編譯），輸出 768×784 30fps 2 秒＋depth 影片＋66 MB .ply | ✅ |
| gsplat wheel | 1.5.3，`TORCH_CUDA_ARCH_LIST=8.9`，CUDA 12.8 nvcc | 編譯 257 秒 | `tools/wheels/gsplat-1.5.3-cp313-cp313-linux_x86_64.whl`（9.2 MB，sha256 `e55021e8…`） | 載入確認有編好的 CUDA backend | ✅ |
| 日式分層 | SAM2 `2b90b9f`（sam2.1-hiera-large）＋DA-V2 Small 排深度＋LaMa big-lama（simple-lama-inpainting） | 121 秒 | venv 6.8 GB；模型 857 MB＋95 MB＋197 MB | 36 秒：52 個遮罩 → fg／mid／bg 三層 PNG＋補好的背景 | ✅（品質粗，見備註） |
| Wan2.2 I2V-14B（Wan2GP） | **Wan2GP commit `72d507536e49e624208efd04c565632ac581dea3`**（2026-11-25，WanGP v20.20）；notebook `283d001`；系統 Python torch **2.10.0+cu128** | 87 秒（notebook 安裝步驟） | 模型 int8 143 秒下載完（與安裝同時進行）；啟動時 Wan2GP 另外補抓 VAE upscale2x、xlm-roberta CLIP，`ckpts` 共 38 GB，**沒有**抓 bf16 | `--dry-run` 1/1 valid（15 秒）；生成 33 格、20 步，16.5 秒/步，含載入共 8 分 11 秒；輸出 624×640 16fps 2.06 秒（480p 像素預算，跟著原圖比例） | ✅ |

- **輸出**：`02-mv/if-normals-story/lab/install-test/install_test.tgz`（69 MB，sha256 `fe25d6b3…`，和 VM 上相符），已解開成 `out/`（四項成果、各項 report、Wan2GP 的 settings.json／wgp_config.json／dry_run.txt）和 `logs/`（`logs/run1/` 是第一次失敗那輪）。`contact_last_frames.png`＝DepthFlow／SHARP／Wan2.2 的最後一格並排。
- **安裝腳本**（`tools/colab_setup/`，上傳到 `/content/colab_setup/` 後執行）：
  - `depthflow.sh install|test IMG [SEC]`（＋`depthflow_test.py`）
  - `sharp.sh install|gsplat [WHEEL_DIR]|test IMG`：`gsplat` 若 `WHEEL_DIR`（預設 `/content/wheels`）有 cp313 wheel 就直接裝，沒有才編譯（會自動 apt 裝 CUDA 12.8 編譯器）。**下次先把 `tools/wheels/` 的 wheel 上傳到 `/content/wheels/`。**
  - `layers.sh install|test IMG`（＋`layers_test.py`）
  - `wan2gp.sh install|models|test IMG [FRAMES] [STEPS]`（＋`wan2gp_nb_setup.py`，執行 notebook 的安裝 cell，不執行 clone 和 `--share` 那兩格）。`install` 用 `WAN2GP_COMMIT=72d50753…` 固定版本；`models` 和 `install` 可同時跑。
  - 共用 `common.sh`：每個子指令寫 `/content/out/<方案>/report_<子指令>.txt`。
- **踩到的問題（都已修進腳本）**
  1. Colab 預設 `UV_SYSTEM_PYTHON=true`：`uv pip install` 會無視 venv，直接裝進系統 Python（第一輪把系統 torch 換成 2.8.0）。`common.sh` 改成 `unset UV_SYSTEM_PYTHON`，並一律用 `uv pip install --python <venv>/bin/python`。第一輪被汙染的套件已從系統移除，Wan2GP 之後再重裝，約多花 10 分鐘和重複下載。
  2. Colab 現在內建 **torch 2.14.1+cu130、CUDA 13.0**。(a) gsplat 要配 torch 2.8 cu128 → 從 NVIDIA apt 裝 CUDA 12.8 編譯器（`/usr/local/cuda-12.8`）再編譯。(b) notebook 只排除 torch 2.8／2.9，在乾淨 VM 上會保留 2.14.1；`wan2gp.sh` 先固定裝 torch 2.10.0 cu128（照計畫 4b），每次環境一致。
  3. Colab 設 `MPLBACKEND=module://matplotlib_inline…`，在 kernel 外 import matplotlib 會出錯（`sharp --help` 失敗）→ `common.sh` 設 `MPLBACKEND=Agg`。
  4. `wan2gp_nb_setup.py` 檢查 notebook 格式的條件寫錯一次（已修）。
  5. 修正計畫 4b：Wan2.2 **I2V-14B 用的是 Wan2.1 VAE**（`DeepBeepMeep/Wan2.1`），UMT5 int8 也在 `DeepBeepMeep/Wan2.1/umt5-xxl/`；`Wan2.2_VAE` 只有 5B TI2V 會用。
  6. `colab exec` 呼叫若在本地逾時被放棄，VM 端的 kernel 仍會排隊執行，後面的呼叫會卡好幾分鐘 → 指令給足逾時，不要中途放棄。
- **備註（給任務 3）**
  - 日式分層目前是「SAM2 遮罩依深度三等分」的簡單規則：有的小孩被切成兩層，LaMa 補的背景有殘影。只證明安裝可行，正式對照前要改分層規則（例如手動指定或用點選提示）。
  - Wan2.2 會重畫畫面（小孩的位置、長相都變了），20 步、480p 一段約 8 分鐘。
  - SAM2 的選用 CUDA 後處理沒有編譯（`SAM2_BUILD_CUDA=0`），只有警告，不影響結果。
- **沒測到的**：腳本最後一個小改動（每個子指令各寫一份 report）是關機後才改的，還沒在 VM 上跑過；`sharp.sh gsplat` 直接裝預編 wheel 的路徑也還沒實測（這次是編譯路徑）。

---

## 任務 3：三種方案的對照片　狀態：完成（2026-11-25）

目標：同一批鏡頭用三種方案各做一段，480p 並排，讓使用者判斷《如果》和之後幾本要用哪一種。**這不是正式成品。**

使用者 2026-11-25 的決定：
- **方案只做三種**：DepthFlow（基準）、日式分層、Wan2.2 I2V-14B＋Lightning LoRA。
- **SHARP 拿掉**（授權只允許科學研究，不能用在成品）。**Wan2.2 TI2V-5B 不做。**
- 使用者要的是「畫面簡單動一下」，所以評估重點是**和原插畫一致**（人物位置、長相不能變），其次才是動得好不好看。

要做的：
1. **先挑鏡頭，不開 VM**：從 `02-mv/if-normals-story/timeline.json` 用到的插畫裡挑 3 張不同類型（例如人物特寫、場景遠景、多人畫面），做成一張 contact sheet，附上挑選理由，**傳給使用者確認後才繼續**。
2. **確認 Lightning LoRA 的授權**（不開 VM）：只用 lightx2v 官方發布的 Wan2.2 I2V-14B Lightning LoRA（4 步）。確認授權是 Apache 2.0 或 MIT，記下 repo、檔名、授權連結。**不要用** civitai 的「Enhanced Lightning v2」這類社群合併版，因為授權不明。官方版若不是 Apache/MIT，就停下來回報，不要自己換別的版本。確認 Wan2GP（commit `72d50753`）怎麼載入這個 LoRA。
3. **一次開 L4 做完三種**（`tools/colab_l4.py start`，有 watchdog；安裝用 `tools/colab_setup/` 的腳本，gsplat wheel 不需要）：
   - **DepthFlow**：每個鏡頭一段，動態方式和現行 MV 一樣（`tools/depth_clips.py` 的做法）。
   - **日式分層**：任務 2 的「SAM2 遮罩依深度三等分」太粗（有小孩被切成兩層、補的背景有殘影）。改成用點選或方框提示 SAM2，讓每個人物完整留在同一層，背景補洞後做多層視差動畫。可以在本地先準備每張圖的提示座標。
   - **Wan2.2 14B＋Lightning**：4 步，480p，提示詞強調「鏡頭固定、只動一點點、保持原畫風」。每個鏡頭可以試 2 個 seed，挑和原圖最一致的一個，並記錄每段花的時間。
   - 三種的長度一致（約 3 秒）、解析度一致（480p）。
4. **並排影片**：每個鏡頭一支三欄並排（從左到右：DepthFlow／日式分層／Wan2.2，上面加方案名稱），另外再接一支三個鏡頭的總片。輸出到 `02-mv/if-normals-story/lab/compare/`，下載後比對 sha256。
5. 關機，用 `colab sessions`／`colab usage` 確認 Active assignments: 0，並確認本地 watchdog 已經結束。回報 units（開始和結束時的餘額；目前餘額 523.40）。
6. 把結果寫進本欄和 `PROGRESS.md`，包括：每種方案每段的生成時間、一致性的觀察，以及 Wan2.2 有沒有改到人物。然後**停下來**，把並排影片傳給使用者，等使用者決定下一步。

結果（2026-11-25 完成；鏡頭 p02／p07／p05 經使用者確認）：
- **成品**：`02-mv/if-normals-story/lab/compare/`：`compare_p02.mp4`、`compare_p07.mp4`、`compare_p05.mp4`（每鏡頭三欄：DepthFlow／日式分層／Wan2.2 14B+Lightning，上方有方案名）、`compare_all.mp4`（三鏡頭總片 9.2 秒）。原始素材在 `out/`（`out/wan/` 兩個 seed 都留著）、`src/`（三張來源圖，約 480p）、`cmp_all.tgz`（VM 打包，sha256 `bddd759a…c1fe6`，與 VM 相符）。`contact_sheet.png`、`shot_selection.md`、`lightning_license.md`、`last_frames.png`（原圖／DepthFlow／分層／Wan s42／Wan s7 的最後一格）。
- **units**：開機前 523.40 → 關機後 **522.00**，共 **1.40 units**。關機後 `colab sessions`：No active sessions；`colab usage`：Active assignments: 0；本地 watchdog（pid 15608）已結束。L4 前 2–3 次 `Service Unavailable`，第 3~4 次開成功。
- **規格**：三種方案一律 3.06 秒、與來源圖同尺寸（p02 608×672、p07 688×576、p05 640×624，約 480p 像素預算）；DepthFlow／分層 30fps，Wan2.2 原生 16fps 49 格（並排時轉 30fps）。
- **Lightning LoRA**：官方 `lightx2v/Wan2.2-Lightning` 的 `Wan2.2-I2V-A14B-4steps-lora-rank64-Seko-V1/{high,low}_noise_model.safetensors`（Apache-2.0；sha256 high `d176c808…f11e`、low `024f21de…7f9`）。**注意**：`lightx2v/Wan2.2-Distill-Loras` 的 1022 版（也是 Apache-2.0）Wan2GP 載入時報錯（含 `diff_m`／`diff` 非 LoRA 鍵），而 `--dry-run` 不會載 LoRA，所以抓不到；改用 Seko-V1 後 Wan2GP `72d50753` 可載入（`activated_loras` 兩個檔、`loras_multipliers "1;0 0;1"`、4 步、guidance 1、flow_shift 5、放 `loras/wan`）。
- **Wan2.2 安裝測試**：`wan2gp.sh install`（commit `72d50753`，torch 2.10 cu128）、`models`（int8＋UMT5＋VAE）、`lora`（含 sha256 驗證）、`compare dry`（`--dry-run` 6/6 valid）全部通過，無需重裝；兩個小 bug（腳本 CRLF、`install` 要用絕對路徑呼叫）已修。
- **生成時間**（L4）
  | 方案 | p02 | p07 | p05 |
  |---|---|---|---|
  | DepthFlow（含 DA-V2 Small） | 52 秒（含首次下載模型） | 26 秒 | 25 秒 |
  | 日式分層（SAM2 方框提示＋LaMa＋渲染） | 約 30 秒（含 LaMa 下載） | 約 16 秒 | 16 秒 |
  | Wan2.2 14B+Lightning（4 步、49 格；每個 seed） | 203 秒（首次，含模型載入與 Triton 編譯）／72 秒 | 82／69 秒 | 70／70 秒 |
  Wan2.2 約 15.4 秒/步；6 段合計 578 秒。
- **一致性觀察**（逐格看過；p02 先用 `last_frames.png` 對照）
  - **DepthFlow**：人物位置、臉都和原圖一致（只是整張圖有景深位移）；弱點是邊緣有拉伸，p02 畫框下緣、p05 邊緣有輕微變形。
  - **日式分層**（人物完整同層，方框提示）：人物沒有被切成兩層、臉與線條完全是原圖像素，因此最一致；但 (1) 被移開的背景補洞很糊（p07 背景、p05 背景補成淡影，視差時露出）；(2) p02 畫框內有幾塊雜點、p07 鍋鏟周圍有殘留；(3) 為了不露邊整體放大 1.06 倍。p05 第一版少數後排人物被分到背景層，已改大方框重跑（結果以 `out/p05_layers.mp4` 為準；仍有一隻拍手的手、部分椅子留在背景層）。
  - **Wan2.2 14B+Lightning**：**有改到人物**。p02：構圖、框、髮型保持，但會眨眼／閉眼（seed 7 最後一格完全閉眼，seed 42 半閉），臉部細節略變；p07：最明顯，中間女孩的姿勢、湯勺位置、臉、右邊女孩表情與衣服細節都被重畫，鍋子位置也有變；p05：8 個人的位置與人數保持，臉部線條略有變化。整體畫風保持，線稿略變細。動作自然（眨眼、微笑、火焰），是三者中唯一有「人物自己在動」的。
  - 各鏡頭挑的 seed：以和原圖平均像素差較小為準（p02 seed 42、p07 seed 7、p05 seed 7）；另一個 seed 仍在 `out/wan/`。
  - 結論（初步，等使用者決定）：要「和原插畫一致」→ 日式分層（但背景補洞要改善）或 DepthFlow；要「自己會動」→ Wan2.2，但人物會被重畫，不能保證一致。
- **沒做／限制**：沒做 SHARP、TI2V-5B、1080p；沒人聽或正式評審，一致性是我逐格目視；日式分層參數（位移量 3／9／16 px）和 Wan 提示詞只試一組。
