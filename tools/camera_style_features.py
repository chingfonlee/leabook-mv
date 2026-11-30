"""Objective style features + rule-based camera_profile recommendation, from camera_style_probe.py outputs (no rendering).

  tools/.venv-depthflow/Scripts/python -X utf8 tools/camera_style_features.py <book> [<book> ...]
  -> adds "features" and "recommendation" to 02-mv/<book>/preview/camera_style_probe/report.json and writes
     recommendation.json next to it. Never touches timeline.json (the profile is written by a person/agent after a look).

camera_style_probe.py calls this at the end of every run; run it alone to (re)score an existing probe in ~20 s.
Needs the probe's _work/ folder (p480/d480 for every page, p720 + d720_small/_large + ladder mp4s for the 3 picked pages).

Features (medians over pages; all cheap):
  white       share of near-white, unsaturated pixels (white paper / sheet-music backgrounds)          all pages, 480p
  flat        share of pixels whose 7x7 luma std < 4 (flat fill or soft plain backgrounds)            all pages, 480p
  line        share of thin dark strokes (grey closing - luma > 40): ink / manga outlines            all pages, 480p
  contrast    luma p98 - p2                                                                          all pages, 480p
  busy        median 7x7 luma std (texture energy)                                                   all pages, 480p
  bgtex       median 7x7 luma std on the far half of the depth, >6 px from depth edges (texture behind subjects)
  bgtex_q25   the same per page, 25th percentile over pages (used by the rule: the limit must suit the plainer pages)
  large_extra % of pixels where the large model has a depth edge and small has none within 4 px      picked pages, 720p
  large_extra_scene  same, restricted to pixels inside "scene" (31x31 neighbourhood mostly non-flat, non-white):
              structure large adds inside painted scenes (crowds, figure behind glass) vs walls on paper
  large_green_ratio  ladder step-1 stretch % large / small (non-thin pages)                          picked pages
  ladder      per picked page: small-depth stretch % at the 4 ladder steps
  thin        per picked page: thin depth ridges (white+black top-hat of the 720p depth, size 7, > 0.06) in %; > THIN_RIDGE
              = thin structure (net/fence/racket). Book-wide 480p scan lists candidate pages (ridge > 4x book median).
  smear       per picked page/step: mean |luma difference| between the stretched pixels of the worst frame and the original
              drawing (how different the smear looks from what was there) and the texture around it (masking)
"""
import json, subprocess, sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# ---- the rule (fitted on the six labelled books 2026-11-28; see the leabook-camera-style skill, references/rule.md) ----
THIN_RIDGE = 0.18          # % thin-ridge pixels in the 720p small depth; nets 0.26-1.7, ordinary pages <= 0.11
LINEART_WHITE = 0.30       # white paper share; line-art/cel books 0.48-0.55, others <= 0.17
LINEART_CONTRAST = 230     # and hard black-on-white contrast
BUSY_BGTEX = 5.0           # 25th-percentile page of texture behind subjects (bgtex_q25): dense ink+watercolour 8.6,
                           # every other book <= 1.8. A low quantile on purpose: one book-wide limit must be safe on its
                           # plainer pages (the median flips on mixed books, e.g. bouncing: painted pages 15-18, sketch pages ~1)
LARGE_SCENE = 0.30         # % px where large adds depth edges inside painted scene; large books 0.42-0.82, small <= 0.13
RULE_VERSION = "2026-11-28b"


def luma(a):
    a = a.astype(np.float32)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def gmag(x):
    return np.hypot(ndi.sobel(x, 0), ndi.sobel(x, 1)) / 8.0


def lstd(L, k=7):
    return np.sqrt(np.maximum(ndi.uniform_filter(L * L, k) - ndi.uniform_filter(L, k) ** 2, 0))


def fit(d, shape):
    return ndi.zoom(d, (shape[0] / d.shape[0], shape[1] / d.shape[1]), order=1)


def frames(mp4, w, h):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def green(a):
    a = a.astype(np.int16)
    return (a[..., 1] > 180) & (a[..., 0] < 90) & (a[..., 2] < 90)


def ridge(d):
    th = ndi.white_tophat(d, size=7) + ndi.black_tophat(d, size=7)
    return float((th > 0.06).mean() * 100)


def image_features(rgb, d):
    L = luma(rgb)
    s = np.array(Image.fromarray(rgb).convert("HSV"))[..., 1].astype(np.float32)
    std = lstd(L)
    dz = fit(d, L.shape)
    near = ndi.binary_dilation(gmag(dz) > 0.03, iterations=6)
    bg = (dz < np.percentile(dz, 50)) & ~near
    return {"white": float(((L > 225) & (s < 40)).mean()), "flat": float((std < 4).mean()),
            "line": float((ndi.grey_closing(L, size=5) - L > 40).mean()),
            "contrast": float(np.percentile(L, 98) - np.percentile(L, 2)), "busy": float(np.median(std)),
            "bgtex": float(np.median(std[bg])) if bg.sum() > 500 else float(np.median(std))}


