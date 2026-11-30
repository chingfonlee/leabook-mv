"""Camera Planner: timeline.json (+ lyrics) -> camera_script.json, one narrative-driven 2.5D camera move per shot.

  python -X utf8 tools/camera_planner.py 02-mv/<book>/timeline.json [--seed 7] [--beam 8] [--bpm 90] [--depth-dir DIR] [--out PATH]

Per shot it works out: song section (intro / verse / build / chorus / bridge / breathe / outro, from lyric timing and repeated
lines), emotion (keyword lexicon over the lyrics sung during the shot, else the section's default), how many times the page was
already shown (Shot Memory), and image constraints (aspect -> pan axis; optional depth maps -> how far parallax may go).
Then every candidate move is scored (emotion fit, energy vs section target, continuity with the previous shot, variety, image
fit) plus a small seeded jitter, and a beam search picks the best sequence for the whole film. Same seed -> same script.

Manual override in timeline.json: "camera_notes": {"5": {"emotion": "longing", "move": "focus_shift", "intensity": 0.4}}.
The vocabulary and the reasoning behind every table here are written up in CAMERA-NARRATIVE.md.
"""
import argparse, json, math, random, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "colab_setup"))
import camera_moves as cm  # noqa: E402

# ------------------------------------------------------------------ emotion grammar
# valence -1..1, arousal 0..1; moves = candidate weights; fx = grade; easing = the "hand feel" of this emotion.
EMOTIONS = {
    "tender":   {"zh": "溫柔", "v": 0.6, "a": 0.25, "easing": "smootherstep",
                 "moves": {"push_in": 1.0, "micro_orbit": 0.8, "breathing": 0.6, "float": 0.5, "drift": 0.4},
                 "fx": {"vignette": 0.1, "saturation": 104},
                 "kw": "溫柔 輕輕 慢慢 抱 擁抱 陪 陪伴 心 肩膀 牽 摸 親 寶貝 愛"},
    "joy":      {"zh": "歡快", "v": 0.9, "a": 0.7, "easing": "ease_out",
                 "moves": {"drift": 1.0, "diagonal_push": 0.9, "heartbeat": 0.7, "rise": 0.6, "micro_orbit": 0.5},
                 "fx": {"saturation": 110},
                 "kw": "笑 跑 跳 追 玩 唱 歌 快樂 開心 太陽 甜 糖 草莓 亮亮 飛機 蹦 彈"},
    "longing":  {"zh": "思念", "v": -0.1, "a": 0.3, "easing": "smootherstep",
                 "moves": {"focus_shift": 1.0, "depth_reveal": 0.9, "push_in": 0.7, "pull_out": 0.6, "float": 0.4},
                 "fx": {"vignette": 0.15, "saturation": 90, "sepia": 10, "depth_fade_in": True},
                 "kw": "想念 思念 想起 回憶 照片 那一天 遠 遠遠 隔著 螢幕 回到 以前 曾經 記得 摺"},
    "lonely":   {"zh": "孤單", "v": -0.6, "a": 0.2, "easing": "smootherstep",
                 "moves": {"pull_out": 1.0, "sink": 0.7, "hold": 0.6, "drift": 0.3},
                 "fx": {"vignette": 0.22, "saturation": 80, "brightness": 95},
                 "kw": "一個人 孤單 缺席 沒有 不在 離開 空 安靜 等 等待 只能"},
    "sad":      {"zh": "難過", "v": -0.8, "a": 0.35, "easing": "smootherstep",
                 "moves": {"sink": 1.0, "hold": 0.8, "pull_out": 0.6, "push_in": 0.3},
                 "fx": {"vignette": 0.2, "saturation": 85},
                 "kw": "眼淚 哭 難過 傷心 原諒 對不起 痛 失去 害怕的"},
    "fear":     {"zh": "不安", "v": -0.7, "a": 0.75, "easing": "ease_in",
                 "moves": {"tremble": 1.0, "dolly_zoom": 0.6, "push_in": 0.5},
                 "fx": {"vignette": 0.2, "saturation": 90},
                 "kw": "害怕 怕 黑 恐懼 擔心 緊張 迷路 不安"},
    "hope":     {"zh": "希望", "v": 0.8, "a": 0.5, "easing": "smootherstep",
                 "moves": {"rise": 1.0, "pull_out": 0.6, "diagonal_push": 0.6, "depth_reveal": 0.5},
                 "fx": {"saturation": 106, "brightness": 103},
                 "kw": "長大 希望 明天 未來 光 星星 天空 夢 飛 勇敢 世界 永遠"},
    "courage":  {"zh": "勇敢", "v": 0.6, "a": 0.65, "easing": "ease_out",
                 "moves": {"diagonal_push": 1.0, "rise": 0.8, "push_in": 0.6},
                 "fx": {"saturation": 106},
                 "kw": "勇敢 不怕 不害怕 加油 一步一步 前進 出發 試 練習 回答"},
    "wonder":   {"zh": "驚奇", "v": 0.7, "a": 0.6, "easing": "sine",
                 "moves": {"dolly_zoom": 0.8, "depth_reveal": 1.0, "micro_orbit": 0.8, "rise": 0.5},
                 "fx": {"saturation": 108},
                 "kw": "哇 神奇 魔法 驚喜 好大 第一次 發現 原來 禮物 蠟燭 生日"},
    "calm":     {"zh": "平靜", "v": 0.3, "a": 0.1, "easing": "sine",
                 "moves": {"breathing": 1.0, "drift": 0.7, "float": 0.6, "hold": 0.4},
                 "fx": {"vignette": 0.06},
                 "kw": "風 雲 海 安靜 睡 晚安 午後 慢 散步 家"},
    "resolve":  {"zh": "收束", "v": 0.4, "a": 0.1, "easing": "smootherstep",
                 "moves": {"pull_out": 1.0, "hold": 0.7, "breathing": 0.5},
                 "fx": {"vignette": 0.12},
                 "kw": ""},
}

