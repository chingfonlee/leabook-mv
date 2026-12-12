# leabook-MV 進度摘要（2026-11-28 更新）

## 2026-12-12 《在陽光中歌唱》原圖版（singing-in-the-sunshine-v2）全流程完成（最新）
- 成品：`03-mv-out/singing-in-the-sunshine-v2_480p.mp4`、`_1080p.mp4`（281 MB、232.88 s、1080p60、-16.0 LUFS）。G1／G2／G3 原話：「G1 OK」「G2 OK」「G3 OK」。第一版（singing-in-the-sunshine）未動。
- 圖：使用者整理的 16:9 無字圖（1672×941），在 `01-src/books/singing-in-the-sunshine-art/`（不進 git；page-02..19，page-01 沿用封面；被換掉的版本在 `_square_v1/`）。歌、歌詞、時間沿用第一版。
- 鏡頭：33 個（使用者要求同一張圖不連續重複，三組 a／b 合併）；裁圖座標是**新圖的實際像素**（不是 1600×777 跨頁座標）。cover 版面有 1.0→1.06 推近，裁圖要留頭頂空間。
- 程式：`config.BOOK_UPSCALE` 加 `box_scale: False`，`upscale_book.py` 依此不縮放座標（使用者同意；其他書行為不變）。
- S8：2blend、Colab T4、28 張、0.13 units。S5 本機 480p 33 clip。`camera_profile` 沿用第一版（未另做 probe）。stretch_check 降強度：p06a、p05b、p15b、p11b、p15a。
- 30 FPS 版：`04-mv-1080fp30/singing-in-the-sunshine-v2_1080p30.mp4`（`render_mv.py --fps 30` 用同一批深度 clip 重新合成，crf 18、254 MB，含封面；其他書的 30 FPS 檔是 crf 21，使用者說不用另壓）。
- 已知：約 62 s 小女孩的腳、約 210 s 兩個小孩的手被歌詞蓋住（使用者已看片核可）。`9逃離與再次跌倒` 右側野狼裁到一半（使用者未改圖）。歌詞時間仍未人工逐句聽過核對。

## 2026-12-11 第七本《在陽光中歌唱》（singing-in-the-sunshine）全流程完成
- 成品：`03-mv-out/singing-in-the-sunshine_480p.mp4`（S7）、`03-mv-out/singing-in-the-sunshine_1080p.mp4`（G3，164 MB）。S1–S9、G1／G2／G3 全 ok（使用者原話：「G1OK」「G2 OK」「G3 OK」）。
- 資料：頁圖用既有 `01-src/books/singing-in-the-sunshine/page-01..18.webp`（page-01 已換成使用者原稿 cover.jpg 縮 1600×777，去掉游標；舊檔備份 `02-mv/<書>/page-01.webp.bak-with-cursor`）；歌／歌詞在 `_songs/singing-in-the-sunshine.mp3／.txt`；歌長 229.88 s，end 224.88＋fade 5。
- S2：Whisper 只取時間，歌詞時間由人工依字級時間對齊（60 行），**未人工聽過核對**（使用者說「聽起來可以」）。
- S3：36 鏡頭、30 個 crops；BPM 141.2、對拍 35 個換圖點。已知：頁面中央有淡接縫；p17／p18 沒用。
- S8：2blend（使用者選），Colab T4，30 張＋封面，0.19 units（515.16→514.97）；`config.BOOK_UPSCALE` 已加此書。
- 畫風：`camera_profile` small／stretch_max 1.5（probe p02／p13a／p01c；bgtex_q25 4.86 近 5.0 邊界）。運鏡**依每句歌詞與畫面逐鏡頭指定**（`timeline.json` 的 `camera_notes`），不依副歌（這首副歌歌詞每次不同，planner 抓不到）；七個鏡頭被 stretch_check 降強度。使用者要求第 32 鏡（p01c，約 3:15）不要心跳抖動，改 `micro_orbit`。段落備份：`camera_script.section-planned.json`、`camera_script.v1-heartbeat.json`、`timeline.json.pre-s31fix`；舊 G2 `preview/mv_cover_depth_gpu_480p_cover_v1_heartbeat.mp4`。
- S9：本機 RTX 3050，36 clip（深度 small，60fps，ssaa 2.0，17.6 分）＋合成；-16.0 LUFS。小測資料夾 `depth_local1080_test` 可刪（要先問使用者）。
- 待人工核對：歌詞時間；整本 36 個 1080p clip 只目視 3 個（其餘使用者看片確認）。使用者提過可提供「無字版」頁圖（目前裁圖解析度偏低），未提供，沒用。

## 2026-11-29 本機 1080p 深度＋S9／G3 登記