def page_features(w, k, stretch):
    rgb = np.array(Image.open(w / "p720" / f"shot_{k}.png").convert("RGB"))
    L = luma(rgb); H, W = L.shape
    std = lstd(L)
    ds = fit(np.load(w / "d720_small" / f"shot_{k}.npy"), L.shape)
    dl = fit(np.load(w / "d720_large" / f"shot_{k}.npy"), L.shape)
    es, el = gmag(ds) > 0.02, gmag(dl) > 0.02
    extra = el & ~ndi.binary_dilation(es, iterations=4)
    paper = (std < 4) | (L > 225)
    scene = ndi.uniform_filter(paper.astype(np.float32), 31) < 0.5
    f = {"large_extra": float(extra.mean() * 100), "large_extra_scene": float((extra & scene).mean() * 100),
         "scene_share": float(scene.mean()), "thin_ridge": ridge(ds),
         "ladder_small": [stretch[f"{k}/small/step{n}"]["green_pct"] for n in range(4)],
         "ladder_large": [stretch[f"{k}/large/step{n}"]["green_pct"] for n in range(4)]}
    f["thin"] = f["thin_ridge"] > THIN_RIDGE
    smear = []
    for n in range(4):
        fm, fr = w / f"lad_{k}_small_{n}_mask.mp4", w / f"lad_{k}_small_{n}.mp4"
        if not (fm.exists() and fr.exists()):
            smear.append(None); continue
        G = green(frames(fm, W, H)); wi = int(G.reshape(len(G), -1).mean(1).argmax()); m = G[wi]
        if m.sum() < 50:
            smear.append({"diff": 0.0, "around": 0.0}); continue
        F = luma(frames(fr, W, H)[wi])
        ring = ndi.binary_dilation(m, iterations=12) & ~ndi.binary_dilation(m, iterations=2)
        smear.append({"diff": round(float(np.mean(np.abs(F - L)[m])), 1), "around": round(float(np.median(lstd(F)[ring])), 1)})
    f["smear"] = smear
    return f


def features(book):
    out = ROOT / "02-mv" / book / "preview" / "camera_style_probe"; w = out / "_work"
    rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
    rows, rid = [], {}
    for p in sorted((w / "p480").glob("shot_*.png")):
        k = p.stem[5:]
        d = np.load(w / "d480" / f"shot_{k}.npy")
        rows.append(image_features(np.array(Image.open(p).convert("RGB")), d))
        rid[k] = ridge(fit(d, (480, int(round(d.shape[1] * 480 / d.shape[0])))))
    F = {kk: round(float(np.median([r[kk] for r in rows])), 4) for kk in rows[0]}
    F["bgtex_q25"] = round(float(np.percentile([r["bgtex"] for r in rows], 25)), 3)
    pages = {k: page_features(w, k, rep["stretch"]) for k in rep["picked"]}
    normal = [p for p in pages.values() if not p["thin"]] or list(pages.values())
    F["large_extra"] = round(float(np.median([p["large_extra"] for p in normal])), 3)
    F["large_extra_scene"] = round(float(np.median([p["large_extra_scene"] for p in normal])), 3)
    F["large_green_ratio"] = round(float(np.median([(p["ladder_large"][1] + .05) / (p["ladder_small"][1] + .05) for p in normal])), 3)
    med = float(np.median(list(rid.values())))
    F["thin_pages_probe"] = [k for k, p in pages.items() if p["thin"]]
    F["thin_candidates_480"] = [k for k, v in sorted(rid.items(), key=lambda x: -x[1]) if v > max(4 * med, 1.0)]
    F["pages"] = {k: {kk: (round(v, 3) if isinstance(v, float) else v) for kk, v in p.items()} for k, p in pages.items()}
    return rep, F


def recommend(F):
    """features -> camera_profile proposal + the reasons, in the order a person would check them."""
    why = []
    lineart = F["white"] >= LINEART_WHITE and F["contrast"] >= LINEART_CONTRAST
    busy = F["bgtex_q25"] >= BUSY_BGTEX and F["white"] < LINEART_WHITE
    if lineart:
        smax, cls = 1.2, "line-art/cel on white"; why.append(f"line art / cel on white paper (white {F['white']:.2f} >= {LINEART_WHITE}, contrast {F['contrast']:.0f}) -> 1.2: streaks show on flat fill")
    elif busy:
        smax, cls = 3.0, "busy ink/texture"; why.append(f"busy texture behind subjects (bgtex_q25 {F['bgtex_q25']:.1f} >= {BUSY_BGTEX}: even the plainer pages are textured) -> 3.0: detail hides the stretch, 1.5 would freeze shots")
    else:
        smax, cls = 1.5, "soft/painterly"; why.append("soft / painterly art without white paper or busy background -> 1.5 (default)")
    large = (not lineart) and F["large_extra_scene"] >= LARGE_SCENE and F["white"] < LINEART_WHITE
    why.append(f"large adds structure inside painted scenes: large_extra_scene {F['large_extra_scene']:.2f} "
               + (">=" if F["large_extra_scene"] >= LARGE_SCENE else "<") + f" {LARGE_SCENE}" + ("" if not lineart else " (line art: always small)"))
    return {"rule_version": RULE_VERSION, "depth_model": "large" if large else "small", "depth_method": "depthflow",
            "stretch_max": smax, "style_class": cls, "thin_pages": F["thin_pages_probe"], "thin_candidates": F["thin_candidates_480"], "why": why}



def run(book, quiet=False):
    rep, F = features(book)
    rec = recommend(F)
    out = ROOT / "02-mv" / book / "preview" / "camera_style_probe"
    rep["features"] = F; rep["recommendation"] = rec
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "recommendation.json").write_text(json.dumps({"book": book, **rec}, ensure_ascii=False, indent=1), encoding="utf-8")
    if not quiet:
        print(book, json.dumps({k: v for k, v in F.items() if k != "pages"}, ensure_ascii=False))
        print("  ->", rec["depth_model"], rec["stretch_max"], "thin:", rec["thin_pages"], "candidates:", rec["thin_candidates"])
        for r in rec["why"]:
            print("    ", r)
    return F, rec


if __name__ == "__main__":
    for b in sys.argv[1:]:
        run(b)
