"""leabook-MV pipeline CLI.  python -X utf8 tools/pipeline/pipeline.py <cmd> ...
  next <book>                          print next stage
  verify <book> [--stage X]            run verify modules, print report, record result
                                       (no --stage = S1..S7 only; S9/G3 (1080p) need --stage S9 / --stage G3)
  approve <book> G1|G2|G3 --user-approved --note "<user's own OK words>"
                                       record a human gate (only the human user may approve; --note is REQUIRED)
  reopen <book> <stage> --reason TEXT  reset stage + all later stages to pending, previous entries kept in
                                       stages.<S>.history (use after a STALE redo; never edit status.json by hand)
  annotate <book> <stage> --note TEXT  add/replace a note on an already-recorded stage or gate (state untouched)
  record <book> <stage> --cmd '...'    record a non-gate stage as done (stage verify must have no ERROR);
                                       S5 also stores stages.S5.depth_input_hash of the current timeline.
                                       G1/G2/G3 are refused here (only via approve --user-approved).
  report                               one line per book (read-only; run it first)
verify/next are READ-ONLY when the book has no status.json (nothing is created), and verify never flips an
already-done stage to failed unless --record is given.
Global options (before the subcommand): --mv-dir DIR (redirects only 02-mv; pages/songs stay under 01-src),
--dry-run (never write status.json).
"""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config
import status
import verify


def book_dir(a, book):
    d = Path(a.mv_dir or config.MV_DIR) / book
    if not d.is_dir():
        sys.exit(f"no such book dir: {d}")
    return d


def cmd_next(a):
    book_dir(a, a.book)
    d = status.load(a.book, a.mv_dir)
    if not status.path(a.book, a.mv_dir).exists():
        print("(no status.json for this book: treating every stage as pending; nothing is written)")
    n = status.next_stage(d)
    if n is None:
        print("S1-S9 and G3 all done. (S8 upscale is optional: tools/pipeline/upscale_book.py; verify --stage S8.)")
        return 0
    print(f"next: {n} {config.STAGE_TITLES[n]}")
    if n in config.GATES:
        print(f"{n} is a human gate: only the user may approve it "
              f"(approve {a.book} {n} --user-approved).")
    return 0


def cmd_verify(a):
    bd = book_dir(a, a.book)
    d = status.load(a.book, a.mv_dir)
    has_status = status.path(a.book, a.mv_dir).exists()
    if not has_status:
        print("(no status.json for this book: read-only dry check, nothing is written; "
              "use record/approve to create it)")
    if a.stage in config.SIDE_STAGE_MODULES:      # S8: read-only side check, never gates or records
        impl, res = verify.run(a.stage, bd)
        for lv, code, msg in res:
            print(f"  {lv:5} {code}: {msg}")
        err = any(l == "ERROR" for l, _, _ in res)
        print(f"[{a.stage}] {'FAIL' if err else 'PASS'} (side stage: status.json untouched)")
        return 1 if err else 0
    stages = [a.stage] if a.stage else list(config.CORE_STAGES)    # S9/G3 only on request (--stage), 480p flow unchanged
    explicit = bool(a.stage)
    for s in stages:
        if s not in config.STAGES:
            sys.exit(f"unknown stage {s}; valid: {' '.join(config.STAGES)}")
    rc = 0
    changed = False
    for s in stages:
        nxt = status.next_stage(d)
        # no skipping: may verify only stages up to and including the first not-done one
        if nxt is not None and config.STAGES.index(s) > config.STAGES.index(nxt):
            print(f"[{s}] refused: cannot skip stages; {nxt} is not done yet.")
            rc = 2
            break
        impl, res = verify.run(s, bd)
        for lv, code, msg in res:
            print(f"  {lv:5} {code}: {msg}")
        if not impl:
            print(f"[{s}] not implemented")
            rc = rc or 3
            break
        err = any(l == "ERROR" for l, _, _ in res)
        print(f"[{s}] {'FAIL' if err else 'PASS'}")
        cmd = f"verify {a.book}" + (f" --stage {s}" if a.stage else "")
        was_done = status.is_done(d, s)
        # an already-done stage is never flipped to failed unless --record
        flip_ok = (not was_done) or a.record
        if s in config.GATES:
            if err:
                if flip_ok:
                    status.record(d, s, "failed", cmd)
                    changed = True
                else:
                    print(f"[{s}] FAIL but recorded as done: state left unchanged (pass --record to flip it).")
            elif not explicit and status.is_done(d, s):
                print(f"[{s}] already approved in status.json; continuing.")
            else:
                print(f"[{s}] checks pass; still needs the user's approval "
                      f"(only the human user may approve).")
                break  # cannot go past a gate without approval
        elif not was_done or (err and a.record):
            status.record(d, s, "failed" if err else "done", cmd)
            changed = True
        elif err:
            print(f"[{s}] FAIL but recorded as done: state left unchanged (pass --record to flip it).")
        if err:
            rc = 1
            break
    if changed and not a.dry_run and has_status:
        status.save(a.book, d, a.mv_dir)
    return rc


