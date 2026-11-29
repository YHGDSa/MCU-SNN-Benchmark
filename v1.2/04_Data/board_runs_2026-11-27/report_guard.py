"""Refuse to overwrite issued report artifacts unless --allow-overwrite is passed."""
import os
import stat
import sys
from pathlib import Path


def _matches(base, patterns):
    base = Path(base)
    found = []
    for pat in patterns:
        found.extend(base.glob(pat))
    return sorted({p for p in found if p.exists()})


def guard_paths(base, patterns):
    """Exit if any target exists and --allow-overwrite is absent.

    With --allow-overwrite, remove the flag and make targets writable.
    """
    allow = "--allow-overwrite" in sys.argv
    hits = _matches(base, patterns)
    if hits and not allow:
        print("refusing to overwrite existing report(s) without --allow-overwrite:", file=sys.stderr)
        for hit in hits:
            print(f"  {hit}", file=sys.stderr)
        raise SystemExit(2)
    if allow:
        while "--allow-overwrite" in sys.argv:
            sys.argv.remove("--allow-overwrite")
        for hit in hits:
            try:
                os.chmod(hit, stat.S_IREAD | stat.S_IWRITE)
            except OSError:
                pass
    return hits


def require_overwrite(paths, allow):
    existing = [str(p) for p in paths if Path(p).exists()]
    if existing and not allow:
        raise SystemExit(
            "refusing to overwrite existing report(s) without --allow-overwrite:\n  "
            + "\n  ".join(existing)
        )