- **新 skill** `leabook-depth-1080-local`（`~/.claude/skills/`）＋ **`tools/local_depth_hires.py`**：用 S8 放大圖（`timeline_hires.json`）在本機 RTX 3050 做 1080p 深度＋新運鏡 clip，輸出 `02-mv/<書>/depth_local1080/`（`report.json`、`local_depth_1080.log`）。整本約 6–11 分鐘（60fps、ssaa 2.0）；深度圖仍是 518（模型固定）。
- **六本書都已有本機 1080p 深度 clip**：想回去的地方（`depth_local1080_full42` 與 `_full42b` 兩份相同設定結果，合成用 full42b）、小楊桃 34、如果 26、像魚 30、我愛的人 34、蹦蹦跳跳 35（用原版 timeline.json＋c18 暫定，2026-11-28 使用者同意）。紀錄：`LOCAL-DEPTH-1080-FULLBOOK-TEST.md`。
- **第一本 1080p 成品**：《我想回去的地方不叫家》`03-mv-out/<書>_1080p.mp4`（265 MiB、256.08 s、1920×1080 60fps、封面內嵌；串流與 `preview/mv_local_depth_1080p.mp4` 逐位元相同）。使用者 2026-11-29 說「這本可以  請完成」→ G3 已登記。
- **pipeline 新增 S9、G3**（`tools/pipeline/`：config.py STAGES／GATES／`CORE_STAGES`／`BOOK_S9`、status.py 舊檔相容、pipeline.py、`verify/s9_1080p.py`、`verify/g3_1080p.py`、`make_final.py --p1080`、README）。單獨 `verify <book>` 仍只跑到 S7；1080p 用 `--stage S9`／`--stage G3`。備份 `*.orig-pre-s9g3`。測試（暫存複本，正反各項）與限制見 README「S9 / G3」節。
- **已知、未處理**：五本 `verify <book>` 的 G2 報 `STALE`（11/28 12:10 `timeline.json` 被重寫加入 camera_profile、比 480p 成品新；內容沒變，各階段已登記 done 所以不翻狀態，改動前就有）。蹦蹦跳跳沒有 status.json（S1–S7 未登記），要先補登才能 `record S9`。
- **第二本 1080p 成品**：《親愛的小楊桃》`03-mv-out/dear-xiao-yangtao_1080p.mp4`（143,683,646 bytes、267.97 s、1920×1080 60fps、封面內嵌；合成 00:30–00:44 約 15 分鐘，log `02-mv/dear-xiao-yangtao/render_local_depth_1080p.log`）。S9 verify PASS、音量與 480p 成品相同（mean -16.0／max -0.6 dB）、三格檢查圖 `preview/mv_local_depth_1080p_contact.jpg`（p18 兩側模糊帶與 480p 成品相同，是直式圖的既有版面）。使用者 2026-11-29 說「可以，請完成」→ S9、G3 已登記、G3 verify PASS。備份 `status.json.bak-pre-s9g3`。
- **2026-11-29 使用者說「四本都可以」**：如果、像魚、我愛的人 → S9 record、G3 approve（note 為原話）、`make_final.py --p1080` → `03-mv-out/if-normals-story_1080p.mp4`（259,630,023 bytes）、`leap-like-a-fish_1080p.mp4`（173,188,330）、`the-people-i-love-the-songs-i-love_1080p.mp4`（237,669,801）；三本 G3 verify PASS（首末格封面相似度 0.90–0.91、無黑畫面、串流與預覽相同）。各書 `status.json.bak-pre-s9g3` 備份。report：五本 S9／G3 ok。
- **蹦蹦跳跳尚未登記**：使用者已看過 1080p 說可以，但沒有 status.json；`--dry-run verify` S1、S2 PASS，**S3 FAIL `S3_FOCUS_MISSING` c18**（暫定，不改）；G1／G2 也需使用者明說核可才能 approve（G2 來源是 timeline_clean 的 480p）。等使用者決定怎麼補登。→ 使用者說「加進例外表」：`config.py` BOOK_EXCEPTIONS 蹦蹦跳跳加 `"skip": {"focus"}`（整本規則，目前只有 c18 觸發；備份 `config.py.orig-pre-c18skip`），S3 PASS（c18 變 INFO LEGACY_EXCEPTION）；S1–S3 已補登（建立 status.json）；G1 檢查 PASS（`draft_clean_flat_480p.mp4` 168.40 s），**等使用者明說 G1、G2 OK**。→ 使用者說「G1 G2 都可以」：G1 approve → S5 補登（depth_clean480，hash 40b7f4fe…）→ G2 approve（`mv_clean_depth_gpu_480p_cover.mp4` 168.40 s、PASS）→ S7 補登（WARN S7_REMUXED 為預期）→ S9 record（原版 timeline 的 1080p，168.40 s）→ G3 approve（note「四本都可以」＋c18 例外）→ `03-mv-out/bouncing-jumping-me_1080p.mp4`（155,110,313 bytes），G3 verify PASS。
- **六本 1080p 全部完成（2026-11-29）**：`report` 六本 S1–S9、G1–G3 全 ok；成品 `03-mv-out/<書>_1080p.mp4`。
- **整理資料夾（2026-11-29，使用者說「AB都刪除」）**：已刪 想回去的地方 `depth_local1080_full42`／`_skilltest`／`_progresstest`、`preview/mv_local_check`、`depth_gpu1080_t4`／`_t4_drill`／`_t4_drill2`＋三個 `*_vm_logs`、`preview/s9_test_flat_1080p_{10s,intro}.{mp4,ass}`；六本 `preview/codex_check`；如果 `preview/mv_local_depth_1080p_nocover.mp4`＋`_contact.jpg`、`depth_gpu480_test3/4/5/7/10`；暫存 `s9test_run2`（998 MB）、`s8cover`（封面已在 `_hires_stage`，雜湊相同）。保留：`_hires_stage/<書>/out`、`depth_local1080`（想回去的地方 `_full42b`）、`preview/mv_local_depth_1080p.mp4`、`03-mv-out` 成品；刪後 report 六本仍全 ok。
- **整理資料夾 C1（2026-11-30，使用者說「只刪 C1」）**：已刪 如果 `mv.mp4`、`depth/`、`depth_gpu480/`（例外表用 `_full`）、`lab/`、`preview/` 舊版（mv_cover_480p、mv_cover_depth_480p、mv_cover_depth_gpu_480p、_endcard、_full、compare_cover/card/fit、smooth_test_A/B、contact_gpu_vs_old.jpg、lyric_size_compare.png）；小楊桃 `preview/mv_cover_depth_gpu_480p.mp4`、`_face.mp4`、`depth_choreo1080_test3/`、`preview/codex1080_test3/`、`preview/camera/`；像魚 `preview/mv_cover_depth_gpu_480p.mp4`；我愛的人 `preview/fix_p05_p07.mp4`；想回去的地方 `preview/camera_depth_test/`。**保留** C2：`depth_choreo480`、`_stretch360`、`camera_style_probe`（leabook-camera-style skill 與 eval_rule.py 會讀）、蹦蹦跳跳原版 480p。刪後 report 全 ok；S5 PASS；G2 只剩原有的 STALE（timeline 11/28 重寫）。
- **git（2026-11-30，使用者要求）**：`git init`、`.gitignore`（排除 01-src、媒體、_hires_stage、03-mv-out、depth／preview／_stretch、venv、tools/.pack），第一個 commit `c120130`（268 檔、約 8 MB），使用者說「公開也可以」後 push 到 https://github.com/chingfonlee/leabook-mv（公開）。
- **歌詞閱讀時間（2026-11-30，試做中）**：六本用「0.5 s＋每字 0.2 s」算有 20 句太短；模擬「唱完多停 0.8 s」只救得了 2 句（其餘下一句緊接著唱）。改試「上一句留在上方」：`render_mv.py --lyric-prev 1.0`（試驗選項，預設關、備份 `render_mv.py.orig-pre-lyricprev`）：緊接下一句的那句，縮成 78%、約 75% 不透明度，在新句上方再留最多 1 s。樣片 `02-mv/the-place-.../preview/lyric_prev_compare.mp4`（2:44–3:14 並排，左現在右樣片）。使用者看後說「不採用」。字幕維持一行；使用者說「移除」：`render_mv.py` 已還原成 `.orig-pre-lyricprev`（保留音量與 shot_xfade），30 s 片段 1800 格＋音軌與移除前逐位元相同。
- **音量一致（2026-11-30，使用者同意 -16 LUFS）**：參考 agent-video-toolkit 的 qc.py。六本成品實測 -11.5（蹦蹦跳跳）～-16.7（我愛的人）LUFS，差 5.2 dB。`render_mv.py` 加 `--loudness`（量歌曲實際用到那段＋淡出，整首一個線性增益，峰值上限 -1 dBTP，不壓縮）；沒加時輸出逐位元相同（1385 格＋音軌比對）。實測 240p 整首：想回去的地方 -14.0→-16.0、我愛的人 -16.6→-16.1（峰值 -1.1）。G2／S9 verify 新書加 `G2_LOUDNESS`／`S9_LOUDNESS`（偏離 >1 LU 報 WARN），六本不量；六本回歸結果與改前相同。skill g2／s9 合成指令已加 `--loudness -16`。備份 `*.orig-pre-loudness`。**六本成品音量沒動**（使用者要統一時會一本本指定，只換音軌另存新檔）。
- **節拍＋轉場測試（2026-11-30，使用者同意；只在《我想回去的地方不叫家》、480p）**：
  - 新增 `tools/beat_grid.py`（cinecode commit c8a3e75 原檔，MIT，檔頭註明）→ `beats.json`：69.83 BPM、小節 3.44 s、pulse 4.77x、強拍可信度 1.50。
  - 新增 `tools/beat_snap.py` → `timeline_beat.json`：換圖點吸附拍子（使用者選「改成拍子」；小節線規則只能動 4/41，留在 `timeline_beat_bar.json`），36/41 移動、最多 0.54 s、不晚於該句歌詞；每個換圖點有自己的淡化長度 `shot_xfade`（副歌 0.8 s、其他 1.6 s）。
  - `render_mv.py` 支援 `shot_xfade`（備份 `render_mv.py.orig-pre-shotxfade`）；沒這個欄位時輸出逐格相同（14 s、840 格 framemd5 比對）。
  - 運鏡用實測 BPM 重排：`camera_script_beat.json`（42 鏡中 10 鏡的運鏡和原版不同，比較時要記得）、破圖檢查 10 鏡降強度、無 !!；鏡頭 `depth_beat480/`。
  - 成品 `preview/mv_beat480_test.mp4`（256.08 s、sharp 6.11／swing 0.3%）、`_contact.jpg`；並排 `preview/mv_beat480_compare_chorus1.mp4`（第一段副歌 30 s，左舊右新）。使用者看後說「新版較好」→「同意套用」。
  - **已套用到新書流程**：S3 驗過後、G1 前跑 `beat_grid.py` → `beat_snap.py --in-place`（改寫 timeline.json，備份 `.pre-beat`；拒絕六本舊書、G1 已核可、已對過拍）；S3 verify 加 `S3_XFADE_COUNT/RANGE`（ERROR）、新書 `S3_NO_BEATS`／`S3_NOT_BEAT_SNAPPED`（WARN）；`camera_planner.py` 沒給 `--bpm` 時讀 `beats.json`。skill `leabook-mv-pipeline`（S3 reference、11 步表）、`leabook-camera-style`、pipeline README 已更新。測試：in-place 結果與測試版相同、四種拒絕都擋下、planner 讀到 69.832；六本 S3 回歸全 PASS、無新 WARN。**新書 S3 的新檢查碼還沒實跑**：使用者說「只要更新skill 等下一本再來驗」。六本書的 timeline／成品都沒動。
