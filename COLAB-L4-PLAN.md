# Colab L4 執行優化計畫（2026-11-25 研究）

## 1. 研究到的重點
- **官方 Colab CLI 自帶 skill**（`colab skill` 可印出，CLI 0.8.0 已是最新版）。重點：
  - 「閒置的 VM 也會一直扣 compute units」：只要 kernel 還活著，Colab 後端會自動讓它保持連線。**不能指望閒置 20 分鐘後自動回收。**
  - `colab run --gpu L4 script.py` = 開機＋執行＋關機一次完成，**腳本出錯也會自動關機**。
  - 同一個 session 的多次 `colab exec` 共用同一個 kernel，載入的模組和變數會保留。
  - `colab status` 可以看 IDLE/BUSY；`colab ssh -s NAME -- cmd` 可以直接跑 shell 指令。
- VM 內的 Python 可以呼叫 `from google.colab import runtime; runtime.unassign()` 讓自己關機（社群用法，官方文件沒有寫，要實測）。

## 2. 三層防護，確保 L4 一定會關
| 層 | 放在哪 | 做什麼 | 防的是 |
|---|---|---|---|
| A. 每批工作用 `colab run` 或 stop guard | 本地 | 工作結束或出錯就關機 | 正常流程忘了關 |
| B. **本地 watchdog** | 本地，獨立背景程序（不依賴 Claude 對話） | 每 2 分鐘查一次：超過最長時間（例如 3 小時）、或 GPU 使用率 0 而且沒有工作程序連續 15 分鐘 → 先嘗試下載成果，再 `colab stop` | 對話中斷、程式卡住、忘了關 |
| C. **VM 內 watchdog** | Colab VM 上的背景執行緒 | 到了硬性時限（例如 3.5 小時），或本地超過 20 分鐘沒有送「心跳」→ `runtime.unassign()` 自己關機 | 筆電睡眠、斷網，本地 watchdog 也跑不了 |
- 再加上：跑長工作時讓這台電腦不要進入睡眠（app 有保持喚醒的功能）。
- 每次關機後檢查 `colab sessions`、`colab usage` 要顯示 Active assignments: 0。

## 3. 穩定性
- 長工作一律在 VM 上背景執行（`bg`），每個鏡頭各自輸出，**已經做好的就跳過**，斷線後可以接著做。
- 每個鏡頭完成就寫一行 `[done]`，全部完成寫 `ALL_DONE`。出錯寫 Traceback，本地輪詢看到就停。
- 成果打包成一個 tar，下載後比對 sha256，確認無誤才關機（沿用 game-audio-studio 的 stop guard）。
- 一次開機把要比較的方案全部做完，不要開開關關（每次開機都要重裝環境）。

## 4. 安裝加速與版本鎖定
- Colab VM 本身就是 Python 3.13，剛好符合 SHARP 的需求。用 `uv` 另外建環境，不要動到 Colab 內建的 torch。
- **SHARP 官方鎖定的版本**：torch 2.8.0、torchvision 0.23.0、gsplat 1.5.3、timm 1.0.20、numpy 2.3.3、CUDA runtime cu12 12.8。照 requirements.txt 原樣安裝。
- gsplat 第一次算圖時要現場編譯 CUDA 程式，很慢。改進：第一次在 L4 上編好後存成 wheel（`TORCH_CUDA_ARCH_LIST=8.9`，即 L4 的架構），下載回本地 `tools/wheels/`，下次開機直接上傳安裝。
- 模型權重直接在 VM 上下載（Apple CDN／Hugging Face 都很快），不要從本地上傳。

## 4b. Wan2.2 I2V-14B 下載與安裝（全部在 VM 上，直接從 Hugging Face 下載，不經過本地）
Wan2GP 的模型定義（`defaults/i2v_2_2.json`）直接指向 HF 的 `DeepBeepMeep/Wan2.2`。實際大小（HF API 查詢）：

| 檔案 | 大小 | 用不用 |
|---|---|---|
| I2V 14B high + low，**int8**（quanto） | 14.9 + 14.9 GB | ✅ 主要用這個 |
| I2V 14B high + low，bf16 | 29.0 + 29.0 GB | ✗ 太大，L4 也用不到 |
| Enhanced Lightning v2（FP8 合併版，4 步） | 14.3 + 14.3 GB | △ 社群合併模型（civitai），授權要另外確認 |
| GGUF（QuantStack）Q8_0 / Q6_K / Q5_K_M / Q4_K_M | 每個 expert 15.4 / 12.0 / 10.8 / 9.7 GB | △ 不需要 |
| UMT5-XXL 文字編碼器 int8（`DeepBeepMeep/Wan2.1/umt5-xxl/`） | 6.7 GB | ✅ |
| VAE：I2V-14B 用 **Wan2.1 VAE**（`DeepBeepMeep/Wan2.1`；Wan2.2 VAE 只給 5B 用，任務 2 確認） | 約 0.5 GB | ✅ |

