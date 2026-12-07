"""Delete files Quantin no longer needs. Runs at the end of every refresh; also `python -m quantin cleanup`.

Only the patterns below are ever deleted. Never touched: prices and tickers (data/sharadar/*.parquet),
the SEC accounts store (quantin.duckdb), the files the rule reads, the paper record, research, git.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

HOURS = 3600


def _size(p: Path) -> int:
    # folders are not measured: walking data/edgar/submissions (about a million files) takes minutes
    return p.stat().st_size if p.is_file() else 0


def _old(p: Path, hours: float) -> bool:
    return p.exists() and time.time() - p.stat().st_mtime > hours * HOURS


def targets() -> list[tuple[Path, str]]:
    t = []
    sh = Path("data/sharadar")
    for z in sh.glob("*_full.zip"):
        pq = sh / (z.name.replace("_full.zip", ".parquet"))
        if pq.exists() and pq.stat().st_mtime >= z.stat().st_mtime:
            t.append((z, "Sharadar zip already converted"))
    for part in list(sh.glob("*.part")) + list(Path("data/_work").glob("*.part")) + list(Path("data/reference").glob("*.part")):
        if _old(part, 12):
            t.append((part, "unfinished download or build, over 12 hours old"))
    for d in (Path("data/edgar/submissions"), Path(".tmp"), Path(".pytest_cache")):
        if d.exists(): t.append((d, "not used by Quantin"))
    for b in list(Path("data").glob("*.bak*")) + list(Path("data").glob("_prev_*")) + list(Path("data").glob("_to_delete")) + list(Path("data").glob("*/_to_delete")):
        if _old(b, 30 * 24): t.append((b, "backup over 30 days old"))
    for c in Path("quantin").rglob("__pycache__"):
        t.append((c, "Python cache"))
    return t


def trim_logs(keep: int = 5000) -> None:
    for log in Path("logs").glob("*.log"):
        lines = log.read_text(errors="replace").splitlines()
        if len(lines) > keep:
            log.write_text("\n".join(lines[-keep:]) + "\n")


def run(dry: bool = False, log=print) -> int:
    freed = 0
    for p, why in targets():
        n = _size(p)
        if not dry:
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
        freed += n
        size = f"{n / 1e6:,.0f} MB" if n else "folder"
        log(f"  {'would delete' if dry else 'deleted'} {p} ({size}): {why}")
    if not dry: trim_logs()
    log(f"  cleanup: {freed / 1e9:.2f} GB {'can be freed' if dry else 'freed'}")
    return freed
