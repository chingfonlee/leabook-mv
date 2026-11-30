"""S8 upscale verify (read-only): _hires_stage/<book>/ manifest keys all present in out/, size = input * scale,
webp loadable, scale matches config.BOOK_UPSCALE, cover present when the timeline has book_cover.
Side stage: reached through `pipeline.py verify <book> --stage S8`; never recorded in status.json."""
import json
from pathlib import Path
import config

SCALE = {"4x": 4, "2blend": 2}


def timeline_keys(book):
    cfg = config.BOOK_UPSCALE.get(book, {})
    p = config.MV_DIR / book / cfg.get("timeline", config.timeline_name(book))
    try:
        tl = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return None, None, f"cannot read {p.name}: {e}"
    keys = sorted({k for _, k in tl["shots"]})
    return keys, bool(tl.get("book_cover")), None


def check(book_dir):
    from PIL import Image
    book = Path(book_dir).name
    res = []
    cfg = config.BOOK_UPSCALE.get(book)
    if cfg is None:
        return [("INFO", "S8_NOT_CONFIGURED", f"{book} not in config.BOOK_UPSCALE (new book: upscale_book.py {book} --probe, user chooses)")]
    mode = cfg.get("mode")
    if mode not in SCALE:
        return [("ERROR", "S8_BAD_CONFIG", f"mode {mode!r} not in {sorted(SCALE)}")]
    scale = SCALE[mode]
    stage = config.HIRES_STAGE / book
    if not stage.is_dir():
        return [("INFO", "S8_NOT_RUN", f"{stage} does not exist (S8 not run for this book)")]
    try:
        man = json.loads((stage / "manifest.json").read_text(encoding="utf-8"))
    except Exception as e:
        return [("ERROR", "S8_NO_MANIFEST", f"manifest.json unreadable: {e}")]
    keys, has_cover, err = timeline_keys(book)
    if err:
        res.append(("ERROR", "S8_NO_TIMELINE", err))
    else:
        for k in keys:
            if k not in man:
                res.append(("ERROR", "S8_KEY_NOT_IN_MANIFEST", f"timeline shot key {k} missing from manifest"))
        if has_cover and "cover" not in man:
            res.append(("ERROR", "S8_COVER_MISSING", "timeline has book_cover but manifest has no cover"))
        if not has_cover and "cover" in man:
            res.append(("WARN", "S8_COVER_EXTRA", "manifest has cover but timeline has no book_cover"))
        extra = sorted(set(man) - set(keys) - {"cover"})
        if extra:
            res.append(("WARN", "S8_KEY_NOT_IN_TIMELINE", f"manifest keys not used by timeline shots: {extra}"))
    out = stage / "out"
    ok = 0
    for k in man:
        src = next(iter(sorted((stage / "in").glob(k + ".*"))), None)
        dst = out / f"{k}.webp"
        if src is None:
            res.append(("ERROR", "S8_NO_INPUT", f"in/{k}.* missing"))
            continue
        if not dst.exists() or dst.stat().st_size == 0:
            res.append(("ERROR", "S8_OUT_MISSING", f"out/{k}.webp missing or empty"))
            continue
        try:
            with Image.open(src) as a, Image.open(dst) as b:
                b.load()
                want, got = (a.width * scale, a.height * scale), b.size
        except Exception as e:
            res.append(("ERROR", "S8_OUT_UNREADABLE", f"out/{k}.webp: {type(e).__name__}: {e}"))
            continue
        if got != want:
            hint = ""
            for s in (2, 4):
                if got == (want[0] // scale * s, want[1] // scale * s) and s != scale:
                    hint = f" (that is {s}x: config says {mode})"
            res.append(("ERROR", "S8_SIZE" if not hint else "S8_SCALE_MISMATCH", f"out/{k}.webp {got} != input*{scale} {want}{hint}"))
        else:
            ok += 1
    stray = sorted(p.name for p in out.glob("*") if p.stem not in man) if out.is_dir() else []
    if stray:
        res.append(("WARN", "S8_STRAY_OUT", f"out/ files not in manifest: {stray}"))
    if mode == "2blend" and not (stage / "out_model_x2").is_dir():
        res.append(("WARN", "S8_NO_MODEL_X2", "out_model_x2/ missing (blend inputs not kept)"))
    res.append(("INFO", "S8_SUMMARY", f"{book}: mode {mode} ({scale}x), {ok}/{len(man)} outputs ok"))
    return res
