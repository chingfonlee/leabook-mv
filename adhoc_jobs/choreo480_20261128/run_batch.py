import os, sys, json, time, subprocess, hashlib, traceback
from pathlib import Path
from collections import Counter
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
JOB = Path(__file__).resolve().parent
os.chdir(ROOT)
os.environ.update(PYTHONUTF8='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
BOOKS = [
    ('dear-xiao-yangtao', '親愛的小楊桃', 'small', 1.5),
    ('the-place-i-want-to-go-back-to-isnt-called-home', '我想回去的地方不叫家', 'large', 3.0),
    ('bouncing-jumping-me', '蹦蹦跳跳的我', 'small', 1.5),
    ('if-normals-story', '如果', 'small', 1.2),
    ('leap-like-a-fish', '像魚一樣跳躍', 'large', 1.5),
    ('the-people-i-love-the-songs-i-love', '我愛的人我愛的歌', 'small', 1.2),
]
SUMMARY = {'status': 'running', 'method': '新敘事運鏡：歌詞情緒＋歌曲段落＋同頁出現次數；15 種運鏡候選', 'height': 480, 'fps': 60, 'books': []}

def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def status(book, stage):
    dump(JOB/'status.json', {'book': book, 'stage': stage, 'completed_books': len(SUMMARY['books']), 'updated': time.strftime('%Y-%m-%d %H:%M:%S')})
    print(book, stage, flush=True)

def stage(book, check, name, args):
    status(book, name)
    cmd = [sys.executable, '-X', 'utf8', str(JOB/'run_stage.py')] + args
    env = dict(os.environ, CHOREO_CHILD_LOG=str(check/f'{name}_children.log'))
    started = time.perf_counter()
    with (check/f'{name}.log').open('x', encoding='utf-8') as log:
        log.write('COMMAND: '+repr(cmd)+'\n'); log.flush()
        result = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, env=env)
    duration = time.perf_counter()-started
    if result.returncode:
        raise RuntimeError(f'{book} {name} failed ({result.returncode}); see {check/name}.log')
    return {'command': args, 'seconds': round(duration, 2)}

