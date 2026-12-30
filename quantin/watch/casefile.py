"""The case file the council reads before deliberating: the filing itself, the rule's numbers, price context,
recent headlines and our history with the company. Every part is optional: missing parts are marked, not invented."""
from __future__ import annotations

import csv
import html
import json
import re
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from ..net import open_url
from . import market, universe

FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
BARS = "https://data.alpaca.markets/v2/stocks/{s}/bars?timeframe=1Day&start={start}&limit=400&adjustment=all&feed=iex"


def _get(url: str, headers: dict, timeout: int = 30) -> bytes:
    with open_url(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        return r.read()


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|head)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>", "\n", raw)
    txt = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    txt = re.sub(r"[ \t\xa0]+", " ", txt)
    return re.sub(r"\n\s*\n+", "\n\n", txt).strip()


def filing_docs(index_html: str) -> list[tuple[str, str]]:
    """(document type, path) for each document listed on an EDGAR filing's index page, main document first."""
    out = []
    for row in re.findall(r"(?is)<tr.*?</tr>", index_html):
        m = re.search(r'href="(?:/ix\?doc=)?(/Archives/edgar/data/[^"]+\.(?:htm|html|txt))"', row, re.I)
        cells = [html_to_text(c) for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)]
        if m and not re.search(r"-index|/R\d+\.htm", m.group(1), re.I): out.append((cells[3].upper() if len(cells) > 3 else "", m.group(1)))
    return out


def filing_text(url: str, ua: str, limit: int = 15000) -> str:
    """A filing as plain text: its main document and, for a news filing, the press release attached to it (exhibit 99)."""
    page = lambda u: _get(u, {"User-Agent": ua}).decode("utf-8", "replace")
    if not re.search(r"-index\.html?$", url):                                   # a link to the main document: its index sits in the same folder
        m = re.search(r"/data/(\d+)/(\d{10})(\d{2})(\d{6})/", url)
        if not m: return html_to_text(page(url))[:limit]
        url = url[:m.end()] + "-".join(m.groups()[1:]) + "-index.htm"
    docs = filing_docs(page(url))
    if not docs: return "(main document not found)"
    take = [docs[0]] + [d for d in docs[1:] if d[0].startswith("EX-99")][:1]; out = []
    for kind, path in take:
        text = html_to_text(page("https://www.sec.gov" + path)); room = limit // len(take)
        out.append((f"[{kind}]\n" if kind else "") + text[:room] + ("\n[... cut ...]" if len(text) > room else ""))
    return "\n\n".join(out)


def parse_fred(text: str) -> list[tuple[str, float]]:
    """FRED's CSV (date,value; '.' for missing days) -> [(date, value)]."""
    out = []
    for line in text.strip().splitlines()[1:]:
        d, _, v = line.partition(",")
        try: out.append((d, float(v)))
        except ValueError: pass
    return out


def bond_context() -> str:
    """US Treasury yields (FRED, free): background for the council, not a trading signal."""
    rows = []
    try:
        for series, name in (("DGS10", "10-year"), ("DGS2", "2-year")):
            s = parse_fred(_get(FRED.format(series=series), {"User-Agent": "Mozilla/5.0"}).decode())
            if len(s) < 70: continue
            d, v = s[-1]
            ch = lambda n: v - s[-1 - n][1]
            rows.append(f"US {name} yield {v:.2f}% on {d}: {ch(5):+.2f} pts in a week, {ch(21):+.2f} in a month, "
                        f"{ch(63):+.2f} in 3 months")
        return "\n".join(rows) or "(bond yields unavailable)"
    except Exception as e:
        return f"(bond yields unavailable: {e})"


def rule_numbers(repo: Path, ticker: str) -> dict | None:
    f = repo / "desk" / "rule_numbers.csv"
    if not f.exists(): return None
    return next((r for r in csv.DictReader(open(f)) if r["ticker"] == ticker), None)