# section -> narrative role, target energy, default emotion, extra move weights
SECTIONS = {
    "intro":   {"zh": "前奏／建立", "role": "establish", "energy": 0.25, "emotion": "calm",
                "bias": {"depth_reveal": 0.6, "pull_out": 0.4, "drift": 0.3}},
    "verse":   {"zh": "主歌／敘述", "role": "develop", "energy": 0.35, "emotion": "tender", "bias": {"drift": 0.3}},
    "build":   {"zh": "導歌／累積", "role": "build", "energy": 0.5, "emotion": "tender",
                "bias": {"push_in": 0.5, "diagonal_push": 0.3}},
    "chorus":  {"zh": "副歌／強調", "role": "emphasis", "energy": 0.7, "emotion": "joy",
                "bias": {"diagonal_push": 0.4, "micro_orbit": 0.4, "heartbeat": 0.3, "rise": 0.3}},
    "bridge":  {"zh": "橋段／轉折", "role": "turn", "energy": 0.45, "emotion": "longing",
                "bias": {"focus_shift": 0.5, "dolly_zoom": 0.4, "depth_reveal": 0.3}},
    "breathe": {"zh": "間奏／留白", "role": "breathe", "energy": 0.2, "emotion": "calm",
                "bias": {"breathing": 0.6, "float": 0.5}},
    "outro":   {"zh": "尾聲／收束", "role": "resolve", "energy": 0.15, "emotion": "resolve",
                "bias": {"pull_out": 0.6, "hold": 0.4}},
}

# Shot Memory: what the n-th appearance of the same page should feel like
OCCURRENCE = {1: ({"push_in": 0.4, "depth_reveal": 0.4}, "第一次出現：建立印象"),
              2: ({"drift": 0.4, "micro_orbit": 0.3, "focus_shift": 0.2}, "第二次出現：換個角度看見新細節"),
              3: ({"diagonal_push": 0.4, "heartbeat": 0.3, "rise": 0.2}, "第三次出現：強調這一頁"),
              4: ({"pull_out": 0.5, "hold": 0.3}, "再次出現：回顧與告別")}

W = {"emotion": 0.30, "energy": 0.20, "continuity": 0.25, "variety": 0.15, "image": 0.10}


def norm(s):
    return re.sub(r"[\s　，。、！？「」『』,.!?~～]", "", s)