def cmd_approve(a):
    if a.gate not in config.GATES:
        sys.exit("gate must be G1, G2 or G3")
    if not a.user_approved:
        print(f"Refused: only the human user may approve {a.gate}. Show the user the "
              "draft/contact images; if they say OK, rerun with --user-approved.")
        return 2
    if not (a.note or "").strip():
        print(f"Refused: approve {a.gate} needs a non-empty --note quoting the user's own OK words from this chat "
              "(about this book and this gate).")
        return 2
    bd = book_dir(a, a.book)
    d = status.load(a.book, a.mv_dir)
    nxt = status.next_stage(d)
    if nxt != a.gate:
        print(f"Refused: next stage is {nxt}, cannot approve {a.gate} (no skipping).")
        return 2
    impl, res = verify.run(a.gate, bd)
    if not impl:
        print(f"Refused: verify for {a.gate} not implemented; cannot confirm artifacts.")
        return 3
    if any(l == "ERROR" for l, _, _ in res):
        for r in res:
            print("  %s %s: %s" % r)
        print("Refused: verify has ERRORs.")
        return 1
    status.approve_gate(d, a.gate, f"approve {a.book} {a.gate} --user-approved", a.note.strip())
    print(f"{a.gate} recorded.")
    if a.dry_run:
        print("(dry-run: not written)")
    else:
        status.save(a.book, d, a.mv_dir)
    return 0


def cmd_annotate(a):
    """Only adds/replaces `note` on a stage or gate that is already recorded."""
    if a.stage not in config.STAGES:
        sys.exit(f"unknown stage {a.stage}; valid: {' '.join(config.STAGES)}")
    if not (a.note or "").strip():
        print("Refused: --note must not be empty.")
        return 2
    book_dir(a, a.book)
    if not status.path(a.book, a.mv_dir).exists():
        print(f"Refused: {a.book} has no status.json; nothing recorded to annotate.")
        return 2
    d = status.load(a.book, a.mv_dir)
    e = d["stages"][a.stage]
    if e.get("timestamp") is None or e.get("state") not in ("done", "failed"):
        print(f"Refused: {a.stage} is not recorded yet; annotate only adds a note to a recorded stage.")
        return 2
    status.set_note(d, a.stage, a.note.strip())
    print(f"{a.stage} note set.")
    if a.dry_run:
        print("(dry-run: not written)")
    else:
        status.save(a.book, d, a.mv_dir)
    return 0


def cmd_reopen(a):
    """Reset a stage and every later stage to pending; the old entries are kept in stages.<S>.history."""
    if a.stage not in config.STAGES:
        sys.exit(f"unknown stage {a.stage}; valid: {' '.join(config.STAGES)}")
    if not (a.reason or "").strip():
        print("Refused: --reason must say why the stage is reopened.")
        return 2
    book_dir(a, a.book)
    if not status.path(a.book, a.mv_dir).exists():
        print(f"Refused: {a.book} has no status.json; nothing to reopen.")
        return 2
    d = status.load(a.book, a.mv_dir)
    idx = config.STAGES.index(a.stage)
    hit = status.reopen(d, config.STAGES[idx:], a.reason.strip())
    if not hit:
        print(f"Refused: {a.stage} and later stages are all pending; nothing to reopen.")
        return 2
    print("reopened (reset to pending, old entry kept in history): " + " ".join(hit))
    if a.dry_run:
        print("(dry-run: not written)")
    else:
        status.save(a.book, d, a.mv_dir)
    return 0