- **skill／pipeline 收尾（2026-11-30，使用者說「照建議做」）**：
  - **新書流程**寫進 skill `leabook-mv-pipeline`：S1→S2→S3→G1→S8 放大（使用者選 4x／2blend）→ `leabook-camera-style`（camera_profile＋camera_script）→ S5 本機新運鏡 480p（`camera_render_local.py ... --height 480 --fps 60` → `depth_choreo480/`）→ G2（`render_mv.py --depth-dir depth_choreo480`）→ S7 → S9 本機 1080p → G3 → `make_final.py --p1080`。`references/s9-unimplemented.md` 改名 `s9-1080p.md` 並重寫；s5-depth／g2-mv／s7／s8 同步；`leabook-depth-1080-local`、`leabook-camera-style` 過時句子已改。skill 檔備份 `*.orig-pre-1130`。
  - **pipeline S5 兩種模式**：`config.LEGACY_S5_BOOKS`（六本）不變；其他書＝camera 模式（要 camera_profile、camera_script.json 鏡頭數一致、`depth_choreo480` 480 高 60fps、clip 不比 camera_script 舊＝`STALE_CAMERA`；不要求 BOOK_DEPTH_OK）。G2 的 STALE_DEPTH 用同一資料夾。改了 `config.py`、`verify/s5_depth.py`、`verify/g2_mv.py`、`README.md`，備份 `*.orig-pre-s5camera`。六本回歸：S5 全 PASS、G2 與改前相同（只有原有 STALE）。**camera 模式已測（使用者說「可以，測試」）**：暫存區假新書（像魚的 timeline＋camera_script＋30 支 depth_choreo480，書名不在 LEGACY 表）用臨時腳本 `scratchpad\s5cam
un_s5.py` 直接呼叫 `s5_depth.check`：正常＝PASS；劇本比鏡頭新＝STALE_CAMERA；缺 camera_profile＝S5_NO_CAMERA_PROFILE；少一支＝S5_CLIP_COUNT＋S5_CLIP_MISSING；劇本少一鏡＝S5_CAMERA_SHOTS；缺劇本＝S5_NO_CAMERA_SCRIPT；換成 1080 clip＝S5_CLIP_SIZE；還原後 PASS。專案檔沒動。
  - `eval_rule.py`（唯讀）重跑：規則 6/6、留一 5/6，與 rule.md 一致。`trigger_check.py`：2026-11-30 使用者同意後跑了，但**結果無效**——終端的 claude CLI 登入過期（`Failed to authenticate: OAuth session expired`），40 次都沒進到模型（花費 0），所以 10 句「應觸發」全 FAIL、10 句「不應觸發」只是因為沒反應而 PASS。使用者重新登入後重跑：**20/20 PASS**（10 句該觸發的 40 次全叫出 camera-style；10 句不該觸發的都沒叫它，其中 7 句叫了別的 skill、3 句先用 Glob）。結果檔 `scratchpad	rigger	rigger_result2.json`。4 個 eval 未跑（會在專案裡跑、可改檔，要先決定保護方式）。
- **其餘四本**（如果、像魚、我愛的人、蹦蹦跳跳）：2026-11-29 使用者要求逐本合成後列出影片位置、由使用者確認；**確認前不登記 S9／G3、不跑 make_final**。00:53–01:21 依序合成完成（如果 8.5、像魚 6.5、我愛的人 7.4、蹦蹦跳跳 5.7 分鐘），都在 `02-mv/<書>/preview/mv_local_depth_1080p.mp4`＋同名 `_contact.jpg`，log `02-mv/<書>/render_local_depth_1080p.log`（結尾 Broken pipe 為已知雜訊、都有 `done ->`）。
  - **如果補封面（2026-11-29 使用者要求「前後補封面、結尾四秒補封面」）**：封面用既有 `upscale_book.py` 的 `--stage-root` scratch 模式在 Colab T4 只放大 1 張（4x，1600×777→6400×3108，session `s8cover-ifn-1129a`，STOP CONFIRMED，units 515.44 不變）→ `_hires_stage/if-normals-story/out/cover.webp`；`timeline_hires.json` 加 `book_cover`（page-01、3／5／1.5，與其他書相同；備份 `.bak-pre-cover`；`timeline.json` 未改）。重新合成 09:28–09:39 → `preview/mv_local_depth_1080p.mp4`：186.68 s、247.4 MiB、S9 PASS、音量 -18.1／-4.8 dB；首尾抽格確認片頭 3 秒、片尾 5 秒封面、交叉淡化、不經黑畫面；log `render_local_depth_1080p_cover.log`。無封面版改名 `preview/mv_local_depth_1080p_nocover.mp4`（＋`_nocover_contact.jpg`）。仍等使用者看片確認。
  - （以下為無封面版的舊紀錄）如果 178.68 s／243.7 MiB、S9 PASS；**和 480p 成品（`_fade` 版 185.08 s）長度不同**：timeline 只到 178.68（fade_out 4 秒、結尾淡黑），`_fade` 版的額外約 6.4 秒片尾是 11/26 另外做的，做法沒有紀錄；音量 -17.9／-4.1 dB（480p -18.1／-4.2）。
  - 像魚 198.97 s／164.9 MiB、S9 PASS、音量與 480p 相同（-16.9／-1.3）。
  - 我愛的人 218.72 s／226.5 MiB、S9 PASS、音量相同（-19.5／-1.7）。
  - 蹦蹦跳跳 147.6 MiB、音量相同（-12.9／-1.0）；S9 verify 拒絕（沒有 status.json，S1 未完成），要先補登 S1–S7；用原版 timeline，鏡頭時間和已核可 480p（timeline_clean）不同（抽 90 s／151 s 比對確認）；c18 暫定。
  - 三格檢查圖都看過，沒看到切臉或破圖；直式頁兩側模糊帶是既有版面。沒看完整動態、沒逐句核對歌詞。

## 2026-11-28《想回去的地方，不叫家》新敘事運鏡 480p 合成預覽（待使用者審看）

- 使用既有 `tools/render_mv.py`，讀取本書 `timeline.json` 與新運鏡 `depth_choreo480/` 的 42 支影片，未重跑深度、未新增執行／驗證腳本。
- 指令：`tools/.venv-depthflow/Scripts/python.exe -X utf8 tools/render_mv.py 02-mv/the-place-i-want-to-go-back-to-isnt-called-home/timeline.json --layout cover --depth-dir 02-mv/the-place-i-want-to-go-back-to-isnt-called-home/depth_choreo480 --height 480 --out 02-mv/the-place-i-want-to-go-back-to-isnt-called-home/preview/mv_choreo480_20261128.mp4`。
- 新預覽：`02-mv/the-place-i-want-to-go-back-to-isnt-called-home/preview/mv_choreo480_20261128.mp4`；852×480、60fps、H.264＋AAC、256.083 秒（歌曲 248.08 秒＋封面 8 秒），64,805,828 bytes。使用預設歌詞 1.5 倍、CRF18、bframes=0、轉場 1.6 秒；含片頭 3 秒／片尾 5 秒完整封面。
- 既有 `tools/check/contact3.py` 產出同目錄 `mv_choreo480_20261128_contact.jpg`，42 鏡各三格共 126 格，已初看。既有 `tools/check/sharp.py <新影片> 30 4`：mean 5.90、frame-to-frame swing 0.3%。歌詞時間尚未人工逐句核對，運鏡待使用者確認。
- 合成正常結束；結尾解碼程序的 Broken pipe 訊息為本文件既有說明的已知訊息。舊版 `status.json`／成品不變，未將新預覽登記為已核可。`pipeline.py --dry-run verify ... --stage G2` 仍檢查舊的 `mv_cover_depth_gpu_480p_cover.mp4`，回報該舊檔 STALE，不能當作本次新預覽的驗證結果；日誌留在新預覽旁的 `.pipeline_check.log`。

