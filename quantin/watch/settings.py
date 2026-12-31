"""Settings come from environment variables (on the server: /etc/quantin/quantin.env, filled in by the owner)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path


def file_key(repo: Path | str = ".") -> str:
    """The Claude API key from anthropic_key.txt, or nothing. The file may hold other words (it starts as a note saying where to paste)."""
    f = Path(repo) / "anthropic_key.txt"
    m = re.search(r"sk-ant-[A-Za-z0-9_-]{20,}", f.read_text(errors="replace")) if f.exists() else None
    return m[0] if m else ""


def _f(name: str, default: float) -> float:
    try: return float(os.environ.get(name, default))
    except ValueError: return default


@dataclass
class Settings:
    repo: Path = field(default_factory=lambda: Path(os.environ.get("QUANTIN_REPO", ".")).resolve())
    sec_user_agent: str = field(default_factory=lambda: os.environ.get("SEC_UA", ""))
    alpaca_key: str = field(default_factory=lambda: os.environ.get("ALPACA_KEY_ID", ""))
    alpaca_secret: str = field(default_factory=lambda: os.environ.get("ALPACA_SECRET_KEY", ""))
    anthropic_key: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", ""))
    ntfy_topic: str = field(default_factory=lambda: os.environ.get("NTFY_TOPIC", ""))
    healthcheck_url: str = field(default_factory=lambda: os.environ.get("HEALTHCHECK_URL", ""))
    triage_model: str = field(default_factory=lambda: os.environ.get("TRIAGE_MODEL", "claude-haiku-5-5"))
    council_model: str = field(default_factory=lambda: os.environ.get("COUNCIL_MODEL", "claude-opus-5-6"))
    risk_model: str = field(default_factory=lambda: os.environ.get("RISK_MODEL", "claude-sonnet-5-6"))
    github_blob: str = field(default_factory=lambda: os.environ.get(
        "GITHUB_BLOB", "https://github.com/livalifesciencesopc-coder/Quantin/blob/master/"))
    web_search_tool: str = field(default_factory=lambda: os.environ.get("WEB_SEARCH_TOOL", "web_search_20250305"))
    monthly_budget: float = field(default_factory=lambda: _f("MONTHLY_BUDGET_USD", 100.0))
    max_reviews_per_day: int = field(default_factory=lambda: int(_f("MAX_REVIEWS_PER_DAY", 8)))
    max_calls_per_day: int = field(default_factory=lambda: int(_f("MAX_CALLS_PER_DAY", 2)))
    max_add_weight: float = field(default_factory=lambda: _f("MAX_ADD_WEIGHT", 0.05))
    price_alert_rel: float = field(default_factory=lambda: _f("PRICE_ALERT_REL", 0.07))
    git_push: bool = field(default_factory=lambda: os.environ.get("GIT_PUSH", "1") == "1")

    @property
    def db(self) -> Path:
        return self.repo / "data" / "watch.db"

    def problems(self) -> list[str]:
        """Missing settings, in plain words. Feeds whose settings are missing are switched off, not fatal."""
        out = []
        if "@" not in self.sec_user_agent: out.append("SEC_UA is missing (SEC requires a name and contact email): SEC feed off")
        if not (self.alpaca_key and self.alpaca_secret): out.append("Alpaca keys missing: news and price feeds off")
        if not self.anthropic_key: out.append("ANTHROPIC_API_KEY missing: triage and council off (events are still logged)")
        if not self.ntfy_topic: out.append("NTFY_TOPIC missing: no phone notifications")
        return out
