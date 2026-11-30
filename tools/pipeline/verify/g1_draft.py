"""G1 flat draft: preview/<draft> exists, length = song/timeline + cover extra, newer than timeline.

Read-only. The human approval itself is recorded by pipeline.py, never here.
Books already past G1 (status.json G1.approved, or config.G1_APPROVED_BOOKS) predate the +8 s cover convention
and the stale-draft rule: G1_DURATION/STALE become INFO LEGACY_EXCEPTION. Books before approval keep ERROR.
Books with g1_required False need no draft.
"""
from pathlib import Path
import config
from . import _media as M


def _approved(book_dir):
    g1 = (M.status_json(book_dir).get("stages") or {}).get("G1") or {}
    return bool(g1.get("approved")) or book_dir.name in config.G1_APPROVED_BOOKS


def check(book_dir):
    book_dir = Path(book_dir)
    ex = config.exc(book_dir.name)
    tlp = M.timeline_path(book_dir)
    tl = M.load_json(tlp)
    if ex.get("g1_required") is False:
        return [("INFO", "LEGACY_EXCEPTION", f"no G1 draft required ({ex.get('note', '')})")]
    if tl is None:
        return [("ERROR", "G1_NO_TIMELINE", f"{tlp.name} missing or unreadable")]
    name = ex.get("draft", config.DRAFT_NAME)
    f = book_dir / "preview" / name
    if not f.exists():
        return [("ERROR", "G1_DRAFT_MISSING", f"{f} missing")]
    info = M.probe(f)
    d = M.duration(info) if info else None
    if not d:
        return [("ERROR", "G1_DRAFT_UNREADABLE", f"ffprobe cannot read {f.name}")]
    out = M.check_duration("G1_DURATION", name, d, book_dir, tl)
    if M.mtime(f) < M.mtime(tlp):
        out.append(("ERROR", "STALE", f"{f.name} is older than {tlp.name}; re-render the draft"))
    if _approved(book_dir):
        out = [("INFO", "LEGACY_EXCEPTION", f"{c} (G1 already approved; draft predates current convention): {m}")
               if lv == "ERROR" and c in ("G1_DURATION", "STALE") else (lv, c, m) for lv, c, m in out]
    contact = book_dir / "preview" / "draft_contact.jpg"
    if not contact.exists():
        out.append(("WARN", "G1_NO_CONTACT", "preview/draft_contact.jpg (contact sheet) missing"))
    return out