## 2026-11-28 新敘事運鏡 480p 六本製作（Codex；已完成）

- 使用者已要求逐本製作六本的 480 小圖深度資料，並記錄為**新運鏡方式**：依歌詞情緒、歌曲段落、同頁出現次數，從 15 種運鏡中選擇，與舊版交替 Drift 區分。
- 沿用 `leabook-camera-style` skill、各書既定的 `camera_profile` 與既有 `camera_script.json`；已有劇本不重跑規劃器。模型離線使用快取，逐本在本機 RTX 3050 Laptop 4GB 執行，480p／60fps。
- 小楊桃先前的 34 鏡保留並補驗證；其餘依現有狀態執行 planner → stretch check → render。未修改 `tools/` 或 timeline，未開 Colab，整本 MV 尚不合成。
- 每本輸出：`02-mv/<book>/depth_choreo480/`；深度位於 `_work/depth/`（large 模型為 `_work/depth_large/`）。驗證、各階段 log、THN／!! 抽格：`preview/codex_check/batch_20261128/`。
- 詳細紀錄與目前狀態：`CHOREO480-20261128.md`；執行狀態：`adhoc_jobs/choreo480_20261128/status.json`。完成狀態以該次驗證結果為準；技術通過不代表使用者已接受運鏡。
- 蹦蹦跳跳 c18 無 focus 仍為「暫定」。本機深度處理器會保持比例並取 14 倍數，短邊不保證 504–518；逐張比對處理器應輸出的尺寸，不放大 npy 冒充高解析深度。
- **完成結果**：六本全部通過技術驗證，共 **201 張 float32 深度圖、201 支 480 高度／60fps 鏡頭、6 支比較牆**。小楊桃 34、想回去的地方 42、蹦蹦 35、如果 26、像魚 30、我愛的人 34；小楊桃沿用既有成果，其餘新渲染 167 鏡。深度圖均為有限的 0..1 數值，尺寸逐張符合本機處理器；影片均可由 ffprobe 讀取，尺寸、幀率、片長通過檢查。
- **審看待辦**：75 個 FIX、8 個 THN、0 個 !!；THN 共 24 張抽格。THN 分別為蹦蹦 S003/p11、S010/p16、S011/p09、S026/p09、S027/p11；如果 S001/p02；像魚 S009/p08；我愛的人 S012/p12。已初看中間抽格，完整動態與使用者驗收仍待確認，未視為正式視覺核可。
- **留存與保護**：各書驗證資料夾另存 `camera_script.rendered.json` 與 `output_manifest.json`（實際劇本、timeline、輸出 SHA-256）。本批受保護的 timeline／tools 雜湊無變動；既有 depth_* 檔案大小與修改時間無變動。詳細結果以 `CHOREO480-20261128.md`、各書 `validation.json` 與 `adhoc_jobs/choreo480_20261128/summary.json` 為準。

## 2026-11-28 2.5D 敘事運鏡系統（交接；最新）

**目標**：把 2.5D 鏡頭從「每兩鏡反向的 Drift」改成「劇本驅動」：依歌詞情緒、歌曲段落、同頁重複次數選運鏡，並依畫風決定深度模型與破圖上限。設計與實測結論全在 `CAMERA-NARRATIVE.md`（§1–7 運鏡語法、§8 518 深度與破圖、§8.1 第二本複測、§9 六本畫風設定表＋新書流程）。

**新增工具**（都已實測）
- `tools/colab_setup/camera_moves.py`：15 種運鏡＋速度曲線＋調色（純 stdlib，Colab／本機共用）；`fx.inpaint` 用於破圖量測。
- `tools/colab_setup/depthflow_choreo_shot.py`：依 camera spec 渲染一個鏡頭。
- `tools/camera_planner.py`：timeline.json → `camera_script.json`（段落／情緒／同頁記憶／beam search，含中文理由，可手改；`camera_notes` 手動覆寫）。
- `tools/camera_render_local.py`：本機渲染劇本鏡頭或樣本牆（`--gallery`、`--emotion`、`--all-moves`）；深度預設讀 `camera_profile`。
- `tools/camera_stretch_check.py`：量每鏡頭最差一格「被拉伸像素 %」，超過 `camera_profile.stretch_max` 就降強度（×0.75／×0.85，最多 4 次）；細網結構改 push_in 並標 `THN`；`--apply` 寫回（留 `.before_stretch.json`）。
- `tools/camera_style_probe.py`：一本書的畫風取證（自動挑 3 頁、small/large/fusion 深度比較、拉伸階梯），輸出 `02-mv/<書>/preview/camera_style_probe/`；結尾自動跑 `tools/camera_style_features.py`（特徵＋規則建議 → report.json、recommendation.json；`--no-features` 可略過）。
- `tools/colab_setup/depth_hires.py`：高解析深度實驗（df518/guided/hires/fusion）；結論 fusion 不用。
- 修改：`colab_depthflow_book.py`（`--camera`；Colab 深度模型讀 profile → `DF_DEPTH_MODEL`，hires timeline 回頭讀 timeline.json）、`colab_setup/depthflow_run.py`（jobs 第 10 欄 spec）、`colab_setup/depthflow_depth.py`（`DF_DEPTH_MODEL`）、`colab_preflight.py`（choreo stub）。預檢 PREFLIGHT OK。

**六本 `camera_profile`**（已寫進各書 timeline.json；該檔被程式重寫過，縮排變 1 格、內容不變）
小楊桃 small 1.5｜想回去的地方 large 3.0｜蹦蹦跳跳 small 1.5｜如果 small 1.2｜像魚一樣跳 large 1.5｜我愛的人 small 1.2。
規律：線稿／賽璐珞 1.2、柔和鉛筆水彩 1.5、墨線繁複背景 3.0；large 只在主體藏在場景裡（人群、窗後）；細網頁改 push_in。

**Skill `leabook-camera-style`（`~/.claude/skills/leabook-camera-style/`，subagent 寫，已驗證）**
- 流程：probe → 規則建議 → 看 ladder／depth_sheet／edges_zoom 確認 → 寫 profile（已有的不覆蓋，除非使用者同意）→ planner → stretch check。
- 規則（`tools/camera_style_features.py` 頂端常數；說明 `references/rule.md`）：lineart = white≥0.30 且 contrast≥230 → 1.2；否則 bgtex_q25≥5.0 → 3.0，其餘 1.5；large = 非線稿、white<0.30、large_extra_scene≥0.30；thin_ridge>0.18 = 細網頁。
- 評估：六本樣本內 6/6；留一法深度模型 5/6、上限 5/6（3.0 只有一本，留出時必錯；large 邊界窄）。規則說 3.0 或 large、或特徵接近門檻時，一定要目視確認。拉伸可見度特徵無效，未用。
- 未完成：描述觸發優化（claude CLI 登入過期，使用者需重新登入後跑 `scripts/trigger_check.py`）；4 個 skill eval 寫好但未執行。
- 另外：想回去的地方的 probe 自動挑了 p03/p04/p05（之前手動測 p09/p12/p10）；規則把 p03 的墨線裂縫也判為細線結構。

**本機環境（已設定）**：RTX 3050 跑 DepthFlow 渲染（Windows 圖形設定兩個 python.exe 設高效能）＋深度（venv 換成 torch 2.15.0+cu132）。480p 預覽不需 Colab；1080p 10 秒鏡頭約 11–17 秒；深度每張 0.2 秒（每程序另有 25 秒暖機）。

**camera_script.json 現況**：小楊桃（已套破圖檢查，12/34 調降）、想回去的地方、蹦蹦跳跳（只跑過規劃器）；如果、像魚、我愛的人未跑。

**預覽素材**：`02-mv/dear-xiao-yangtao/preview/camera/`（gal_all 每情緒招牌、gal_longing 思念 5 種、gal_moves 全 15 種、script_test、r1080_test、depth518）、`02-mv/the-place-i-want-to-go-back-to-isnt-called-home/preview/camera_depth_test/`、六本 `preview/camera_style_probe/`。

