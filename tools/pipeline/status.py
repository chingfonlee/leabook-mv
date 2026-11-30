"""Read/write 02-mv/<book>/status.json."""
import json
import datetime
from pathlib import Path
import config


def path(book, mv_dir=None):
    return Path(mv_dir or config.MV_DIR) / book / "status.json"


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def fresh():
    st = {s: {"state": "pending", "command": None, "timestamp": None} for s in config.STAGES}
    for g in config.GATES:
        st[g].update({"approved": False, "approved_by": None, "approved_at": None})
    for s in config.UNIMPLEMENTED_STAGES:
        st[s] = {"state": "unimplemented", "command": None, "timestamp": None}
    return {"stages": st}


def load(book, mv_dir=None):
    p = path(book, mv_dir)
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        # older status.json files lack stages added later (S9, G3) or store S9 as 'unimplemented': treat as pending
        base = fresh()["stages"]
        for s in config.STAGES:
            e = data["stages"].get(s)
            if e is None or e.get("state") == "unimplemented":
                data["stages"][s] = base[s]
        return data
    return fresh()


def save(book, data, mv_dir=None):
    p = path(book, mv_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def record(data, stage, state, command):
    data["stages"][stage].update(state=state, command=command, timestamp=now())


def approve_gate(data, stage, command, note=None):
    data["stages"][stage].update(state="done", approved=True, approved_by="user",
                                 approved_at=now(), command=command, timestamp=now())
    if note:
        data["stages"][stage]["note"] = note


def set_note(data, stage, note):
    """Add/replace a note on an already-recorded stage; touches nothing else."""
    data["stages"][stage]["note"] = note


def reopen(data, stages, reason):
    """Reset each recorded stage in `stages` to pending, keeping the old entry in its `history` list.
    Returns the stages that were actually reset."""
    base = fresh()["stages"]
    hit = []
    for s in stages:
        e = data["stages"][s]
        if e.get("timestamp") is None and not e.get("approved") and e.get("state") == "pending":
            continue
        old = {k: v for k, v in e.items() if k != "history"}
        old.update(reopened_at=now(), reopen_reason=reason)
        new = base[s]
        new["history"] = list(e.get("history", [])) + [old]
        data["stages"][s] = new
        hit.append(s)
    return hit


def is_done(data, stage):
    e = data["stages"][stage]
    if stage in config.GATES:
        return bool(e.get("approved"))
    return e["state"] == "done"


def next_stage(data):
    """First stage not done, or None. Later stages can't run before earlier ones."""
    for s in config.STAGES:
        if not is_done(data, s):
            return s
    return None