**結論：用 int8，不用 GGUF。** L4 有 24GB 顯示記憶體和 52GB 記憶體，Wan2GP 一次只把一個 expert 放進 GPU，int8 放得下，而且是 Wan2GP 測試最多的路徑。GGUF Q8 和 int8 一樣大，沒有好處；Q4–Q6 比較小，但畫質會降低，沒有裝 GGUF 加速程式時也比較慢。省下的只有下載時間，而 Colab 上 HF 的下載速度很快，所以不值得。
總下載量約 **40 GB**（int8 兩個 expert + 文字編碼器 + VAE），VM 的 236 GB 硬碟很夠。

下載加速：
- 用 `hf download`（huggingface_hub＋hf_xet）在 VM 上預先下載，設定 `HF_XET_HIGH_PERFORMANCE=1`，並且**和 pip 安裝同時進行**。
- 檔案直接放進 Wan2GP 的 `ckpts/`，檔名不變，Wan2GP 啟動時就不會再下載一次（第一次用 `--dry-run` 確認）。
- 在 `wgp_config.json` 把模型和文字編碼器的量化都設成 int8，避免它去抓 bf16 版本（58 GB）。
- 只下載需要的檔案，不要下載整個 repo（整個 repo 有好幾百 GB）。

版本與環境：
- **固定 Wan2GP 的 commit**（它幾乎每天更新），記下 hash，確保每次結果一樣。
- **Wan2GP 和 SHARP 要分開兩個環境**：Wan2GP 需要 torch 2.10（cu128，notebook 明寫不支援 2.8／2.9），SHARP 鎖定 torch 2.8.0。Wan2GP 照 notebook 裝在系統 Python，SHARP 用 uv 另外建 venv。
- 用無介面模式 `python wgp.py --process settings.json --output-dir ...`，不開 `--share` 公開網址。

## 5. ⚠ 授權（最重要）
- **Apple SHARP 的模型只能用於「非商業的科學研究」**，明文排除「任何商業用途、產品開發、商業產品或服務」。用它做要發布的繪本 MV，很可能不符合授權。只能用來內部比較效果，不能用在正式成品。
- Stable Virtual Camera：非商業授權，同樣不能用在正式成品。
- 可以用在正式成品的候選（還要逐一確認）：SAM2（Apache 2.0，分層用）、LaMa（Apache 2.0，補背景用）、Wan2.2（Apache 2.0）、GEN3C（NVIDIA Open Model License，要讀條款）。
- 現在 DepthFlow 用的 Depth Anything V2：**Small 版是 Apache 2.0，Base/Large 版是 CC-BY-NC（非商業）**。已確認我們用的是 **Small 版（Apache 2.0，可商用）**。

**用途（使用者 2026-11-25 確認）：學校教育使用。** 教學使用雖然不是商業用途，但也不是 SHARP 條款所說的「科學研究」，所以成品不用 SHARP，只拿來當內部對照；正式成品只用 Apache/MIT 授權的模型。

## 6. 建議的下一步
1. 寫好 watchdog（本地＋VM 兩層）和「一次做完」的批次腳本。
2. 依照 MV 的用途決定 SHARP 能不能用：商業發布就不用 SHARP，改測日式分層（SAM2＋LaMa＋多層視差）。
3. 在 L4 上做 3 個鏡頭的對照片。

來源：`colab skill`／`colab readme`（本機 CLI 0.8.0）、[google-colab-cli](https://github.com/googlecolab/google-colab-cli)、[apple/ml-sharp](https://github.com/apple/ml-sharp)（README、requirements.txt、LICENSE_MODEL）、[gsplat](https://github.com/nerfstudio-project/gsplat)、[runtime.unassign 用法](https://community.deeplearning.ai/t/c1w4-lab-3-error-when-trying-to-clean-memory/373856)、[Colab API runtimes.delete](https://developers.google.com/colab/api/reference/rest/v1beta/runtimes/delete)、[ml-sharp 安裝筆記](https://hysenlabs.com/projects/apple-aiml-research-ml-sharp)。