**後續更新**：六本新運鏡 camera_script 與全部 480p 深度圖／鏡頭已完成，見上方 Codex 製作紀錄。與舊 Drift 的主觀對照、完整 MV 合成仍待使用者確認。`--camera` 未在真 Colab VM 跑過；規劃器待改（方向一致性改看主體螢幕位移、從音樂偵測 BPM、第二段副歌斜推偏多）；skill 觸發優化與 eval 執行仍未完成。


## 2026-11-28 S9 進度（交接；最新，比下一節更新）
完整紀錄：`PIPELINE-S9-RESEARCH.md`（設計、渲染瓶頸量測、GPU 評估、審查、Colab 試跑與救援演練）；腳本在 `S9-research/`；交接提示詞 `NEXT-SESSION-PROMPT.md`（舊版備份 `NEXT-SESSION-PROMPT.md.bak-1128-pre-s9`）。
- **設計已確認**：衍生 `02-mv/<book>/timeline_hires.json`（`tools/pipeline/make_hires_timeline.py <book>`，含 `hires_dir`、`hires_scale`，原 timeline 不動）；1080p 深度全 42 鏡頭 T4；S9＋G3 進 pipeline（**尚未寫進 pipeline.py**）；成品 `03-mv-out/<book>_1080p.mp4`。
- **渲染加速（已套用）**：`render_mv.py` 多執行緒 `--jobs`（預設 8，範圍 1..16、jobs×2<48），瓶頸是每格 PIL transform；輸出與原版逐位元相同（76 項驗證 PASS），1080p 2 秒片段 77.9→17.0 秒；備份 `tools/render_mv.py.orig-pre-threads`。全曲估約 10 分鐘（外推）。改重取樣會改畫面，不採用。
- **Colab 腳本補強（已驗證，mock＋T4 實測）**：`colab_depthflow_book.py`（GPU 型號斷言、`--fallback-gpu none`、看門狗驗證、session 唯一、stop 確認、check_clips 驗寬高幀數、hires 預設 pack 8 MB／timeout 30、失敗保留 VM＋自動救援迴圈、STOP REFUSED 救援、VM 日誌存到 `<outdir>_vm_logs/`、save_vm_logs 保活與 150 秒上限）；`colab_l4.py`（下載期間 `vm_keepalive` 每 45 秒保活、pack 下載逾時依大小）；兩個看門狗 salvage 納入 `/content/deliver`。每個改動檔有 `.orig-pre-*` 備份（s9fix／robust／r123／A）。
- **Colab 實測（T4，the-place…）**：3 鏡頭 0.05 units、渲染 43 秒、開機到結束 4.7 分；9 鏡頭渲染 104 秒（每鏡頭約 11.6 秒）；中斷再續跑演練成功（`--download-only` 救回、framemd5 逐一相同）；L4 一次失敗（VM 看門狗驗證失敗，原因未查明，使用者決定先不測 L4）。整本 42 鏡頭預估 12–14 分鐘、約 0.15–0.3 units。目前無 Colab session，餘額 515.44。
- **GPU 評估結論**：T4／L4／A100 都不建議用 GPU 做合成（x264 與歌詞燒入必須 CPU，最多省約 5 分鐘，且畫面無法逐位元一致）。
- **產出資料夾（the-place-i-want-to-go-back-to-isnt-called-home）**：`timeline_hires.json`、`depth_gpu1080_t4/`（3 鏡頭）、`depth_gpu1080_t4_drill/`、`depth_gpu1080_t4_drill2/`（各 9 鏡頭）、`*_vm_logs/`、`depth_run_1080_*.log`、`preview/s9_test_flat_1080p_*.mp4`（平面測試片段）。這些都是試跑／演練產物，整本請用新資料夾 `depth_gpu1080_full42`。
- **下一步**：使用者核可後開整本 42 鏡頭（T4、`--timeout-min 25`、唯一 `-s`，如 `fullmv-h1080-1128a`、`--outdir depth_gpu1080_full42`）→ 合成 1080p（新檔名）→ 使用者審片（G3）→ 寫 S9／G3 進 pipeline.py、更新 skill s9、`make_final.py` 出 `_1080p.mp4`。
- **未驗證／待辦**：1080p 深度合成路徑（`--depth-dir` 配真實 1080 鏡頭）、保活與大檔下載並行在真 VM 的影響、整本記憶體與時間、2blend 書的 hires 產生器；低風險待修項（看門狗 salvage 條件補 `deliver/depth`、`budget_warning` 高估、`VM_HB_MIN` 5→8–10、`RESCUE_LOOP_MIN` 10→15）；準備流程優化（約省 1–2 分鐘，使用者說先不優化）。
- 另：`02-mv/the-place…/` 內的 `_stretch360/`、`camera_script*.json` 是別的 session 產生的，與 S9 無關，沒動。

## 2026-11-28 現況（下面這節是 S9 之前的狀態；S9 以上節為準）
- **六本 480p 2.5D 全部完成**，成品都在 `03-mv-out/<book>_480p.mp4`（內嵌封面縮圖＝片頭封面圖）。《我們的故事》《像魚一樣跳躍》使用者已 OK（下方表格仍寫「待確認」是舊字）。《蹦蹦跳跳的我》c18 無 focus，使用者標「暫定」，人工審查通過後才進 1080p（見記憶 bouncing-c18-pending-review）。《如果》是舊做法定稿（無 book_cover、成品用 `_fade` 版 185.08s）。
- **前半 pipeline 已程式化＋可驗證**：`tools/pipeline/pipeline.py`（`next / verify [--stage] [--dry-run] [--record] / record / approve G1|G2 --user-approved / annotate / reopen / report`）、`status.json`（每本 `02-mv/<book>/`）。階段 S1,S2,S3,G1,S5,G2,S7；G1/G2 只有使用者說 OK 才能 approve。規格 `PIPELINE-PLAN.md`、審查／測試報告 `PIPELINE-SKILL-*.md`、`PIPELINE-UPSCALE-*.md`。例外表在 `tools/pipeline/config.py`（BOOK_EXCEPTIONS；歌詞每行 ≤14 字嚴格）。
- **Skill**：`~/.claude/skills/leabook-mv-pipeline/`（SKILL.md＋references/s1…s9、troubleshooting）。做書、接續階段、approve 都先讀它。
- **S8 小圖放大（側階段，不寫 status.json）已完成並實測**：`tools/pipeline/upscale_book.py`；Real-ESRGAN anime 6B 權重（sha256 `f872d837…99da`，載入前比對）＋`spandrel==0.4.2`（2026-11-28 固定，Colab Python 3.13.16／torch 2.14.1+cu130，安裝腳本檢查版本）；**只用 T4**（`--gpu T4`，開機後斷言）、fp16、tile 256／pad 16；`tools/colab_setup/realesrgan_install_check.sh`、`realesrgan_upscale.py`（`--x4only`／`--x2only`）。看門狗（VM 端＋本機）開機後驗證、finally 一定 stop、下載 sha256 驗證、未驗證就保留 VM＋短保險絲（`--resume NAME`）。
- **放大決定**：4x lossless webp＝《如果》《我們的故事》《像魚一樣跳躍》《我想回去的地方不叫家》；2x blend（模型 4x 縮成 2x 與原圖 bicubic 2x 各 50%，保留蠟筆顆粒）＝《親愛的小楊桃》《蹦蹦跳跳的我》。新書要先 `--probe` 三張並排給使用者選。蹦蹦跳跳用使用者原版 1665×809（`LeaBook/01_source/06-蹦蹦跳跳的我`），裁切框已按 1665/1600、809/777 縮放，跟 `timeline.json`（原版，**不是** `timeline_clean.json`）。
- **放大圖位置**：`_hires_stage/<book>/{in,out,out_model_x2,manifest.json}`；六本都已放大，`pipeline.py --dry-run verify <book> --stage S8` 全 PASS。
- **Colab 紀律**：同時多個 run 時 session 名稱要唯一（book2、rs*、uptest-*、pinver…）、只停自己的 session、不用「Active assignments 0」判斷別人的 run 結束；餘額 515.70（2026-11-28）。
- **未做／未測**：S9（1080p 深度＋合成）完全未設計；100–300 MB 下載未測（只測 16 MB）；webp 16383px 上限檢查、S8 verify 的 manifest-vs-in 比對沒做。
- **S9 待設計（先問使用者再動手）**：放大圖如何接進 timeline（crop 座標乘放大倍率、`hires_scale`）、1080p 深度（`colab_depthflow_book.py --height 1080`，T4、唯一 session、preflight、看門狗）、`render_mv.py` 1080p 合成、新關卡 G3（使用者確認）、成品 `03-mv-out/<book>_1080p.mp4`（含封面縮圖）。建議第一本：《我想回去的地方不叫家》（4x、無 focus 例外）。蹦蹦跳跳的 hires 版與使用者已核可的 480p（timeline_clean）不同，需先徵求同意。