def cmd_record(a):
    """Record a finished non-gate stage: command + timestamp (+ depth_input_hash for S5)."""
    if a.stage in config.GATES:
        print(f"Refused: {a.stage} is a human gate; only `approve {a.book} {a.stage} --user-approved` records it.")
        return 2
    if a.stage not in config.STAGES:
        sys.exit(f"unknown stage {a.stage}; valid: {' '.join(s for s in config.STAGES if s not in config.GATES)}")
    if not (a.cmd or "").strip():
        print("Refused: --cmd must say which command produced the stage.")
        return 2
    bd = book_dir(a, a.book)
    d = status.load(a.book, a.mv_dir)
    nxt = status.next_stage(d)
    if nxt is not None and config.STAGES.index(a.stage) > config.STAGES.index(nxt):
        print(f"Refused: cannot skip stages; {nxt} is not done yet.")
        return 2
    impl, res = verify.run(a.stage, bd)
    if not impl:
        print(f"Refused: verify for {a.stage} not implemented.")
        return 3
    if a.stage == "S5":
        # an old recorded hash would flag STALE; recording replaces it, so that one row does not block
        res = [r for r in res if not (r[0] == "ERROR" and r[1] == "STALE")]
    errs = [r for r in res if r[0] == "ERROR"]
    if errs:
        for r in errs:
            print("  %s %s: %s" % r)
        print(f"Refused: verify {a.stage} has ERRORs; {a.stage} not recorded.")
        return 1
    status.record(d, a.stage, "done", a.cmd)
    if a.stage == "S5":
        from verify import _media
        tl = _media.load_json(_media.timeline_path(bd))
        d["stages"]["S5"]["depth_input_hash"] = _media.depth_input_hash(tl)
        print("S5 depth_input_hash =", d["stages"]["S5"]["depth_input_hash"])
    print(f"{a.stage} recorded.")
    if a.dry_run:
        print("(dry-run: not written)")
    else:
        status.save(a.book, d, a.mv_dir)
    return 0


def cmd_report(a):
    base = Path(a.mv_dir or config.MV_DIR)
    for b in sorted(p for p in base.iterdir() if p.is_dir()):
        d = status.load(b.name, a.mv_dir)
        has = status.path(b.name, a.mv_dir).exists()
        cells = [f"{s}:{'ok' if status.is_done(d, s) else d['stages'][s]['state']}"
                 for s in config.STAGES]
        cells += [f"{s}:unimpl" for s in config.UNIMPLEMENTED_STAGES]
        print(f"{b.name}{'' if has else ' (no status.json)'}  " + " ".join(cells))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mv-dir")
    p.add_argument("--dry-run", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("next"); s.add_argument("book"); s.set_defaults(f=cmd_next)
    s = sub.add_parser("verify"); s.add_argument("book"); s.add_argument("--stage")
    s.add_argument("--record", action="store_true", help="allow flipping an already-done stage to failed")
    s.set_defaults(f=cmd_verify)
    s = sub.add_parser("approve"); s.add_argument("book"); s.add_argument("gate")
    s.add_argument("--user-approved", action="store_true"); s.add_argument("--note")
    s.set_defaults(f=cmd_approve)
    s = sub.add_parser("annotate"); s.add_argument("book"); s.add_argument("stage")
    s.add_argument("--note", required=True); s.set_defaults(f=cmd_annotate)
    s = sub.add_parser("reopen"); s.add_argument("book"); s.add_argument("stage")
    s.add_argument("--reason", help="required: why it is reopened"); s.set_defaults(f=cmd_reopen)
    s = sub.add_parser("record"); s.add_argument("book"); s.add_argument("stage")
    s.add_argument("--cmd", required=True, help="command that produced the stage"); s.set_defaults(f=cmd_record)
    s = sub.add_parser("report"); s.set_defaults(f=cmd_report)
    a = p.parse_args()
    sys.exit(a.f(a))


if __name__ == "__main__":
    main()