def validate(book, title, out, check, actions):
    doc = json.loads((ROOT/'02-mv'/book/'camera_script.json').read_text(encoding='utf-8'))
    T = json.loads((ROOT/'02-mv'/book/'timeline.json').read_text(encoding='utf-8'))
    model = T['camera_profile']['depth_model']
    depth = out/'_work'/('depth_large' if model=='large' else 'depth')
    expected = {f"shot_{s['index']:02d}" for s in doc['shots']}
    assert {p.stem for p in depth.glob('*.npy')} == expected, 'Depth file set mismatch'
    assert {p.stem for p in out.glob('shot_*.mp4')} == expected, 'Video file set mismatch'
    rows=[]; flags={'FIX': [], 'THN': [], '!!': []}; warnings=[]; frames=[]
    for shot in doc['shots']:
        stem=f"shot_{shot['index']:02d}"
        a=np.load(depth/f'{stem}.npy', allow_pickle=False)
        assert a.ndim==2 and a.dtype==np.float32 and np.isfinite(a).all() and a.min()>=0 and a.max()<=1, f'{stem}: invalid depth'
        with Image.open(out/'_work/shots'/f'{stem}.png') as im:
            w,h=im.size
        assert h==480
        sw,sh=518/w,518/h
        scale=sw if abs(1-sw)<abs(1-sh) else sh
        want=(round(h*scale/14)*14,round(w*scale/14)*14)
        assert a.shape==want, f'{stem}: depth dimensions {a.shape} != processor {want}'
        if not 504<=min(a.shape)<=518:
            warnings.append(f'{stem}: depth {list(a.shape)} matches cached processor, outside prompt short-side 504–518')
        p=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,r_frame_rate,nb_frames,duration:format=duration','-of','json',str(out/f'{stem}.mp4')],capture_output=True,text=True,check=True)
        v=json.loads(p.stdout); s=v['streams'][0]
        duration=float(s.get('duration',v['format']['duration']))
        assert s['height']==480 and s['r_frame_rate']=='60/1', f'{stem}: size/fps mismatch'
        assert abs(duration-shot['duration']) <= 1/60+0.002, f'{stem}: duration mismatch'
        hist=shot['stretch']['steps']; last=hist[-1]
        if last['green_pct']>shot['stretch']['max_green']:
            flag='THN' if last.get('accepted')=='thin-structure fallback' else '!!'
        else:
            flag='FIX' if len(hist)>1 else 'OK'
        if flag!='OK': flags[flag].append({'shot_id':shot['shot_id'],'page_id':shot['page_id'],'first_pct':hist[0]['green_pct'],'last_pct':last['green_pct']})
        if flag in ('THN','!!'):
            for n,fraction in enumerate((0.05,0.5,0.95),1):
                jpg=check/f"{shot['shot_id']}_{shot['page_id']}_{n}.jpg"
                subprocess.run(['ffmpeg','-n','-v','error','-ss',str(duration*fraction),'-i',str(out/f'{stem}.mp4'),'-frames:v','1','-q:v','2',str(jpg)],check=True,capture_output=True)
                frames.append(str(jpg))
        rows.append({'shot_id':shot['shot_id'],'page_id':shot['page_id'],'move':shot['camera']['move'],'depth_shape':list(a.shape),'depth_range':[float(a.min()),float(a.max())],'video':s,'expected_duration':shot['duration'],'flag':flag})
    grid=subprocess.run(['ffprobe','-v','error','-show_entries','stream=width,height,r_frame_rate:format=duration','-of','json',str(out/'grid.mp4')],capture_output=True,text=True,check=True)
    result={'book':book,'title':title,'technical_validation':'passed','visual_acceptance':'pending user review','method':SUMMARY['method'],'profile':T['camera_profile'],'actions':actions,'shot_count':len(rows),'npy_count':len(list(depth.glob('*.npy'))),'shot_mp4_count':len(list(out.glob('shot_*.mp4'))),'grid':json.loads(grid.stdout),'depth_shapes':sorted({tuple(r['depth_shape']) for r in rows}),'flags':flags,'move_counts':dict(Counter(s['camera']['move'] for s in doc['shots'])),'warnings':warnings,'frames':frames,'output':str(out),'check_dir':str(check),'shots':rows}
    if book=='bouncing-jumping-me': result['provisional_note']='c18 缺少 focus，沿用使用者「暫定」設定，尚未視為視覺核可。'
    dump(check/'validation.json',result)
    return result