## 專案方向（已確認）
- 只做有歌曲的 6 本繪本（`01-src/books/_songs/`），共用音樂 `_shared/` 不用。
- 只呈現插畫（裁掉書上文字、條碼、對白字），不呈現繪本文字頁。
- 歌詞顯示在畫面下方，跟著歌曲時間。字大小 **1.5 倍**（2026-11-26 使用者選定；`render_mv.py --lyric-scale` 預設已改 1.5，即 1080p 約 93px、480p 約 41px）。
- 版面：全畫面 cover（插畫鋪滿 16:9），60fps，1.6 秒交叉淡化。橫圖沿長邊慢慢平移；直式／方形圖用 `focus` 對準臉（見流程第 4 步）；太小或太寬的圖用 `layouts: fit`。
- **畫面效果：DepthFlow 2.5D 景深視差（使用者已選定）**，強度 `--strength 1.0`。
- 原型先做 480p 給使用者看，確認後才做 1080p。

## 六本有歌曲的書
| 書 (資料夾) | 歌長 | 歌詞來源 | 狀態 |
|---|---|---|---|
| if-normals-story《如果》 | 178.68s | pdf | ✅ 480p 2.5D 版完成（新版 `mv_cover_depth_gpu_480p.mp4`） |
| dear-xiao-yangtao《親愛的小楊桃》 | 260s | pdf | ✅ 480p 2.5D 完成（2026-11-26 使用者確認：**選定 `preview/mv_cover_depth_gpu_480p_face_cover.mp4`**；無封面版 `mv_cover_depth_gpu_480p_face.mp4`；加片頭 3 秒＋片尾 5 秒無聲完整封面跨頁的版本 `mv_cover_depth_gpu_480p_face_cover.mp4`：timeline `book_cover`（render_mv 直接合成，封面和 MV 交叉淡化 1.5 秒、不經黑畫面）；timeline `focus`；舊的從上掃到下版 `mv_cover_depth_gpu_480p.mp4` 會切臉；34 鏡頭，鏡頭在 `depth_gpu480/`，T4 0.06 units；p02 獻詞壓到圖不用；p18 LOVE 氣球用 `layouts: fit`；文字頁素材：封底卡片 p01b、封面只取臉＋書名） |
| leap-like-a-fish《像魚一樣跳躍》 | 191s | pdf | 🟡 480p 2.5D 待確認（含片頭 3 秒＋片尾 5 秒封面版 `preview/mv_cover_depth_gpu_480p_cover.mp4`〔timeline `book_cover`，共 199 秒〕；無封面版 `preview/mv_cover_depth_gpu_480p.mp4`；30 鏡頭、`depth_gpu480/`、T4 0.08 units，517.50→517.42；p02/p03/p05 用 fit；預副歌後半句歌曲似乎沒唱、未顯示；歌詞時間未人工核對） |
| bouncing-jumping-me《蹦蹦跳跳的我》 | 160.4s（歌唱 20–127.5s） | pdf | 🟡 480p 2.5D 待確認：**新版（使用者提供去字圖）** `02-mv/bouncing-jumping-me/preview/mv_clean_depth_gpu_480p_cover.mp4`（timeline `timeline_clean.json`、圖 `01-src/books/bouncing-jumping-me-clean/page-NN.webp`〔cNN，跨頁已對半切，原圖寬約 590，1080p 會偏軟〕、鏡頭 `depth_clean480/`、35 鏡頭、含片頭 3s／片尾 5s 封面〔`cover-spread.webp`〕；Colab 517.28→517.08；平面草稿 `draft_clean_flat_480p.mp4` 已確認）。舊版（有字裁圖）`preview/mv_cover_depth_gpu_480p_cover.mp4`、`timeline.json`、`depth_gpu480/` 保留對照。「不想見你再回來」拆兩行；歌詞時間未人工核對） |
| the-people-i-love-the-songs-i-love（txt 標題《我們的故事》） | 211s | txt | 🟡 480p 2.5D 待確認（`preview/mv_cover_depth_gpu_480p_cover.mp4`，含片頭尾封面；34 鏡頭、`depth_gpu480/`、T4 0.06 units，517.42→517.36；p05/p02 用 fit、p07 focus 0.53；p11 不用；歌詞時間未人工核對，12.6–24.9 秒四句是推估） |
| the-place-i-want-to-go-back-to-isnt-called-home《我想回去的地方不叫家》 | 248s | pdf | 🟡 480p 2.5D 待確認（`02-mv/the-place-i-want-to-go-back-to-isnt-called-home/preview/mv_cover_depth_gpu_480p_cover.mp4`，含片頭3s/片尾5s封面；42 鏡頭、`depth_gpu480/`、T4（與另一本同時跑，units 517.28→517.08 含兩者）；p02 立像 fit、p16 裁掉底部字；歌詞已依使用者更正兩句；歌詞時間未人工核對） |

每本 18 張跨頁 `page-01..18.webp`（1600×777），大致一半插畫一半文字。

## 《如果》成品
- `02-mv/if-normals-story/preview/mv_cover_depth_gpu_480p.mp4` ← **選定版本**（2026-11-26 使用者確認；2.5D，鏡頭來自 Colab `depth_gpu480_full/`，合成用 `render_mv.py --depth-dir 02-mv/if-normals-story/depth_gpu480_full`）。抽格檢查無破圖；鏡頭只有 480 高，近看比舊版稍軟，1080p 時要用更高解析度重算鏡頭。新舊對照：`preview/contact_gpu_vs_old.jpg`
- `preview/mv_cover_depth_480p.mp4`（舊 2.5D 版，本機 720 高鏡頭 `depth/`，已被取代）
- `preview/mv_cover_480p.mp4`（平面版，對照用）
- `preview/compare_{card,fit,cover}.mp4`（版面比較片段）
- `mv.mp4`（舊的 1080p 卡片版，已不用）
- `timeline.json`：crops（各頁插畫裁切框）、shots（換圖時間）、lyrics（36 句歌詞時間）
- `depth/shot_00..25.mp4`：DepthFlow 每鏡頭短片（720 高）
- 尚未驗證：歌詞時間沒有實際聽過核對；立體感強度是使用者看過後選定的。

## 工具與流程（每本書）— 2026-11-26 小楊桃這本走完的做法
環境：Windows，ffmpeg 8.1；一律 `PYTHONUTF8=1` 加 `python -X utf8`（主控台 cp950）。pypdf 在系統 `python`（depthflow／voice-splice 的 venv 都沒有）。ffmpeg `drawtext` 在這台會當掉（Fontconfig），畫面標字一律用 PIL。檢查工具在 `tools/check/`。

**使用者要的節奏：先裁圖＋做平面草稿音樂版給使用者確認 → 確認後才跑 Colab 深度 → 合成 2.5D 480p 給使用者確認 → 確認後才做 1080p。每一步做完都停下來等使用者。**

