# leabook-MV pipeline 前半規劃（階段 1–7）與驗證實作分工

目的：把每本書的做法變成「依序、可驗證」的流程。本檔是唯一規格，subagent 只讀本檔和它負責的檔案，不需要看對話。

## 原則
- 順序由 `02-mv/<book>/status.json` 管；`tools/pipeline/pipeline.py next <book>` 印下一階段，前一階段未完成或關卡未過就拒絕。
- 驗證看**檔案本身**，不信狀態記號；另記每階段的指令與時間，驗證時比對產物修改時間。
- 結果分三級：ERROR（擋）、WARN（提示不擋）、INFO。
- 需要使用者看的關卡（G1、G2）只有使用者說 OK 才能記錄，subagent 與腳本都不得自行通過。
- 已決定：歌詞每行 ≤14 字，維持嚴格，超過一律 ERROR；日後要調整再改（常數放 `tools/pipeline/config.py`）。

## 階段、產物、驗證

階段順序（與 CLI 一致）：S1、S2、S3、G1、S5、G2、S7（沒有 S4、S6；原先「階段 4/6」指的是重渲染，即 G1 草稿與 G2 合成）。G1、G2 是使用者關卡。

| # | 階段 | 產物 | 自動驗證（ERROR 除非註明） |
|---|---|---|---|
| S1 | 收料 | `01-src/books/<book>/page-01..18.webp`、歌曲檔、歌詞來源（pdf/txt） | 頁圖 18 張且尺寸 1600×777；歌曲存在且可 ffprobe；歌詞來源存在 |
| S2 | 歌詞與時間 | `lyrics.txt`、`transcript2.json` | 每行 ≤14 字；行數與 timeline.lyrics 一致；時間遞增且不重疊；最後一行在 `end` 內；WARN：與 transcript 時間偏差過大的行 |
| S3 | timeline | `timeline.json` | 必要欄位齊全；crop 座標不超出跨頁；鏡頭時間遞增、key 都有 crop 或整頁；直式／方形 crop 的 cover 圖皆有 focus；`book_cover` 已設且封面頁存在；`end`＋`fade_out` 與歌長相符 |
| G1 | 平面草稿＋三格圖（**使用者確認**） | `preview/draft_flat_480p.mp4`、contact 圖 | 草稿存在、長度 = 歌長＋8s（有 book_cover）、比 timeline 新（否則 STALE） |
| S5 | Colab 深度 | `depth_gpu480/shot_XX.mp4` | clip 數 = 鏡頭數；每支 ffprobe 可讀、幀率 60、長度 ≥ 鏡頭長；比 timeline 的 crops/shots 新（否則 STALE，要重跑）；log 有 `BOOK_DEPTH_OK`；`colab sessions` 無自己的 session |
| G2 | 合成 480p＋檢查圖（**使用者確認**） | `preview/mv_cover_depth_gpu_480p_cover.mp4`、`mv_contact.jpg` | 長度 = 歌長＋8s；首格與末格為封面（與 page-01 相似度）；無整段黑畫面；比 depth 與 timeline 新；sharp.py 清晰度不低於門檻（WARN） |
| S7 | 成品 | `03-mv-out/<book>_480p.mp4` | 影片與聲音串流的 md5 和來源 G2 檔相同（加了封面圖後整檔 sha256 不會相同，這種情況只 WARN）；內嵌封面圖串流存在（attached_pic） |

改動與重做規則（驗證用來判 STALE）：改歌詞 → 重渲染（G1 草稿、G2 合成）；改 focus/layouts → 重渲染；改 crops、shots 或鏡頭數 → 重跑深度。

## 程式配置
```
tools/pipeline/
  config.py          常數（14 字、8 秒、60fps、尺寸、門檻）
  status.py          讀寫 status.json（階段、指令、時間、關卡）
  verify/
    s1_sources.py  s2_lyrics.py  s3_timeline.py
    g1_draft.py    s5_depth.py   g2_mv.py   s7_out.py
  pipeline.py        CLI：next / verify <book> [--stage X] / approve <book> G1|G2 [--note] / annotate <book> <stage> --note / record / report
```
每個 verify 模組只暴露 `check(book_dir) -> list[(level, code, message)]`，不得修改任何檔案。

## Subagent 分工（等使用者同意後才啟動）
1. **骨架**：`config.py`、`status.py`、`pipeline.py`、報表格式，並寫好 verify 模組的介面與一個範例。
2. **文字類**：`s1`、`s2`、`s3`。
3. **影片類**：`g1`、`s5`、`g2`、`s7`（用 ffprobe／PIL，不用 GPU、不連 Colab）。
4. **回填驗證**：對六本已完成的書跑全部 verify，把「抓到的問題」和「誤報」寫進 `PIPELINE-VERIFY-REPORT.md`，不改任何書的檔案。

2、3 依賴 1 的介面，1 先做；2 與 3 可並行；4 最後。

## 控制 token 的做法
- 每個 subagent 的最終回報限 20 行內：做了什麼、檔案路徑、測試結果；細節寫檔。
- 我（主對話）只讀回報與報告檔的摘要，不貼完整輸出。
- 每個 subagent 只寫自己負責的檔案；不得動 `02-mv/`、`03-mv-out/` 的資料，驗證程式一律唯讀。
- 不跑 Colab、不渲染影片；需要影片時用現有成品。

## 不在本次範圍
S8（小圖放大）與 S9（1080p）：只在 `status.json` 留位置，標「未實作」。

## 已決定的例外（2026-11-27 使用者）
- 《如果》（if-normals-story）是舊做法定稿：成品用 `_fade` 版（185.08s，結尾經過變暗但使用者接受）；無 `book_cover`、cover 鏡頭無 focus、歌詞檔行數與 timeline 不同，驗證一律當例外（config.py 的 per-book 例外表），不報 ERROR。
- 《蹦蹦跳跳的我》歌詞以 timeline 的 lyrics 為準，不檢查 lyrics.txt 的版面（lyrics.txt 是原始版面）。
- `verify` 不指定 --stage 時，遇到 status.json 已記錄為 approved 的關卡會繼續往下；只在「檢查通過但尚未核可」的關卡停下。`annotate` 只加／換備註，不改狀態、核可者與時間。
- 《如果》深度片段用 `depth_gpu480_full/`（config 的 per-book `depth_dir`；該次 Colab 沒留 log，S5_LOG_MISSING 為 INFO）。
- 轉場標準：重點是畫面切換要柔和淡出淡入、不要硬切；封面轉場短暫變暗可接受，不因此報 ERROR。
