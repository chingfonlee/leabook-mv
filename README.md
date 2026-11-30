# leabook-MV

學校內部、非營利教學用的繪本音樂 MV 製作流程：每本書的原畫插畫（2.5D 運鏡）＋原曲＋螢幕下方歌詞。

## 使用說明

本專案為**非營利的教育使用**（2026-11-30 專案維護者註記），範圍包含其中的**音樂（歌曲與歌詞）、圖片（繪本插畫）與文字**：MV 用於學校內部、非營利的教學，不販售、不營利。

本 repo 只放程式、時間軸（含歌詞文字）與紀錄；歌曲音檔、原書頁圖、放大圖和成品影片都不在 repo 裡（見 `.gitignore`）。

## 內容

- `tools/`：製作與檢查程式（`tools/pipeline/` 是階段流程與驗證，說明見 `tools/pipeline/README.md`）。
- `02-mv/<書>/`：每本書的 `timeline.json`、`status.json`、`camera_script.json` 等設定與紀錄。
- `PROGRESS.md`：進度與決定的紀錄。

`tools/beat_grid.py` 複製自 [cinecode](https://github.com/sarpstar/cinecode)（MIT License），檔頭有註明。