1. **歌詞文字**：pdf 用 pypdf 抽出（txt 直接讀）→ `02-mv/<book>/lyrics.txt`。顯示一律用官方歌詞。
2. **歌詞時間**（faster-whisper large-v3-turbo，借 voice-splice 的 venv）：
   `~/.claude/skills/voice-splice/.venv/Scripts/python.exe -X utf8 tools/transcribe2.py <song.mp3> 0 02-mv/<book>/transcript2.json`
   - 不要把歌詞當 prompt（會幻覺重複）；`condition_on_previous_text=False`。只取時間，對到官方歌詞行。
   - `tools/transcribe.py` 是舊版，不用。
3. **裁圖（crops）**：`python -X utf8 tools/check/pages_grid.py 01-src/books/<book> out.jpg 1,3,5 0.6` 畫 100px 座標格看跨頁，決定每張的裁切框；`tools/check/crop_sheet.py` 把裁好的圖拼起來確認。
   - 只留插畫，確認沒有書上文字、條碼、對白字。
   - **文字頁裡能用的圖也要裁下來當素材**（使用者要求）：例如小楊桃的封面只取臉＋書名（p01）、封底生日卡（p01b）、版權頁的 LOVE 氣球（p18）。key 可以加字母（`p01b`），頁碼取 key 的第 2–3 字。
   - 文字壓在圖上、裁不乾淨的就不用（小楊桃 p02 獻詞壓到爸爸）。
   - 太窄、太小的圖不適合 cover：改 `"layouts": {"pXX": "fit"}`（置中＋模糊背景），或換掉。
4. **寫 timeline.json**（格式照 `02-mv/dear-xiao-yangtao/timeline.json`）：`pages_dir`、`song`、`end`、`fade_out`、`crops`、`layouts`、`focus`、`shots [[start, key], ...]`、`lyrics [[start, end, text], ...]`。
   - 換圖跟著樂句，圖的內容配合歌詞意思（同一張可以出現兩次，間隔遠一點）。
   - **每行歌詞 ≤14 字**（1.5 倍字才不會超出畫面），超過就在樂句停頓處拆成兩行。
   - **`focus`（防切臉）**：直式／方形插畫用 cover 撐滿 16:9 時，只看得到約一半高度；原本鏡頭從上掃到下，臉只在開頭看得到。現在每張 cover 圖都要設 `focus: {key: 0~1}`（取景框中心在裁切框的高度，0＝頂、1＝底），鏡頭固定在那裡、只輕微漂移和推拉。用 `python -X utf8 tools/check/focus_grid.py 02-mv/<book>/timeline.json out.jpg` 產生 10% 格線圖來讀臉的位置；臉在上方的通常設 0.28–0.40（底部要留給歌詞）。沒設 focus 的圖還是舊的掃動方式。
5. **平面草稿**（給使用者確認裁圖、換圖時機、歌詞，不花 units）：
   `python -X utf8 tools/render_mv.py 02-mv/<book>/timeline.json --out 02-mv/<book>/preview/draft_flat_480p.mp4`，再用 `tools/check/contact3.py` 做檢查圖一起傳。**停下來等使用者說 OK 才跑深度。**
6. **DepthFlow 2.5D（Colab T4）**：先 `python -X utf8 tools/colab_depthflow_book.py --preflight-only`（必須通過），再
   `python -X utf8 tools/colab_depthflow_book.py 02-mv/<book>/timeline.json --outdir 02-mv/<book>/depth_gpu480 -s <未被使用的名稱，如 book2> > 02-mv/<book>/depth_run.log 2>&1`
   - 小楊桃 34 鏡頭：全程 8 分鐘、0.06 units。開機前先 `colab sessions`／`colab usage`，名稱不可與活著的 session 相同；結束確認自己的 session 已不在 `colab sessions`、沒有殘留的自己的 colab python 程序（沒有別的 run 時 Active assignments 才應為 0），回報起訖 units。細節見 `COLAB-DEPTHFLOW-NOTES.md`。
   - 深度鏡頭按 shot 編號存（shot_XX.mp4）：改 crops、換圖、改鏡頭長度或增刪鏡頭都要重跑（可用 --only）；只改 lyrics／focus／layouts 不用重跑（合成時才套用）。
7. **合成 2.5D**：`python -X utf8 tools/render_mv.py 02-mv/<book>/timeline.json --layout cover --depth-dir 02-mv/<book>/depth_gpu480 --height 480 --out 02-mv/<book>/preview/mv_cover_depth_gpu_480p.mp4`，完成後刪掉旁邊的 `.ass`。
   - 預設：`--lyric-scale 1.5`、`--crf 18 --x264-params bframes=0`（關掉 B 幀，慢速平移才不會一格一格；CRF 23＋B 幀時細節每秒跳 15 次）。
   - 其他參數：`--fps 60` `--from/--to`（只做片段）`--xfade 1.6` `--layout {card,fit,cover}`。480p 整支約 6–20 分鐘，"Broken pipe" 訊息無害。
7b. **片頭片尾封面**：timeline 加 `"book_cover": {"page": "page-01.webp", "intro": 3, "outro": 5, "xfade": 1.5}`，render_mv 會在前後放完整封面跨頁（無聲），和 MV 交叉淡化（使用者不要硬切、不要經過黑畫面）；`--no-book-cover` 可關。
8. **檢查**後再傳給使用者：
   - `python -X utf8 tools/check/contact3.py 02-mv/<book>/timeline.json <mv.mp4> 02-mv/<book>/preview/mv_contact.jpg`：每鏡頭開頭／中段／結尾三格（只看中段會漏掉切臉）。看切臉、文字殘留、破圖。
   - 流暢度：`python -X utf8 tools/check/sharp.py <mv.mp4> 30 4`，frame-to-frame swing 應約 0.1–0.3%；`tools/check/motion.py` 看每格位移、重複格。
   - SendUserFile 超過 30 MB 只有桌面 app 看得到，要跟使用者說並給絕對路徑。
   - 歌詞時間還沒人實際聽過核對，回報時要說。

## Colab L4（2026-11-25 設定完成並測試）
- 工具：`tools/colab_l4.py`（start / sh / bg / put / get / stop），沿用 game-audio-studio 的 Colab 做法；HF 登入由 colab-hf skill 自動送上 VM。
- 測試結果：L4 23GB、Python 3.13、12 核、52GB RAM、硬碟 236GB；上傳、下載（sha256 相符）、背景工作都正常。測試花 0.38 units，剩 525.98。
- 用法：`python -X utf8 tools/colab_l4.py start -s mv` → 做事 → `stop -s mv`（一定要關；閒置的 VM 也會一直扣 units，不會自動回收）。長工作用 `bg`，再用 `sh "tail log"` 看進度。
- Watchdog（任務 1 完成，2026-11-25）：`start` 自動啟動 VM 內 watchdog（kernel 執行緒，3.5 小時或 20 分鐘沒心跳 → `runtime.unassign()`）和本地 watchdog（分離背景程序，3 小時或閒置 15 分鐘 → `colab stop`），兩種關機方式都實測有效；`stop` 會結束本地 watchdog。測試用 T4（L4 當時沒機器），花 0.09 units，剩 525.70。
- 2.5D 候選（都在 Colab 跑，不在本地裝）：DepthFlow（現行基準）、Apple SHARP、日式分層（SAM2 切層＋補背景＋多層視差）、可選 GEN3C。
- 安裝測試（任務 2 完成，2026-11-25）：四種方案都在 L4 裝好並各跑出 1 個測試結果，花 2.10 units，剩 **523.60**。安裝腳本在 `tools/colab_setup/`（每方案一支 `.sh`），gsplat 預編 wheel 在 `tools/wheels/`，測試成果在 `02-mv/if-normals-story/lab/install-test/`。Wan2GP 固定 commit `72d50753`，torch 2.10 cu128；細節與踩到的問題見 TASKS.md 任務 2。
  - Colab 注意：VM 預設 `UV_SYSTEM_PYTHON=true`（uv 會裝進系統 Python）、內建 torch 2.14／CUDA 13，腳本已處理。