def write_report():
    lines=['# 六本書：新敘事運鏡 480p 製作紀錄（2026-11-28）','',f"狀態：{SUMMARY['status']}",'','本批使用 `leabook-camera-style` skill 作業規範及 `CAMERA-NARRATIVE.md`。新運鏡依歌詞情緒、歌曲段落與同頁出現次數選擇 15 種運鏡；不同於舊版交替方向的 Drift。使用原始頁圖裁切後的 480 高度小圖、60fps、SSAA 1.5，逐本在本機 RTX 3050 Laptop 4GB 執行。','', 'small／large 與破圖上限沿用各書 camera_profile；模型離線使用快取。未修改 timeline、profile 或 tools；未使用 Colab，未合成整本 MV。小楊桃 1080 三鏡測試另存，不屬本批。','', '技術驗證只確認資料與媒體規格；THN／!! 抽格與整體運鏡仍須人工確認。深度圖為模型原生輸出，本機處理器會保持比例並取 14 倍數，短邊不保證 504–518；逐張比對實際處理器尺寸公式。','', '| 書名 | 鏡頭／npy／mp4 | 模型／上限 | FIX／THN／!! | 輸出 |','|---|---|---|---|---|']
    for b in SUMMARY['books']:
        f=b['flags']; p=b['profile']
        lines.append(f"| {b['title']} | {b['shot_count']}／{b['npy_count']}／{b['shot_mp4_count']} | {p['depth_model']}／{p['stretch_max']}% | {len(f['FIX'])}／{len(f['THN'])}／{len(f['!!'])} | `02-mv/{b['book']}/{Path(b['output']).name}/` |")
    for b in SUMMARY['books']:
        lines += ['',f"## {b['title']}",'',f"技術檢查：通過；深度尺寸（高×寬）：{b['depth_shapes']}。",f"驗證與抽格：`02-mv/{b['book']}/preview/codex_check/batch_20261128/`。"]
        for a in b['actions']:
            lines.append(f"- `{ ' '.join(a['command']) }`：{a['seconds']} 秒。" if 'command' in a else f"- {a['note']}")
        for flag,shots in b['flags'].items():
            lines.append(f"- {flag}："+('、'.join(f"{s['shot_id']}({s['page_id']}) {s['first_pct']}→{s['last_pct']}%" for s in shots) or '無'))
        if b.get('provisional_note'): lines += ['',b['provisional_note']]
    if SUMMARY.get('error'): lines += ['', '## 中止原因','',SUMMARY['error']]
    (ROOT/'CHOREO480-20261128.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    protected_files=list((ROOT/'02-mv').glob('*/timeline*.json'))+list((ROOT/'tools').rglob('*.py'))
    protected={str(p.relative_to(ROOT)):digest(p) for p in protected_files}
    existing={str(p.relative_to(ROOT)):[p.stat().st_size,p.stat().st_mtime_ns] for book,_,_,_ in BOOKS for d in (ROOT/'02-mv'/book).glob('depth_*') if d.is_dir() for p in d.rglob('*') if p.is_file()}
    dump(JOB/'protected_before.json',protected); dump(JOB/'existing_outputs_before.json',existing)
    write_report()
    try:
        for book,title,model,maximum in BOOKS:
            status(book,'preflight')
            base=ROOT/'02-mv'/book; sp=base/'camera_script.json'; before=base/'camera_script.before_stretch.json'
            check=base/'preview/codex_check/batch_20261128'; check.mkdir(parents=True,exist_ok=False)
            T=json.loads((base/'timeline.json').read_text(encoding='utf-8')); prof=T['camera_profile']
            assert prof['depth_model']==model and prof['stretch_max']==maximum and prof['depth_method']=='depthflow'
            actions=[]
            if not sp.exists():
                actions.append(stage(book,check,'planner',['tools/camera_planner.py',f'02-mv/{book}/timeline.json','--seed','7']))
            else:
                actions.append({'note':'沿用既有 camera_script.json，未重跑規劃器。'})
            if not before.exists():
                actions.append(stage(book,check,'stretch',['tools/camera_stretch_check.py',f'02-mv/{book}/camera_script.json','--apply']))
            else:
                actions.append({'note':'沿用已套用的破圖檢查，未重跑。'})
            out=base/'depth_choreo480'
            if out.exists():
                if book!='dear-xiao-yangtao': raise RuntimeError(f'Existing output encountered; refusing overwrite: {out}')
                old=json.loads((base/'preview/codex_check/protected_before.json').read_text(encoding='utf-8'))
                assert old[str(sp.relative_to(ROOT))]==digest(sp), 'Existing render script hash mismatch'
                actions.append({'note':'沿用本次對話先前已完成的小楊桃 34 鏡；未覆蓋任何既有深度圖或影片。原渲染 248.05 秒。'})
            else:
                actions.append(stage(book,check,'render',['tools/camera_render_local.py',f'02-mv/{book}/camera_script.json','--height','480','--fps','60']))
            status(book,'validate')
            result=validate(book,title,out,check,actions)
            SUMMARY['books'].append(result)
            dump(JOB/'summary.json',SUMMARY); write_report()
            status(book,'done')
        SUMMARY['status']='complete'
    except BaseException:
        SUMMARY['status']='stopped'; SUMMARY['error']=traceback.format_exc()
        print(SUMMARY['error'],flush=True)
    finally:
        changed=[p for p,h in protected.items() if digest(ROOT/p)!=h]
        changed_existing=[p for p,stat in existing.items() if not (ROOT/p).exists() or [(ROOT/p).stat().st_size,(ROOT/p).stat().st_mtime_ns]!=stat]
        SUMMARY['protected_changed']=changed; SUMMARY['existing_outputs_changed']=changed_existing
        if changed or changed_existing: SUMMARY['status']='stopped'; SUMMARY['error']='Protected or preexisting files changed'
        dump(JOB/'summary.json',SUMMARY); write_report()
        status('all',SUMMARY['status'])
    if SUMMARY['status']!='complete': raise SystemExit(1)

if __name__=='__main__': main()
