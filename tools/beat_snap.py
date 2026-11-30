"""Beat + transition test (2026-11-30, user approved): snap shot changes to the song's beats (bars when close) and give each
change its own crossfade length. Default: writes a NEW timeline (<book>/timeline_beat.json), timeline.json untouched.
New books (adopted 2026-11-30): --in-place in S3 before G1 rewrites timeline.json (backup timeline.json.pre-beat);
refused for the six finished books, after G1, or when already snapped.

  python -X utf8 tools/beat_snap.py 02-mv/<book>/timeline.json 02-mv/<book>/beats.json [--out PATH | --in-place]
        [--snap 0.5] [--chorus-xfade 0.8] [--xfade 1.6] [--min-shot 1.5]

beats.json comes from tools/beat_grid.py (copied from cinecode, MIT). Rules:
- shot 0 never moves; every other shot start moves to a bar line within --snap s, else (--grid beat, default) to the
  nearest beat (or the beat before, within --beat-back s); the target must
  not be later than the start of the lyric line that shot carries (+0.05 s), and keeps every shot >= --min-shot long.
- crossfade per change ("shot_xfade", one value per change, read by render_mv.py): --chorus-xfade when the incoming
  shot is a chorus shot (camera_planner.analyse sections: lines that repeat), else --xfade. Lyrics are not moved.
Prints one row per change: old -> new start, the move in seconds, section, crossfade.
"""
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import camera_planner as cp                     # analyse(): the planner's own section rules

ap = argparse.ArgumentParser()
ap.add_argument("timeline")
ap.add_argument("beats")
ap.add_argument("--out", default=None)
ap.add_argument("--snap", type=float, default=0.5)
ap.add_argument("--chorus-xfade", type=float, default=0.8)
ap.add_argument("--xfade", type=float, default=1.6)
ap.add_argument("--min-shot", type=float, default=1.5)
ap.add_argument("--grid", choices=["beat", "bar"], default="beat",
                help="beat (2026-11-30 user choice): a bar within --snap, else the nearest beat; bar: bars only")
ap.add_argument("--beat-back", type=float, default=0.6, help="max move back to the previous beat when the nearest beat is after the lyric")
ap.add_argument("--in-place", action="store_true",
                help="new books (S3, before G1): rewrite the timeline itself; the original is kept as <timeline>.pre-beat")
a = ap.parse_args()

tlp = Path(a.timeline)
T = json.load(open(tlp, encoding="utf-8"))
B = json.load(open(a.beats, encoding="utf-8"))
if a.in_place:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "pipeline"))
    import config
    book = tlp.parent.name
    if book in config.LEGACY_S5_BOOKS:
        sys.exit(f"refusing --in-place on finished book {book} (LEGACY_S5_BOOKS); use --out for a test copy")
    if a.out:
        sys.exit("--in-place and --out are exclusive")
    if "shot_xfade" in T:
        sys.exit(f"{tlp} already has shot_xfade (already beat-snapped); restore {tlp.name}.pre-beat to redo")
    bak = tlp.with_name(tlp.name + ".pre-beat")
    if bak.exists():
        sys.exit(f"refusing: backup {bak} already exists")
    st = tlp.parent / "status.json"
    if st.exists():
        g1 = (json.load(open(st, encoding="utf-8")).get("stages", {}).get("G1") or {})
        if g1.get("state") == "done" or g1.get("approved"):
            sys.exit("refusing: G1 already approved; beat-snap belongs before G1 (reopen G1 first if the user wants it)")
    out = tlp
else:
    out = Path(a.out) if a.out else tlp.with_name("timeline_beat.json")
    if out.exists():
        sys.exit(f"refusing to overwrite {out}")
bars = B["bars"]
beats = []
_t = B["first_beat"]
while _t < float(T["end"]) + B["beat"]:
    beats.append(round(_t, 3)); _t += B["beat"]
lyr = [float(l[0]) for l in T.get("lyrics", [])]
END = float(T["end"])
secs = [s["section"] for s in cp.analyse(T, a.xfade, B["bpm"])]

old = [float(s[0]) for s in T["shots"]]
new = list(old)
rows = []
for i in range(1, len(old)):
    s = old[i]
    carried = [t for t in lyr if t >= s - 0.3]
    limit = (min(carried) + 0.05) if carried else END
    nxt = old[i + 1] if i + 1 < len(old) else END
    fits = lambda b: b <= limit and b - new[i - 1] >= a.min_shot and nxt - b >= a.min_shot
    cands = []                                  # (target, kind): a bar within --snap first, then the beat grid
    b = min(bars, key=lambda x: abs(x - s))
    if abs(b - s) <= a.snap:
        cands.append((b, "bar"))
    if a.grid == "beat":
        near = sorted(beats, key=lambda x: abs(x - s))
        cands.append((near[0], "beat"))
        prev = max((x for x in beats if x < s), default=None)       # the beat before, when the nearest one is past the lyric
        if prev is not None and s - prev <= a.beat_back:
            cands.append((prev, "beat-1"))
    hit = next(((t, k) for t, k in cands if fits(t)), None)
    if hit:
        new[i] = round(hit[0], 3)
    why = hit[1] if hit else ("no candidate" if not cands else "kept (lyric/min-shot)")
    xf = a.chorus_xfade if secs[i] == "chorus" else a.xfade
    rows.append((i, s, new[i], new[i] - s, secs[i], xf, why))

T2 = dict(T)
T2["shots"] = [[new[i], k] for i, (_, k) in enumerate(T["shots"])]
T2["shot_xfade"] = [r[5] for r in rows]
T2["_beat_test"] = {"from": str(tlp), "beats": str(a.beats), "bpm": B["bpm"], "snap": a.snap,
                    "chorus_xfade": a.chorus_xfade, "xfade": a.xfade}
if a.in_place:
    bak.write_bytes(tlp.read_bytes())
    T2.pop("_beat_test", None)
    T2["_beat"] = {"beats": str(a.beats), "bpm": B["bpm"], "grid": a.grid, "snap": a.snap,
                   "chorus_xfade": a.chorus_xfade, "xfade": a.xfade, "backup": bak.name}
json.dump(T2, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

print(f"bpm {B['bpm']}  bar {4 * B['beat']:.3f} s  shots {len(old)}")
for i, s, n, d, sec, xf, why in rows:
    print(f"  shot {i:2d}  {s:7.2f} -> {n:7.2f}  ({d:+.2f})  {sec:8s} xfade {xf:.1f}  {why}")
moved = sum(1 for r in rows if abs(r[3]) > 1e-6)
print(f"moved {moved}/{len(rows)} changes; chorus changes {sum(1 for r in rows if r[4] == 'chorus')}; -> {out}")