## 目前任務（2026-11-25）
- 用途：學校教育使用；授權規則見 `COLAB-L4-PLAN.md` 第 5 節。任務 3 起 **SHARP 不再使用**；Wan2.2 改用 14B＋lightx2v 官方 Lightning LoRA（要先確認是 Apache/MIT）。
- 依序執行 `TASKS.md`：任務 1 watchdog ✅ → 任務 2 安裝測試 ✅ → 任務 3 對照片 ✅（成品 `02-mv/if-normals-story/lab/compare/compare_all.mp4`，結果與觀察見 TASKS.md 任務 3，**等使用者決定方案**）。
- Units：任務 2 後 523.40；任務 3 用 1.40，剩 **522.00**。Wan2GP 的 Lightning LoRA 用 lightx2v/Wan2.2-Lightning 的 Seko-V1（Distill-Loras 1022 版 Wan2GP 不接受）。
- 實作交給其他 session／agent，一次一個，不要同時進行。

## 下一步（舊，等使用者決定）
- A. 做另外四本的 480p 2.5D 版（每本走上面 1–6）。
- B. 先做《如果》1080p：建議先用 Real-ESRGAN 放大原圖（原圖只有約 777 高），**安裝前要問使用者**；之後 depth clips 用 `--height 1080` 重做，再 `render_mv.py --height 1080`。

## DepthFlow on L4：GPU 渲染修正（2026-11-25）
- 發現：Colab VM 的 `NVIDIA_DRIVER_CAPABILITIES=compute,utility`，沒有 NVIDIA EGL，DepthFlow（moderngl EGL）實際跑在 Mesa **llvmpipe（CPU 軟體渲染）**，約 4 fps。
- 修正：`tools/colab_setup/egl_nvidia.sh`（`source` 它）從 NVIDIA 官網抓與 VM 驅動同版（580.82.07）的 `.run`，解出 `libEGL_nvidia`／`libGLX_nvidia` 等，寫 EGL vendor json，設 `__EGL_VENDOR_LIBRARY_FILENAMES`、`LD_LIBRARY_PATH`；`gl_diag.sh` 可檢查（修好後 renderer＝`NVIDIA L4/PCIe/SSE2`）。注意：此腳本會 `cd` 到 /content/nvegl，呼叫後要回原目錄。
- 效果：ssaa 2.0 渲染 280–290 fps（3.06 秒 92 格約 0.33 秒），單鏡頭整體約 8 秒（主要是載入深度模型；p02 第一次 20 秒含下載）。舊版 CPU 渲染 ssaa 1.5 是 4 fps。
- 設定：`tools/colab_setup/compare_depthflow.py` 預設 ssaa 2.0；`depthflow_gpu_run.sh`／`depthflow_gpu_all.sh` 一次跑完。成品：`lab/compare/gpu/`、對照 `ssaa_compare_*.mp4`（左舊右新）。
- 使用者指示（2026-11-25）：授權問題不用糾結（內部、非營利教學）。
- 本次兩次開機共用 units：522.00 → 520.83（1.17）；第一次輸出因我誤在下載前關機而遺失，重跑一次。

## 一鍵流程：整本 DepthFlow on L4（2026-11-25）
- 指令：`python -X utf8 tools/colab_depthflow_book.py 02-mv/<book>/timeline.json [--height 480] [--outdir ...]`（預設輸出 `<book>/depth/`，已有的鏡頭自動跳過，`--redo` 重做）。流程：本機裁切 → 開 L4（重試）→ putdir → prep（venv＋NVIDIA EGL，若 GL 是軟體渲染就報錯）→ run（逐鏡頭、跳過已完成、各試 2 次）→ getdir（sha256）→ 本機檢查 → 一定關機。
- 實測《如果》26 鏡頭 480p/60fps/ssaa 2.0：渲染 178 秒（約 7 秒/鏡頭，含載入深度模型）、全程約 10 分鐘，**0.59 units**（520.83 → 520.24），Active assignments 0。輸出在 `02-mv/if-normals-story/depth_gpu480/`（尚未拿去合成，原本 `depth/` 沒動）。
- 穩定性修正（`tools/colab_l4.py`）：`colab exec` 預設 30 秒沒輸出就失敗（先前長指令卡住的主因）→ `sh` 現在傳 `--timeout`；新增 `putdir`/`getdir`（tar 單檔傳輸，sha256）、`wait`（輪詢 log，也是心跳）、`put` 自動 CRLF→LF；`stop` 在 `/content/deliver` 有未驗證下載的檔案時拒絕（`--force`）。
- 複測（三張《如果》圖：鏡頭 1、5、7，輸出 `depth_gpu480_test3/`）：第 1 次開機失敗自動重試成功；prep 通過 GL 檢查；渲染 3 支共 37 秒；getdir sha256 通過後才關機；units 520.24 → 519.29（0.95，多花的約 0.4 是 `stop` 裡 HF token 移除卡了 300 秒）。已修：`stop` 的 token 移除限時 45 秒，逾時照樣關機（修正尚未再次實測）。
- 時間分析（2026-11-25，三張圖複測）：VM 實際計算只要約 3 分鐘，其餘都是等待。`tools/.colab_calls.log` 實測：正常 `colab exec` 約 2.5–3 秒，但偶爾有一次永遠不回（完成訊息遺失），我們給的逾時（180／240／900 秒）就變成等待時間：run3 下載卡約 14 分鐘＋HF 移除 5 分鐘＋取得 L4 約 9 分鐘；run4 兩次 putdir 的 exec 各卡 3–4 分鐘，結果 tar 解壓失敗卻印 OK，渲染 0 支仍印 ALL_DONE，下載又卡 ≥13 分鐘，我手動關機（約 0.87 units 白花）。已修：`vm_sh` 預設逾時 45 秒＋逾時重試、putdir 驗證檔案數、`run` 在 jobs 為空／數量不符時失敗、stop 的 HF 移除限時。
- 新架構三張圖測試（T4、深度圖算一次、3 程序平行渲染、20MB 小包＋sha256、無 HF token；輸出 `depth_gpu480_test5/`）：成功，約 8.5 分鐘牆鐘、VM 約 6–8 分鐘，餘額 518.33 → 518.26（T4 約 1.24 units/小時）。階段：開機＋上傳 ≈1 分、環境準備（venv＋EGL，約 172 秒）≈3.2 分、深度圖＋渲染＋打包 0.8 分、下載 ≈1 分、關機 ≈2.4 分。35 次 colab 呼叫中 3 次逾時（55／130 秒，都被重試吸收，沒失敗）。首次試跑因我的下載函式簽名錯誤（修改沒套用）而掉檔，已修；待做：開機前本地 mock 預檢、成品已就緒但下載失敗時保留 VM 的 `--download-only` 救援、邊算邊拉。
- 防掉檔三項已實作並驗證（2026-11-25）：`tools/colab_preflight.py`（0 units、約 1 秒：語法＋真正的 VM 端驅動用假腳本跑＋真正的下載程式對假 VM，含逾時重試、竄改拒絕、重複呼叫不重複下載）、成品已就緒但下載失敗時保留 VM＋`--download-only -s NAME` 救援＋短保險絲（`colab_l4.py fuse`）、邊算邊拉（VM 每包 ≤20MB 即寫入 packs.txt，本機每 10 秒 `getpacks --partial`）。三張圖 T4 測試（`depth_gpu480_test7/`）成功：2 包分別下載驗證、共 3 支；VM 約 7 分鐘，餘額 518.16 → 518.10（0.06）；T4 前 2 次開機失敗（各約 75 秒，未計費），第 3 次成功。環境準備（venv＋EGL）約 3.5 分是 VM 時間最大的一段。

## Colab DepthFlow 工作紀錄（2026-11-26）
- 目前做法、遇到的問題、實測數字、待辦：`COLAB-DEPTHFLOW-NOTES.md`；新 session 提示詞：`NEXT-SESSION-PROMPT.md`。
- 狀態：流程（預檢、T4、邊算邊拉、救援、可驗證的 bg／wait）已實作並在三張圖上實測通過一次；`depthflow.sh fast`（縮短環境準備）尚未實測。使用者決定：授權不用糾結。餘額 517.92，目前沒有任何 VM 在跑。

