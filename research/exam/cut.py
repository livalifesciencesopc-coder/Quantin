"""Clean exam, step 2a: cut a yearly report down to the pages that matter (cover, five-year table, the three statements).

Works on the SEC's full submission text: the 10-K itself, the annual report attached to it (exhibit 13, where many large companies
kept their accounts) and, for 1997-2000, the short table of tagged figures (exhibit 27). Nothing is interpreted here.
"""
from __future__ import annotations

import html
import re

NUM = re.compile(r"\d[\d,]*\.?\d*")
WANT = {                                   # what each page must contain, and the words that mark its middle
    "income": (r"net\s+(?:income|earnings|\(?loss\)?)", [r"income\s+taxes", r"per\s+(?:common\s+)?share", r"(?:net\s+sales|revenues?|sales)\b", r"cost\s+of|costs\s+and\s+expenses|operating\s+expenses", r"before\s+(?:provision\s+for\s+)?income\s+taxes|before\s+taxes"], 6500),
    "balance": (r"total\s+assets", [r"total\s+current\s+liabilities", r"(?:share|stock)(?:holders|owners)['\u2019]?s?['\u2019]?\s+(?:equity|investment)|total\s+equity", r"cash\s+and\s+(?:cash\s+equivalents|equivalents|temporary)|cash\b", r"long[- ]term\s+(?:debt|obligations|borrowings)|notes\s+payable", r"inventor|receivable", r"retained\s+earnings|reinvested"], 8500),
    "cashflow": (r"operating\s+activities|(?:provided|used|generated)\s*(?:\([^)]{0,20}\)\s*)?(?:by|from|in|for)\s+(?:\(used\s+(?:in|by|for)\)\s+)?(?:continuing\s+)?operations|cash\s+(?:flows?\s+)?from\s+(?:continuing\s+)?operations", [r"investing|investments?\b", r"financing", r"depreciation", r"net\s+(?:income|earnings)", r"capital\s+expenditures|additions\s+to|purchases?\s+of\s+property|expenditures\s+for"], 6500),
}
FIVE = re.compile(r"selected\s+(?:consolidated\s+)?(?:historical\s+)?(?:consolidated\s+)?financial\s+(?:data|information|highlights)|(?:five|six|ten|eleven)[- ]year\s+(?:financial\s+)?(?:summary|review|comparison|selected)|(?:financial|historical)\s+summary", re.I)


def plain(raw: str) -> str:
    """Text of a document; table rows stay on one line."""
    if re.search(r"(?i)<html|<table|<p[ >]|<div", raw[:200000]):
        raw = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", raw); raw = re.sub(r"(?i)\s*\n\s*", " ", raw)
        raw = re.sub(r"(?i)</tr\s*>|<br\s*/?>|</p\s*>|</div\s*>|</h\d\s*>|</li\s*>", "\n", raw); raw = re.sub(r"(?i)</t[dh]\s*>", "  ", raw)
        raw = html.unescape(re.sub(r"<[^>]{0,3000}>", "", raw))
    else:
        raw = html.unescape(re.sub(r"</?(?:PAGE|TABLE|CAPTION|S|C|FN|F\d+|TEXT)\b[^>]*>", " ", raw))
    raw = raw.replace("\xa0", " ").replace("\r", "\n"); raw = re.sub(r"[ \t]{4,}", "   ", raw); raw = re.sub(r"([-=_.*\u2014])(?:\s?\1){3,}", " ", raw)
    lines = [l.strip() for l in raw.split("\n")]; lines = [re.sub(r"\s*([$)%])\s{1,3}", r"\1 ", l) for l in lines]
    return re.sub(r"\n{2,}", "\n", "\n".join(lines))


def documents(sub: str) -> list[tuple[str, str]]:
    """(type, raw text) for each document in a full submission that can hold accounts."""
    out = []
    for d in re.split(r"(?i)<DOCUMENT>", sub)[1:]:
        m = re.search(r"(?i)<TYPE>\s*([^\s<]+)", d[:2000]); kind = m[1].upper() if m else ""
        if re.match(r"10-?K|EX-13|EX-27|EX-99", kind):
            b = re.search(r"(?is)<TEXT>(.*?)(?:</TEXT>|\Z)", d); out.append((kind, b[1] if b else d))
    return out


def density(s: str) -> float:
    return sum(len(x) for x in NUM.findall(s) if len(x) > 2) / max(len(s), 1)


def page(text: str, what: str) -> tuple[float, str]:
    """The best window for one statement: (score, text)."""
    core, marks, size = WANT[what]; best = (0.0, ""); low = text.lower(); seen = -10 ** 9
    for m in re.finditer(core, low):
        if m.start() - seen < 600: continue                       # near the last try
        seen = m.start(); a = max(0, m.start() - int(size * (.45 if what == "balance" else .55 if what == "income" else .35))); w = low[a:a + size]
        d = density(w)
        if d < .05: continue
        hits = sum(bool(re.search(k, w)) for k in marks) / len(marks); score = hits + min(d, .30) * 1.5
        if re.search(r"consolidated\s+(?:condensed\s+)?(?:statements?|balance\s+sheets?)|statements?\s+of\s+(?:consolidated|income|earnings|operations|cash|financial)", w): score += .15
        if re.search(r"parent\s+company\s+only|pro\s*forma|quarterly|discontinued\s+operations\s+of", w): score -= .15
        if score > best[0] + .02: best = (score, text[a:a + size])
    return best


def five_year(text: str, size: int = 6000) -> str:
    best = (0.0, "")
    for m in FIVE.finditer(text):
        w = text[m.start():m.start() + size]; d = density(w[:4000])
        years = len(set(re.findall(r"\b(?:19|20)\d\d\b", w[:1500])))
        s = d + .03 * min(years, 6)
        if d > .05 and s > best[0]: best = (s, w)
    return best[1]


def cut(sub: str) -> dict:
    """The parts of a full submission worth reading."""
    docs = documents(sub); main = [(k, plain(t)) for k, t in docs if not k.startswith("EX-27")]; tagged = "\n".join(re.sub(r"[ \t]+", " ", t).strip()[:3500] for k, t in docs if k.startswith("EX-27"))[:7000]
    ten = next((t for k, t in main if k.startswith("10")), main[0][1] if main else ""); out = {"cover": ten[:5500], "tagged": tagged, "docs": [f"{k}:{len(t)}" for k, t in main][:12]}
    for what in WANT:
        best = max(((*page(t, what), k) for k, t in main), default=(0.0, "", ""), key=lambda x: x[0]); out[what] = best[1]; out[f"{what}_score"] = round(best[0], 2); out[f"{what}_from"] = best[2]
    out["five"] = max((five_year(t) for _, t in main), key=len, default="")
    return out


def size(c: dict) -> int:
    return sum(len(v) for v in c.values() if isinstance(v, str))
