"""Committing Quantin's own records to git. A commit that fails says so; "nothing to commit" is not a failure."""
from __future__ import annotations

import subprocess
from pathlib import Path


def _git(root, *a) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, timeout=120)


def identity(root=".") -> list[str]:
    """Who signs the commit. Without a name in git's settings, git guesses one from the computer's network name, and that fails on
    some networks. So if none is set, reuse the name on the last commit."""
    if _git(root, "config", "user.email").stdout.strip(): return []
    name, mail = (_git(root, "log", "-1", f"--format=%{x}").stdout.strip() for x in ("an", "ae"))
    return ["-c", f"user.name={name or 'Quantin'}", "-c", f"user.email={mail or 'quantin@localhost'}"]


def commit(paths: list[str | Path], message: str, root=".") -> str:
    """Commit just these paths. Returns 'committed', 'nothing new' or 'failed: <why>'."""
    paths = [str(p) for p in paths if (Path(root) / p).exists()]
    if not paths: return "nothing new"
    r = _git(root, "add", "--", *paths)
    if r.returncode: return f"failed: {r.stderr.strip()[:200]}"
    if _git(root, "diff", "--cached", "--quiet", "--", *paths).returncode == 0: return "nothing new"
    r = _git(root, *identity(root), "commit", "-q", "-m", message, "--", *paths)
    return "committed" if r.returncode == 0 else f"failed: {(r.stderr or r.stdout).strip()[:200]}"