# ------------------------------------------------------------------ story analysis
def analyse(T, xfade, bpm):
    lyrics = [(float(a), float(b), txt) for a, b, txt in T.get("lyrics", [])]
    count = {}
    for _, _, txt in lyrics:
        count[norm(txt)] = count.get(norm(txt), 0) + 1
    chorus_lines = {k for k, n in count.items() if n >= 2 and len(k) >= 3}
    first_lyric = lyrics[0][0] if lyrics else 0.0
    last_lyric = lyrics[-1][1] if lyrics else float(T["end"])
    first_chorus = next((a for a, b, t in lyrics if norm(t) in chorus_lines), None)
    last_chorus = max((a for a, b, t in lyrics if norm(t) in chorus_lines), default=None)
    END = float(T["end"])
    shots, seen = [], {}
    notes = {int(k): v for k, v in (T.get("camera_notes") or {}).items()}
    for i, (start, key) in enumerate(T["shots"]):
        start = float(start)
        end = float(T["shots"][i + 1][0]) if i + 1 < len(T["shots"]) else END
        lines = [(a, b, t) for a, b, t in lyrics if b > start + 0.3 and a < end - 0.3]
        sung = sum(min(b, end) - max(a, start) for a, b, t in lines)
        chorus_t = sum(min(b, end) - max(a, start) for a, b, t in lines if norm(t) in chorus_lines)
        if end <= first_lyric + 0.5:
            sec = "intro"
        elif start >= last_lyric - 0.5 or i == len(T["shots"]) - 1:
            sec = "outro"
        elif sung < 0.25 * (end - start):
            sec = "breathe"
        elif chorus_t >= 0.5 * sung:
            sec = "chorus"
        elif first_chorus is not None and last_chorus is not None and first_chorus < start < last_chorus \
                and not any(norm(t) in chorus_lines for _, _, t in lines):
            sec = "bridge"
        else:
            sec = "verse"
        text = " ".join(t for _, _, t in lines)
        seen[key] = seen.get(key, 0) + 1
        shots.append({"i": i, "key": key, "start": start, "end": end, "dur": end - start + xfade, "section": sec,
                      "lyrics": text, "occurrence": seen[key], "note": notes.get(i, {})})
    # a verse shot right before a chorus shot = build (pre-chorus)
    for a, b in zip(shots, shots[1:]):
        if a["section"] == "verse" and b["section"] == "chorus":
            a["section"] = "build"
    # bridge = unique lines between choruses that are not part of the first verse block: keep only if surrounded by choruses
    for s in shots:
        if s["section"] == "bridge":
            prev = [x["section"] for x in shots[:s["i"]]]
            if "chorus" not in prev:
                s["section"] = "verse"
    # emotion: lexicon hits in the shot's lyrics, ties -> section default
    for s in shots:
        hits = {}
        for name, e in EMOTIONS.items():
            for w in e["kw"].split():
                for m in re.finditer(re.escape(w), s["lyrics"]):
                    negated = m.start() > 0 and s["lyrics"][m.start() - 1] in "不沒別免"
                    if negated and EMOTIONS[name]["v"] < 0:          # 「不害怕」 is courage, not fear
                        hits["courage"] = hits.get("courage", 0) + len(w) + 1
                    elif not negated:
                        hits[name] = hits.get(name, 0) + len(w)    # longer keyword = more specific
        default = SECTIONS[s["section"]]["emotion"]
        if s["section"] in ("outro", "intro"):
            emo = default if not hits or s["section"] == "outro" else max(hits, key=hits.get)
        else:
            emo = max(hits, key=hits.get) if hits else default
        if s["note"].get("emotion"):
            emo = s["note"]["emotion"]
        s["emotion"], s["emotion_hits"] = emo, hits
    return shots


def image_info(T, key, depth_dir, i):
    x0, y0, x1, y1 = T["crops"].get(key, (0, 0, 16, 9)) if "crops" in T else (0, 0, 16, 9)
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    info = {"vertical": w / h <= 16 / 9, "aspect": w / h, "depth_spread": None, "edge": None}
    focus = (T.get("focus") or {}).get(key)
    info["anchor"] = (0.0, round((0.5 - focus) * 1.2, 2)) if focus is not None else (0.0, 0.0)
    if depth_dir:
        f = Path(depth_dir) / f"shot_{i:02d}.npy"
        if f.exists():
            import numpy as np
            d = np.load(f).astype("float32")
            d = (d - d.min()) / (d.max() - d.min() + 1e-6)
            gy, gx = np.gradient(d)
            info["depth_spread"] = float(np.percentile(d, 90) - np.percentile(d, 10))
            info["edge"] = float(np.percentile(np.hypot(gx, gy), 99) * max(d.shape))   # steep-step score
    return info