def price_context(ticker: str, key: str, secret: str) -> str:
    try:
        start = (date.today() - timedelta(days=400)).isoformat()
        h = market.headers(key, secret)
        bars = json.loads(_get(BARS.format(s=ticker, start=start), h)).get("bars") or []
        spy = json.loads(_get(BARS.format(s="SPY", start=start), h)).get("bars") or []
        if len(bars) < 30: return "(not enough price history)"
        def ret(b, n): return b[-1]["c"] / b[-1 - n]["c"] - 1 if len(b) > n else float("nan")
        hi = max(x["h"] for x in bars[-252:])
        rows = [f"Last close {bars[-1]['c']:.2f} ({bars[-1]['t'][:10]}); {bars[-1]['c'] / hi - 1:+.0%} from 12-month high {hi:.2f}"]
        for n, lab in ((1, "1 day"), (21, "1 month"), (63, "3 months"), (252, "12 months")):
            rows.append(f"{lab}: stock {ret(bars, n):+.1%}, S&P {ret(spy, n):+.1%}")
        return "\n".join(rows)
    except Exception as e:
        return f"(price context unavailable: {e})"


def history(repo: Path, ticker: str) -> str:
    out = []
    f = repo / "desk" / "calls.csv"
    if f.exists():
        for c in csv.DictReader(open(f)):
            if c["ticker"] == ticker:
                out.append(f"Call {c['id']} on {c['made']}: {c['action']} ({float(c['probability']):.0%}) - {c['prediction'][:160]}")
    d = repo / "desk" / "deliberations"
    if d.exists():
        past = sorted(p.name for p in d.glob(f"*-{ticker}-*.md"))[-5:]
        out += [f"Earlier deliberation: {p}" for p in past]
    return "\n".join(out) or "No earlier calls or deliberations."


def fmt_numbers(r: dict | None) -> str:
    if not r: return "(rule numbers not available)"
    pct = lambda k: f"{float(r[k]):.0%}" if r.get(k) not in (None, "", "nan") else "n/a"
    num = lambda k: f"{float(r[k]):.2f}" if r.get(k) not in (None, "", "nan") else "n/a"
    return (f"As of the {r['check_date']} check: size rank {r['size_rank']}, held weight {float(r['held_weight'] or 0):.1%}, "
            f"passes the rule: {r['rule_passes']}, failed checks in a row: {r['failed_checks_in_row']}, near-miss: {r['near']}.\n"
            f"Return on capital, latest to 4 years back: {pct('roc')}, {pct('r1')}, {pct('r2')}, {pct('r3')}, {pct('r4')} "
            f"(rule needs 30% every year).\n"
            f"Operating cash flow / net income over 3 years: {num('cash_ratio_3y')} (rule needs >= 1). "
            f"Net debt / EBIT: {num('net_debt_x_ebit')} (rule needs <= 2). Sales growth 1y: {pct('sales_growth_1y')}.")


def build(repo: Path, ev: dict, sec_ua: str = "", alpaca: tuple[str, str] = ("", "")) -> str:
    t = ev.get("ticker") or ""
    w = universe.holdings(repo)
    parts = [f"# Case file: {t}", f"## Event\n{ev.get('title')}\n{ev.get('url') or ''}"]
    x = ev.get("extra", {})
    if x.get("summary") and ev["source"] != "sec": parts.append(f"{'The question' if ev['source'] == 'reading' else 'News summary'}: {x['summary']}")
    if ev["source"] == "sec" and ev.get("url") and "@" in sec_ua:
        try: parts.append("## The filing (main document)\n" + filing_text(ev["url"], sec_ua))
        except Exception as e: parts.append(f"## The filing\n(could not fetch: {e})")
    parts.append("## The numbers rule's view\n" + fmt_numbers(rule_numbers(repo, t)))
    if alpaca[0]:
        parts.append("## Price context\n" + price_context(t, *alpaca))
        heads = [f"{n.get('created_at', '')[:10]} {n.get('headline', '')}" for n in market.recent_news(t, *alpaca)]
        parts.append("## Recent headlines\n" + ("\n".join(heads) or "(none)"))
    parts.append("## Bond market (background only)\n" + bond_context())
    parts.append("## Our history with this company\n" + history(repo, t))
    top = ", ".join(f"{k} {v:.1%}" for k, v in sorted(w.items(), key=lambda kv: -kv[1]))
    parts.append(f"## Portfolio\nCore holdings: {top or 'unknown'}\nOpen calls on: "
                 f"{', '.join(sorted(universe.open_call_tickers(repo))) or 'none'}")
    return "\n\n".join(parts)
