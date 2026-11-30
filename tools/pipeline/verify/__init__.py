"""Verify modules: one per stage, tools/pipeline/verify/<module>.py.

Interface (read-only; must never modify any file):
    def check(book_dir: Path) -> list[tuple[str, str, str]]
        book_dir = 02-mv/<book>/ ; returns (level, code, message)
        level in {"ERROR", "WARN", "INFO"}.
"""
import importlib
from pathlib import Path
import config


def load(stage):
    """Return the module for a stage, or None if it is not written yet."""
    name = config.STAGE_MODULES.get(stage) or config.SIDE_STAGE_MODULES[stage]
    try:
        return importlib.import_module(f"verify.{name}")
    except ModuleNotFoundError as e:
        if e.name == f"verify.{name}":
            return None
        raise


def run(stage, book_dir):
    """Run one stage check. Never raises. Returns (implemented, results)."""
    mod = load(stage)
    if mod is None:
        return False, [("WARN", "NOT_IMPLEMENTED", f"verify module for {stage} not implemented")]
    try:
        res = list(mod.check(Path(book_dir)))
    except Exception as e:  # a buggy check must not crash the CLI
        return True, [("ERROR", "CHECK_CRASHED", f"{type(e).__name__}: {e}")]
    for lv, _, _ in res:
        if lv not in config.LEVELS:
            return True, [("ERROR", "BAD_LEVEL", f"{stage} returned level {lv!r}")]
    return True, res