# ------------------------------------------------------------------ candidates & scoring
def candidates(s, img, bpm):
    emo, sec = EMOTIONS[s["emotion"]], SECTIONS[s["section"]]
    occ_bias, _ = OCCURRENCE[min(s["occurrence"], 4)]
    weights = {}
    for src, k in ((emo["moves"], 1.0), (sec["bias"], 0.6), (occ_bias if s["occurrence"] > 1 else {}, 0.8)):
        for m, w in src.items():
            weights[m] = weights.get(m, 0) + k * w
    if s["note"].get("move"):
        weights = {s["note"]["move"]: 5.0}
    axis = [(0.0, 1.0), (0.0, -1.0)] if img["vertical"] else [(1.0, 0.0), (-1.0, 0.0)]
    diag = [(0.8, 0.6), (-0.8, 0.6), (0.8, -0.6), (-0.8, -0.6)]
    target = sec["energy"] * (0.7 + 0.6 * emo["a"])
    parallax_cap = 0.26
    if img["depth_spread"] is not None:
        parallax_cap = 0.14 + 0.18 * min(1.0, img["depth_spread"] / 0.6)
    out = []
    for m, w in weights.items():
        dirs = {"drift": axis, "focus_shift": axis, "diagonal_push": diag, "micro_orbit": [(1, 0), (-1, 0)],
                "depth_reveal": axis}.get(m, [(1.0, 0.0)])
        for d in dirs:
            for inten in (0.35, 0.6, 0.85):
                spec = {"move": m, "intensity": inten, "dir": list(d), "anchor": list(img["anchor"]),
                        "parallax": round(min(parallax_cap, 0.12 + 0.12 * emo["a"] + 0.06 * inten), 3),
                        "easing": emo["easing"] if m not in ("breathing", "float", "tremble", "heartbeat") else "linear",
                        "fx": dict(emo["fx"])}
                if m == "heartbeat":
                    spec["bpm"] = bpm
                if s["note"].get("intensity") is not None:
                    spec["intensity"] = s["note"]["intensity"]
                out.append((spec, w, target))
    return out


def hard_ok(spec, s, img, hist):
    m = spec["move"]
    if s["note"].get("move"):
        return True
    if s["section"] == "outro" and cm.META[m]["family"] not in ("out", "still"):
        return False
    if m == "dolly_zoom" and sum(1 for h in hist if h["move"] == "dolly_zoom") >= 2:
        return False
    if img["edge"] is not None and img["edge"] > 6.0 and cm.META[m]["risk"] >= 0.7:
        return False                                     # steep depth cliffs tear under orbit / warp
    if s["note"].get("text") and cm.META[m]["energy"] > 0.3:
        return False
    if s["dur"] < 4.0 and m in ("dolly_zoom", "micro_orbit", "focus_shift"):
        return False                                     # needs time to read
    return True


def score(spec, w, target, s, img, hist, page_hist, rng):
    parts, why = {}, []
    parts["emotion"] = min(1.0, w / 1.2)
    e = cm.energy(spec)
    parts["energy"] = 1.0 - min(1.0, abs(e - target) / 0.5)
    cont = 0.6
    if hist:
        p = hist[-1]
        v0, v1 = cm.screen_vec(p), cm.screen_vec(spec)
        dot = v0[0] * v1[0] + v0[1] * v1[1]
        same_sec = p["_section"] == s["section"]
        if same_sec and dot > 0.5:
            cont += 0.35; why.append("延續上一鏡的移動方向")
        elif dot < -0.5 and same_sec and s["section"] != "bridge":
            cont -= 0.45
        elif dot < -0.5 and not same_sec:
            cont += 0.1; why.append("進入新段落，方向重新建立")
        pe = cm.energy(p)
        if pe > 0.55 and e > 0.55:
            cont -= 0.35
        if pe > 0.55 and e < 0.3:
            cont += 0.2; why.append("大動作之後先讓畫面靜一下")
    parts["continuity"] = max(0.0, min(1.0, cont))
    var = 1.0
    if hist and hist[-1]["move"] == spec["move"]:
        var -= 0.6
    if hist and cm.META[hist[-1]["move"]]["family"] == cm.META[spec["move"]]["family"]:
        var -= 0.2
    if len(hist) > 1 and hist[-2]["move"] == spec["move"]:
        var -= 0.2
    if spec["move"] in page_hist:
        var -= 0.7
    recent = [h["move"] for h in hist[-5:]]
    var -= 0.12 * max(0, recent.count(spec["move"]) - 1)      # no move should dominate a stretch of the film
    parts["variety"] = max(0.0, var)
    ax = cm.META[spec["move"]]["axis"]
    imgfit = 0.7
    if ax == "y" and img["vertical"] or ax == "z":
        imgfit = 1.0
    elif ax == "y" and not img["vertical"]:
        imgfit = 0.3
    parts["image"] = imgfit
    total = sum(W[k] * parts[k] for k in W) + rng.uniform(0, 0.04)
    return total, parts, why


