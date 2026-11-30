"""歌曲聽寫：faster-whisper large-v3-turbo，輸出每段與每字時間 JSON。
用 voice-splice 的 .venv 跑：transcribe.py song.mp3 lyrics.txt out.json"""
import json, subprocess, sys
import numpy as np
from faster_whisper import WhisperModel

song, lyrics, out = sys.argv[1:4]
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", song, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                     capture_output=True, check=True).stdout
a = np.frombuffer(raw, dtype="float32")
prompt = "以下是繁體中文歌詞：" + " ".join(l.strip() for l in open(lyrics, encoding="utf-8") if l.strip() and not l.startswith("["))
m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
segs, _ = m.transcribe(a, language="zh", word_timestamps=True, initial_prompt=prompt[:400], vad_filter=True)
res = [{"start": s.start, "end": s.end, "text": s.text.strip(),
        "words": [[w.start, w.end, w.word.strip()] for w in s.words]} for s in segs]
json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for s in res:
    print(f"{s['start']:7.2f} {s['end']:7.2f} {s['text']}")
