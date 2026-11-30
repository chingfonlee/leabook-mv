import json, hashlib
from pathlib import Path

root=Path(__file__).resolve().parents[2]
job=Path(__file__).resolve().parent
summary=json.loads((job/'summary.json').read_text(encoding='utf-8'))
assert summary['status']=='complete' and len(summary['books'])==6
assert not summary['protected_changed'] and not summary['existing_outputs_changed']
for book in summary['books']:
    base=root/'02-mv'/book['book']; check=Path(book['check_dir']); out=Path(book['output'])
    script=(base/'camera_script.json').read_bytes()
    with (check/'camera_script.rendered.json').open('xb') as handle: handle.write(script)
    files={str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob('*')) if p.is_file() and p.suffix in ('.mp4','.npy','.png')}
    manifest={'method':summary['method'],'book':book['book'],'input':'original page crop resized to height 480; not hires images','output_height':480,'shot_fps':60,'camera_script_sha256':hashlib.sha256(script).hexdigest(),'timeline_sha256':hashlib.sha256((base/'timeline.json').read_bytes()).hexdigest(),'profile':book['profile'],'output':str(out),'files_sha256':files,'visual_acceptance':'pending user review','validation':'validation.json'}
    with (check/'output_manifest.json').open('x',encoding='utf-8') as handle: json.dump(manifest,handle,ensure_ascii=False,indent=2)

review='''# 新運鏡 480p 抽格初看（2026-11-28）

已目視八個 THN 備案鏡頭的中間抽格：蹦蹦 S003/p11、S010/p16、S011/p09、S026/p09、S027/p11；如果 S001/p02；像魚 S009/p08；我愛的人 S012/p12。

在這八張中間抽格未見明顯大面積撕裂；僅為單格初看，不能證明整段運動、起訖幀或主觀運鏡效果均已通過。各鏡頭的 5%、50%、95% 三張 jpg 已存於各書 `preview/codex_check/batch_20261128/`，共 24 張。THN 的遮罩比例仍超過各書上限，維持「需目視確認」，不標記為使用者核可。

蹦蹦 c18 無 focus 仍為使用者原先的「暫定」。整本 MV 未合成，歌曲／歌詞尚未加入本批鏡頭。
'''
(job/'VISUAL-REVIEW.md').write_text(review,encoding='utf-8')
with (root/'CHOREO480-20261128.md').open('a',encoding='utf-8') as handle:
    handle.write('\n## 最終總驗證與留存\n\n六本技術驗證全部通過：201 張 float32 深度圖、201 支 480 高度／60fps 鏡頭、6 支比較牆。75 個 FIX、8 個 THN、0 個 !!。THN 共抽 24 張 jpg；完整動態與主觀運鏡仍待使用者審看。小楊桃沿用先前 34 鏡，其餘本次新渲染 167 鏡。\n\n所有受保護的 timeline 與 tools 雜湊均相同；本次開始前已存在的 depth_* 檔案，其大小與修改時間均未變。各書 `preview/codex_check/batch_20261128/` 留存 `camera_script.rendered.json`（本批實際劇本快照）、`output_manifest.json`（劇本／timeline／輸出 SHA-256）與 `validation.json`。抽格初看及其限制見 `adhoc_jobs/choreo480_20261128/VISUAL-REVIEW.md`。\n')
print('Recorded six script snapshots, six output manifests, and final verification summary.')
