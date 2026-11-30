import json, subprocess, sys
import numpy as np
from faster_whisper import WhisperModel
song, start, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
raw = subprocess.run(["ffmpeg","-v","error","-ss",str(start),"-i",song,"-ac","1","-ar","16000","-f","f32le","-"],capture_output=True,check=True).stdout
a = np.frombuffer(raw, dtype="float32")
m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
segs,_ = m.transcribe(a, language="zh", word_timestamps=True, initial_prompt="以下是繁體中文。", condition_on_previous_text=False, vad_filter=False)
res=[]
for s in segs:
    res.append({"start":s.start+start,"end":s.end+start,"text":s.text.strip(),"words":[[w.start+start,w.end+start,w.word.strip()] for w in s.words]})
    print(f"{s.start+start:7.2f} {s.end+start:7.2f} {s.text.strip()}")
json.dump(res,open(out,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
