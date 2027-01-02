"""Verify a fixed release inventory. Publishing a new version is an explicit maintainer action."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCK = ROOT / "release-manifest.json"
VERSION = "v1.0.0-rc.1"
EXEMPT = {
    "evidence/verification.txt",
    "evidence/refit.txt",
    "evidence/live-browser.txt",
    "evidence/exercise-browser.txt",
    "evidence/explorer-browser.txt",
    "release-manifest.json",
    ".gitattributes",
    ".gitignore",
}
EXCLUDED_DIRS = {"build", ".git", ".venv", ".ruff_cache", "__pycache__", ".browser"}


def inventory(root=ROOT):
    files = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if EXCLUDED_DIRS.intersection(rel.parts) or p.name == ".DS_Store" or rel.as_posix() in EXEMPT:
            continue
        if p.is_symlink():
            raise ValueError("Unexpected symlink in release")
        if p.is_file():
            files[rel.as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return {"version": VERSION, "algorithm": "sha256", "files": files}


def check(root=ROOT):
    locked = json.loads((root / LOCK.name).read_text(encoding="utf-8"))
    now = inventory(root)
    if locked != now:
        keys = locked["files"].keys() | now["files"].keys()
        delta = [p for p in sorted(keys) if locked["files"].get(p) != now["files"].get(p)]
        raise ValueError("Release drift. Restore candidate files. " + ", ".join(delta))
    print(f"PASS  {VERSION} | {len(now['files'])} frozen files verified", flush=True)


if __name__ == "__main__":
    try:
        check()
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(str(exc))
