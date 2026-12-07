"""Pick a company's common-stock ticker from the tickers SEC lists for it.

SEC's ticker list puts warrants, units, rights and preferreds next to the
common stock (SOUN and SOUNW; NB and NIOBW). Pricing a warrant and multiplying
by the common share count gives a nonsense market value, so those are dropped.
"""

from __future__ import annotations

# Nasdaq fifth-letter codes for things that are not the common stock:
# W warrant, U unit, R right, P preferred.
_NOT_COMMON_5TH = set("WURP")


def is_probably_not_common(ticker: str, others: list[str]) -> bool:
    t = ticker.upper()
    if any(ch in t for ch in "-. /") and not _is_share_class(t):
        return True                      # NPWR-WT, PLUN-UN, ORCL-PD
    if len(t) >= 5 and t[-1] in _NOT_COMMON_5TH and len(others) > 1:
        return True                      # NIOBW, SOUNW, RIBBU
    if t.endswith("WS") and len(others) > 1:
        return True
    return False


def _is_share_class(t: str) -> bool:
    # BRK.B / BRK-B / MOG.A are real share classes, not warrants or units.
    for sep in "-.":
        if sep in t:
            root, _, suffix = t.partition(sep)
            return len(suffix) == 1 and suffix.isalpha() and suffix not in "WUR"
    return False


def common_tickers(tickers: str | None) -> list[str]:
    """Tickers that look like common stock, in SEC's order (common usually first)."""
    allt = [t.strip() for t in (tickers or "").split(",") if t.strip()]
    return [t for t in allt if not is_probably_not_common(t, allt)]


def primary(tickers: str | None) -> str | None:
    c = common_tickers(tickers)
    return c[0] if c else None