def plan(shots, T, a):
    rng = random.Random(a.seed)
    imgs = [image_info(T, s["key"], a.depth_dir, s["i"]) for s in shots]
    beams = [(0.0, [], {})]          # (score, [chosen specs], {page: [moves]})
    for s, img in zip(shots, imgs):
        cand = candidates(s, img, a.bpm)
        nxt = []
        for tot, hist, mem in beams:
            ph = mem.get(s["key"], [])
            for spec, w, target in cand:
                if not hard_ok(spec, s, img, hist):
                    continue
                sc, parts, why = score(spec, w, target, s, img, hist, ph, rng)
                ch = dict(spec, _section=s["section"], _score=round(sc, 3), _parts={k: round(v, 2) for k, v in parts.items()},
                          _why=why, _target=round(target, 2))
                m2 = dict(mem); m2[s["key"]] = ph + [spec["move"]]
                nxt.append((tot + sc, hist + [ch], m2))
        if not nxt:                     # every candidate vetoed: fall back to a breathing hold
            nxt = [(tot, hist + [{"move": "breathing", "intensity": 0.4, "parallax": 0.12, "easing": "linear", "fx": {},
                                  "_section": s["section"], "_score": 0, "_parts": {}, "_why": ["全部候選被淘汰，退回呼吸"],
                                  "_target": 0}], mem) for tot, hist, mem in beams]
        nxt.sort(key=lambda x: -x[0])
        beams, keep = [], set()
        for b in nxt:                   # diversity: one beam per (last move, dir) signature
            sig = (b[1][-1]["move"], tuple(b[1][-1].get("dir", ())), b[1][-1]["intensity"])
            if sig in keep:
                continue
            keep.add(sig); beams.append(b)
            if len(beams) >= a.beam:
                break
    return beams[0][1], imgs


def explain(s, spec):
    emo, sec = EMOTIONS[s["emotion"]], SECTIONS[s["section"]]
    bits = [f"{sec['zh']}", f"情緒「{emo['zh']}」"]
    kws = [w for w in EMOTIONS[s["emotion"]]["kw"].split() if w in s["lyrics"]]
    if kws:
        bits.append("歌詞關鍵：" + "、".join(kws)[:24])
    if s["occurrence"] > 1:
        bits.append(OCCURRENCE[min(s["occurrence"], 4)][1])
    if s["note"]:
        bits.append("手動指定")
    bits += spec.get("_why", [])
    return "；".join(bits)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("timeline")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--beam", type=int, default=8)
    ap.add_argument("--bpm", type=float, default=None,
                    help="default: <book>/beats.json bpm (tools/beat_grid.py, 2026-11-30) when present, else 90")
    ap.add_argument("--xfade", type=float, default=1.6, help="same as depth_clips / colab_depthflow_book")
    ap.add_argument("--depth-dir", default=None, help="folder of shot_XX.npy depth maps (optional, tightens parallax limits)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    T = json.load(open(a.timeline, encoding="utf-8"))
    if a.bpm is None:
        bj = Path(a.timeline).parent / "beats.json"
        if bj.exists():
            a.bpm = float(json.load(open(bj, encoding="utf-8"))["bpm"]); print(f"bpm {a.bpm} from {bj}")
        else:
            a.bpm = 90.0; print("bpm 90 (default; no beats.json)")
    shots = analyse(T, a.xfade, a.bpm)
    chosen, imgs = plan(shots, T, a)
    rows = []
    for s, spec, img in zip(shots, chosen, imgs):
        cam = {k: v for k, v in spec.items() if not k.startswith("_")}
        rows.append({"shot_id": f"S{s['i']:03d}", "index": s["i"], "page_id": s["key"], "occurrence": s["occurrence"],
                     "start": s["start"], "duration": round(s["dur"], 3), "section": s["section"],
                     "narrative_role": SECTIONS[s["section"]]["role"], "emotion": s["emotion"],
                     "lyrics": s["lyrics"], "camera": cam, "energy": round(cm.energy(cam), 3),
                     "target_energy": spec["_target"], "score": spec["_score"], "score_parts": spec["_parts"],
                     "reason": explain(s, spec)})
    out = Path(a.out) if a.out else Path(a.timeline).parent / "camera_script.json"
    doc = {"_about": "tools/camera_planner.py output; edit 'camera' freely, render with camera_render_local.py or "
                     "colab_depthflow_book.py --camera. Vocabulary: CAMERA-NARRATIVE.md",
           "timeline": str(a.timeline), "seed": a.seed, "bpm": a.bpm, "shots": rows}
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        c = r["camera"]
        print(f"{r['shot_id']} {r['page_id']:<5} x{r['occurrence']} {r['section']:<7} {r['emotion']:<8} -> "
              f"{c['move']:<13} i={c['intensity']:.2f} par={c['parallax']:.2f} {c['easing']:<12} E={r['energy']:.2f}/{r['target_energy']:.2f}"
              f"  {r['reason']}")
    print("wrote", out)


if __name__ == "__main__":
    main()
