"""The fund on one page: writes Quantin.html, which opens with a double-click. No server, no internet, no Claude.

Every refresh rewrites it from the records in paper/, lab/ and desk/. It shows what those files say and calculates
nothing new beyond simple ratios. Run by hand: `python -m quantin page`.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

import pandas as pd

from .watch.settings import file_key

OUT = Path("Quantin.html")
PORTS = (("core", "Quantin's rule", "v6"), ("sp500", "S&P 500", "sp500"), ("top100", "100 largest, no rule", "top100"))
LAB = (("v6", "Core rule v6 (the fund)", "v6"), ("brake", "v6 with a brake", "v6-dash"), ("withbot", "v6 with the Bitcoin bot", "v6-dot"), ("sp500", "S&P 500", "sp500"), ("eight", "Eight", "eight"), ("gurus", "Investor-backed", "gurus"), ("mega8", "8 largest", "mega8"))
LAB_SAYS = {"v6": "The frozen rule the paper fund follows", "brake": "v6, with part of it in Treasury bills after a month when the market swung more than usual. Joins on 4 Jan 2027 at v6's value",
            "withbot": "v6, with up to 20% of the fund in Bitcoin when the bot holds it. Joins on 4 Jan 2027 at v6's value",
            "sp500": "The benchmark, dividends included",
            "eight": "v6's list, sales growing 5%+ a year, the 8 largest, equal money",
            "gurus": "v6's list, only names two or more of 87 famous investors hold at 3%+", "mega8": "The 8 largest companies, no other rule, equal money"}
SHOW = 10


def _rows(f: str) -> list[dict]:
    return list(csv.DictReader(open(f))) if Path(f).exists() else []


def day(d) -> str:
    d = pd.Timestamp(d); return f"{d.day} {d:%b %Y}"


def pct(x: float, digits: int = 1) -> str:
    return f"{x:+.{digits}%}".replace("-", "\u2212")


def money(x: float) -> str:
    return f"${x:,.0f}"


def e(x) -> str:
    return escape(str(x), quote=True)


def table(head: list[str], rows: list[list[str]], cls: str = "", num: tuple = ()) -> str:
    """Cells are ready HTML; escape them first."""
    n = lambda i: ' class="n"' if i in num else ""
    return (f'<div class="scroll"><table class="{cls}"><thead><tr>' + "".join(f"<th{n(i)}>{h}</th>" for i, h in enumerate(head)) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td{n(i)}>{c}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows) + "</tbody></table></div>")


def swatch(c: str) -> str:
    """The colour key of a line. A version of another rule keeps that rule's colour, dashed or dotted."""
    hue, _, cut = c.partition("-"); v = f"var(--{hue})"; on, off = {"dash": (4, 6), "dot": (2, 4)}.get(cut, (0, 0)); return f"background:repeating-linear-gradient(90deg,{v} 0 {on}px,transparent {on}px {off}px)" if cut else f"background:{v}"


def chart(cid: str, label: str, dates: list[str], series: list[tuple[str, str, list]], unit: str) -> str:
    """series: (name, colour role, values). The script at the bottom of the page draws it."""
    data = dict(label=label, dates=dates, unit=unit, series=[dict(name=n, color=f"var(--{c.partition('-')[0]})", dash={"dash": "6 4", "dot": "2 4"}.get(c.partition("-")[2], ""), values=v) for n, c, v in series])
    legend = "".join(f'<span><i style="{swatch(c)}"></i>{e(n)}</span>' for n, c, _ in series)
    show = (lambda v: "" if v is None else (pct(v / 100) if unit == "pct" else f"${v:,.2f}"))
    rows = [[e(day(d))] + [show(v[i]) for _, _, v in series] for i, d in list(enumerate(dates))[::-1][:60]]
    return (f'<div class="legend">{legend}</div><div class="chart" id="{cid}"></div><script type="application/json" id="{cid}-data">{json.dumps(data).replace("</", "<" + chr(92) + "/")}</script>'
            f'<details><summary>Show the numbers</summary>{table(["Date"] + [e(n) for n, _, _ in series], rows, num=tuple(range(1, len(series) + 1)))}</details>')


# ---------------------------------------------------------------- sections
def lead(st: dict) -> str:
    dep = st["deposited"]; v = {p: st["ports"][p]["value"] for p, _, _ in PORTS}; g = {p: v[p] / dep - 1 for p in v}
    gap = round(100 * (g["core"] - g["sp500"]), 1)
    head = "The fund is level with the S&amp;P 500" if gap == 0 else f"The fund is {abs(gap):.1f} points {'ahead of' if gap > 0 else 'behind'} the S&amp;P 500"
    return (f"<h1>{head}</h1><p class='say'>{money(dep)} of weekly deposits since {day(st['started'])} is now worth <b>{money(v['core'])}</b> ({pct(g['core'])}). "
            f"The same money in the S&amp;P 500 would be {money(v['sp500'])} ({pct(g['sp500'])}). This is paper money.</p>")


def history() -> str:
    h = pd.read_csv("paper/history.csv").drop_duplicates("date", keep="last")
    s = [(n, c, [round(100 * (x / d - 1), 3) for x, d in zip(h[p], h.deposited)]) for p, n, c in PORTS]
    return f"<h2>Gain on the money put in</h2>{chart('fund', 'Gain on deposits: the fund, the S&P 500 and the 100 largest companies', list(h.date), s, 'pct')}"


def status(r: dict | None) -> str:
    if not r: return "no numbers"
    k = int(float(r["failed_checks_in_row"] or 0))
    if r["rule_passes"] == "True": return "Passes"
    if k == 0: return "Misses the test, kept because sales and cash still grow"
    return f"Missed the last {'check' if k == 1 else str(k) + ' checks'}, sold after 4"


def holdings(st: dict) -> str:
    num = {r["ticker"]: r for r in _rows("desk/rule_numbers.csv")}; w = sorted(st["ports"]["core"]["weights"].items(), key=lambda kv: -kv[1]); top = w[0][1]
    rows = [[f"<b>{e(t)}</b> <span class='q'>{e(str((num.get(t) or {}).get('co_name', '')).split(' /')[0].title()[:38])}</span>",
             f"<span class='bar'><i style='width:{100 * x / top:.1f}%'></i></span>{x:.1%}", e(status(num.get(t)))] for t, x in w]
    checked = next((r["check_date"] for r in num.values()), None); ok = sum((num.get(t) or {}).get("rule_passes") == "True" for t, _ in w)
    more = f"<button type='button' class='more' data-table='hold' data-keep='{SHOW}'>Show all {len(w)}</button>" if len(w) > SHOW else ""
    return (f"<h2>What it holds</h2><p>{len(w)} companies, more money in the bigger ones" + (f". {ok} passed every test at the last check, on {day(checked)}." if checked else ".")
            + f"</p><div id='hold'>{table(['Company', 'Share of the fund', 'Against the rule'], rows, 'hold')}</div>{more}")


def next_dates(st: dict, today: date) -> str:
    from . import paper
    items = [(paper._next_check(st["last"]), "Half-yearly check: the rule buys and sells")]
    made, d = st.get("deposits_made", 0), pd.Timestamp(st["last"])
    fri = d - pd.Timedelta(days=d.weekday()) + pd.Timedelta(days=4)
    while str(fri)[:10] <= st.get("week_done", "") or fri < d or made >= paper.deposits_due(st["started"], fri): fri += pd.Timedelta(days=7)
    items.append((str(fri)[:10], f"Next deposit of {money(json.loads(Path('paper/config.json').read_text())['weekly_deposit'])}"))
    done = {r["id"] for r in _rows("desk/resolutions.csv")}
    items += [(c["resolves_by"], f"Call {c['id']} on {c['ticker']} is settled") for c in _rows("desk/calls.csv") if c["id"] not in done]
    return "<h2>Coming up</h2><dl>" + "".join(f"<dt>{day(d)}</dt><dd>{e(t)}</dd>" for d, t in sorted(items)) + "</dl>"


def lab() -> str:
    out = "<h2>Rules racing from the same day</h2>"
    f = Path("lab/history.csv"); from .lab import START
    if not f.exists():
        return out + f"<p>These rules start level at the close of {day(START)}. Nothing about them can be changed after that, so the race can't be fitted to the past.</p>" + table(["Rule", "What it does"], [[e(n), e(LAB_SAYS[k])] for k, n, _ in LAB])
    h = pd.read_csv(f); last = h.ffill().iloc[-1]; n = len(h) - 1; w = json.loads(Path("lab/state.json").read_text())["ports"]
    rows = []
    for k, name, c in LAB:
        s = h[k].dropna() if k in h else pd.Series(dtype=float)
        if s.empty: rows.append([e(name), "not yet" if k in ("brake", "withbot") else "not running", "", "", e(LAB_SAYS[k])]); continue
        own = sorted(w.get(k, {}).get("weights", {}).items(), key=lambda kv: -kv[1])
        rows.append([f"<i class='key' style='{swatch(c)}'></i>{e(name)}", f"${last[k]:.2f}", "" if k == "sp500" else pct((last[k] - last["sp500"]) / 100),
                     pct((s / s.cummax() - 1).min()), e(LAB_SAYS[k]) + (f"<div class='q'>{dict(own).get('BIL', dict(own).get('Bitcoin', 0)):.0%} in {'Treasury bills' if k == 'brake' else 'Bitcoin'} now, the rest like v6</div>" if k in ("brake", "withbot") else f"<div class='q'>{e(', '.join(t for t, _ in own[:8]))}{' and ' + str(len(own) - 8) + ' more' if len(own) > 8 else ''}</div>" if k != "sp500" else "")])
    out += f"<p>$100 in each rule from the close of {day(START)}, after {n} trading day{'s' if n != 1 else ''}. Under 250 days says nothing; three years says something.</p>"
    if n >= 2: out += chart("lab", "Growth of 100 dollars in each rule", list(h.date.astype(str).str[:10]), [(name, c, [None if pd.isna(x) else round(float(x), 3) for x in h[k]]) for k, name, c in LAB if k in h and h[k].notna().any()], "usd")
    return out + table(["Rule", "$100 is now", "Against S&amp;P", "Worst fall", "What it does and holds"], rows, num=(1, 2, 3))


def calls(end: str) -> str:
    from . import core, desk
    c = desk._read(desk.CALLS, desk.CALL_FIELDS); out = "<h2>Calls against the numbers</h2>"
    if not c: return out + "<p>None yet.</p>"
    res = {r["id"]: r for r in desk._read(desk.RES, desk.RES_FIELDS)}
    ms = desk.market_scores(c, core.daily_prices({x["ticker"] for x in c}, min(x["made"] for x in c), end), desk._spy()).set_index("id"); rows = []
    for x in c[::-1]:
        rel = ms.loc[x["id"]].rel; so = "no price yet" if rel is None or pd.isna(rel) else pct(rel)
        end_ = (("Came true" if res[x["id"]]["came_true"] == "1" else "Did not happen") if x["id"] in res else f"Due {day(x['resolves_by'])}")
        rows.append([f"<b>{e(x['action'].title())} {e(x['ticker'])}</b><div class='q'>{e(x['id'])}, {day(x['made'])}</div>", f"{float(x['probability']):.0%}",
                     f"{e(x['prediction'])}<details><summary>Why</summary><p>{e(x['thesis'])}</p></details>", so, e(end_)])
    return out + (f"<p>The desks write down dated calls and get scored. They have no power over the money yet: that takes 10 finished calls, at least 60% right, and your yes. Finished so far: {int(ms.complete.sum())}.</p>"
                  + table(["Call", "How sure", "What should happen", "Stock against S&amp;P", "Result"], rows, "calls", num=(1, 3)))


def prose(md: str) -> str:
    """The little Markdown the council writes, as safe HTML."""
    out, ul, pre = [], [], []
    def flush():
        if ul: out.append("<ul>" + "".join(f"<li>{x}</li>" for x in ul) + "</ul>"); ul.clear()
        if pre: out.append("<pre>" + "\n".join(pre) + "</pre>"); pre.clear()
    for line in md.splitlines():
        s = e(line.strip()); s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s); s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"<a href='\2' target='_blank' rel='noopener'>\1</a>", s)
        if s.startswith("|"):
            if ul: flush()
            pre.append(s); continue
        if pre: flush()
        if re.match(r"[-*] ", s): ul.append(s[2:]); continue
        flush()
        if s.startswith("#"): out.append(f"<h4>{s.lstrip('#').strip()}</h4>")
        elif s: out.append(f"<p>{s}</p>")
    flush(); return "".join(out)


def deliberation(f: Path) -> dict:
    """One saved council discussion, taken apart into its seats."""
    t = f.read_text(errors="replace"); grab = lambda k: (re.search(rf"^\*\*{k}:\*\* (.*)$", t, re.M) or [None, ""])[1]
    talk = t.split("\n<details><summary>Case file")[0]; seats = []
    for m in re.finditer(r"^## (Analyst|Red team|Risk officer|CIO|Prosecutor|Defender|Judge)\n(.*?)(?=^## (?:Analyst|Red team|Risk officer|CIO|Prosecutor|Defender|Judge)\n|^---$|\Z)", talk, re.M | re.S):
        seats.append((m[1], re.sub(r"```json.*?```", "", m[2], flags=re.S).strip()))
    return dict(when=f.name[:10], ticker=(re.search(r"^# Council: (\S+)", t) or [None, "?"])[1], title=(re.search(r"^# Council: \S+ - (.*)$", t, re.M) or [None, ""])[1],
                outcome=grab("Outcome"), summary=grab("Summary"), ruling=grab("CIO ruling"), seats=seats)


def news_desk() -> str:
    from . import news
    f = Path("news/state.json"); out = "<h2>News desk</h2>"
    say = (f"<p>When bad news hits one of the {news.TOP} largest companies, it decides: a passing scare, or a lasting problem? It buys scares ({100 * news.BUY:g}% of the fund each) and shorts problems ({100 * news.SHORT:g}% each), "
           f"if it is at least {news.SURE:.0%} sure. Trades last six months. Paper money, kept next to the fund.</p>")
    if not f.exists(): return out + say + "<p>It starts at the next refresh.</p>"
    st = json.loads(f.read_text()); v = _rows("news/verdicts.csv"); by = {t["id"]: t for t in st["trades"]}; n = lambda x: "" if x is None else pct(x); done = [m for m in st["marks"] if m["done"]]; rows = []
    for x in v[::-1][:25]:
        t = by.get(x["id"], {}); what = {"buy": "Buy", "short": "Short"}.get(x["action"], "No trade")
        state = (e(t["status"][:1].upper() + t["status"][1:]) + (f": {e(t['why'])}" if t.get("why") else "")) if t else e(x["note"][:1].upper() + x["note"][1:])
        rows.append([f"<b>{e(x['ticker'])}</b><div class='q'>{day(x['made'][:10])}</div>", f"{e(x['verdict'].title())}, {float(x['sure']):.0%} sure<div class='q'>{e(x['news'])}</div><details><summary>Why</summary><p>{e(x['why'])}</p><p>Wrong if: {e(x['wrong_if'])}</p><p class='q'>Ruled by: {e(x['judge'])}</p></details>",
                     f"<b>{what}</b><div class='q'>{state}</div>", n(t.get("now")), n(t.get("sp")), n(t.get("rel"))])
    left = news.waiting()
    add = round(st["with_desk"] - st["fund"], 2)
    out += say + f"<p>$100 in the fund since {day(st['started'])} is now ${st['fund']:.2f} without the desk and <b>${st['with_desk']:.2f}</b> with it ({'level' if not add else pct(add / 100, 2)}). Finished rulings: {len(done)}, right: {sum(m['right'] for m in done)}.</p>"
    out += table(["Company", "Ruling", "Trade", "Stock", "S&amp;P 500", "For us"], rows, "calls", num=(3, 4, 5)) if rows else "<p>No rulings yet.</p>"
    return out + (f"<p>Waiting for a ruling: {e(', '.join(w['ticker'] for w in left))}." + ("" if file_key() else " The judge needs the AI key.") + "</p>" if left else "")


def bitcoin_bot() -> str:
    from . import bot
    st, f = bot.load(), Path("bot/history.csv"); out = "<h2>Bitcoin bot</h2>"
    out += (f"<p>It follows Bitcoin's trend with {money(bot.CASH)} of paper money. Every night it asks twelve yes-or-no questions about the price. The more yeses, the more Bitcoin it holds; the wilder the price swings, the less. The rest is cash.</p>")
    test = ("<p class='q'>Tested on 2024 to 2026 it made 47% after costs, with a worst fall of 22%. Holding Bitcoin made 16% with a fall of 65%; the S&amp;P 500 made 58%. But nearly all of the 47% came from one position opened in January 2023: "
            "starting in April 2024 it would have made 10%. A fair guess from here is about 7% a year, with one chance in three of losing money over three years.</p>")
    if not st or not f.exists(): return out + "<p>It starts at the next refresh.</p>" + test
    h = pd.read_csv(f); x = h.iloc[-1]; n = len(st["answers"]); t = _rows("bot/trades.csv"); note = f" {e(st['locked'].capitalize())}: it will not buy." if st["locked"] else f" {e(str(x.note).capitalize())}." if isinstance(x.note, str) and x.note else ""
    out += (f"<p>{money(bot.CASH)} since {day(st['started'])} is now <b>{money(x.value)}</b> ({pct(x.value / bot.CASH - 1)}). Bitcoin held all the time: {money(x.held)}. "
            f"It has <b>{x.share:.0%}</b> in Bitcoin, because {'no answer is' if not x.yes else f"{int(x.yes)} of {n} answers {'is' if x.yes == 1 else 'are'}"} yes.{note}</p>")
    if len(h) >= 2:
        from . import paper
        spy = paper._spy(); s = spy.reindex(spy.index.union(pd.to_datetime(h.day))).ffill()[pd.to_datetime(h.day)]
        out += chart("bot", "Gain of the bot, of holding Bitcoin and of the S&P 500", list(h.day), [("Bitcoin bot", "bot", [round(100 * (v / bot.CASH - 1), 3) for v in h.value]), ("Bitcoin held", "btc", [round(100 * (v / bot.CASH - 1), 3) for v in h.held]), ("S&P 500", "sp500", [round(100 * (v / s.iloc[0] - 1), 3) for v in s])], "pct")
    rows = [[day(r["time"][:10]), f"{'Bought' if r['side'] == 'buy' else 'Sold'} {money(float(r['dollars']))}", money(float(r["price"])), f"{float(r['share_after']):.0%}", e(r["why"][:1].upper() + r["why"][1:])] for r in t[::-1][:12]]
    out += table(["Date", "Trade", "Bitcoin at", "In Bitcoin after", "Why"], rows, num=(2, 3)) if rows else "<p>No trades yet.</p>"
    return out + f"<details><summary>The twelve questions</summary>{table(['Question', 'Now'], [[e(q), 'Yes' if a else 'No'] for q, a in st['answers'].items()])}</details>" + test


def council() -> str:
    fs = sorted(Path("desk/deliberations").glob("*.md"), reverse=True)[:10]
    out = "<h2>The council</h2><p>An analyst makes the case, a red team attacks it, a risk officer sizes it, the CIO rules. "
    if not fs: return out + f"{'No discussions yet.' if file_key() else 'It has not met yet: it needs an AI key.'}</p>"
    out += "Its calls are scored like the desks' and have no power over the money yet.</p>"
    for d in map(deliberation, fs):
        verdict = {"buy": "Bought", "short": "Shorted"}.get((re.match(r"news: \S+ \w+, (\w+)", d["outcome"]) or [None, ""])[1], "No trade") if d["outcome"].startswith("news:") else "Call written" if "CALL" in d["outcome"] else "No call"
        out += (f"<details class='talk'><summary><b>{e(d['ticker'])}</b> {day(d['when'])}. {verdict}. {e(d['summary'][:220])}</summary><p class='q'>{e(d['title'])}</p>" + (f"<p><b>Ruling.</b> {e(d['ruling'])}</p>" if d["ruling"] else "")
                + "".join(f"<h3>{e(s)}</h3>{prose(m) or '<p>No memo.</p>'}" for s, m in d["seats"]) + "</details>")
    return out


def filings(st: dict, today: date) -> str:
    rows = [r for r in _rows("desk/inbox.csv") if r["filed"] >= (today - timedelta(days=30)).isoformat() and r["level"] != "routine"]; held = st["ports"]["core"]["weights"]
    out = "<h2>New filings</h2>"
    if not rows: return out + "<p>Nothing yet. The list fills up at the next refresh.</p>"
    order = sorted(rows, key=lambda r: r["filed"], reverse=True); s = [r for r in order if r["level"] == "serious"]; k = [r for r in order if r["level"] != "serious"]
    line = lambda r: [day(r["filed"]), f"<b>{e(r['ticker'])}</b>{' <span class=q>held</span>' if r['ticker'] in held else ''}", f"{e(r['what'][:1].upper() + r['what'][1:])} <a href='{e(r['url'])}' target='_blank' rel='noopener'>{e(r['form'])}</a>"]
    out += f"<p>What the companies it follows told the SEC in the last 30 days, sorted by fixed rules. Nobody has read these yet.</p><h3>Serious ({len(s)})</h3>"
    out += table(["Filed", "Company", "What"], [line(r) for r in s[:15]]) if s else "<p>None.</p>"
    return out + f"<details><summary>Worth a look ({len(k)})</summary>{table(['Filed', 'Company', 'What'], [line(r) for r in k[:60]])}</details>"


def candidates() -> str:
    c = _rows("desk/candidates.csv")
    if not c: return ""
    by = lambda s: [r for r in c if r["status"] == s]; says = {"call": "Own", "watch": "Watching", "pass": "Passed on"}
    rows = [[f"<b>{e(r['ticker'])}</b> <span class='q'>{e(r['company'])}</span>", says[k], e(r["note"])] for k in says for r in by(k)]
    left = by("unread")
    return (f"<h2>Fast growers being read</h2><p>{len(c)} companies fit the profile. {len(c) - len(left)} read so far.</p>" + (table(["Company", "Verdict", "Why"], rows) if rows else "")
            + (f"<p class='q'>Still to read: {e(', '.join(r['ticker'] for r in left))}.</p>" if left else ""))


def last_run(log: str = "logs/refresh.log") -> tuple[str, list[str]]:
    """When the latest refresh started, and the problems it logged."""
    if not Path(log).exists(): return "", []
    L = Path(log).read_text(errors="replace").splitlines(); i = max((k for k, x in enumerate(L) if x.endswith("Refresh started")), default=None)
    if i is None: return "", []
    bad = [x[16:].strip() for x in L[i:] if ("failed" in x.lower() or "could not" in x.lower()) and "attempt" not in x]
    return L[i][:16], bad


def machine(st: dict, today: date) -> str:
    from . import refresh, topup
    when, bad = last_run(); sh = str(topup.last_sharadar_day())
    lapsed = topup.FILE.exists() and sh < st["last"]; acc = refresh.accounts_date(); inbox = _rows("desk/inbox.csv"); live = bool(file_key())
    ok, off, bad_ = "<span class='ok'>\u2713 Running</span>", "<span class='off'>\u25cb Off</span>", "<span class='bad'>\u25b2 Problem</span>"
    old = (today - date.fromisoformat(st["last"])).days > 5
    rows = [["You", "Decide when real money is used", "Not yet"],
            ["Numbers rule", "Picks what the fund holds, twice a year", ok],
            ["Rule race", "Runs rival rules next to it from the same day", ok if Path("lab/history.csv").exists() else "<span class='off'>\u25cb Starts at the next close</span>"],
            ["Red-flag desk", "Names stocks to avoid", "Calls by hand, no power yet"], ["Undercurrents desk", "Names stocks to own", "Calls by hand, no power yet"],
            ["Filing listener", f"Reads new SEC filings after every refresh", ok if inbox else "<span class='off'>\u25cb Starts at the next refresh</span>"],
            ["News desk", "Buys scares and shorts lasting problems, on paper", ok if live and Path("news/state.json").exists() else off + "<div class='q'>needs an AI key to rule by itself</div>"],
            ["Bitcoin bot", "Follows Bitcoin's trend with its own paper money, one decision a night", ok if Path("bot/history.csv").exists() else "<span class='off'>\u25cb Starts at the next refresh</span>"],
            ["Council", "Analyst, red team, risk officer and CIO argue over each serious event", ok if live else off + "<div class='q'>needs an AI key</div>"],
            ["Prices", f"{'Free ones from Yahoo since ' + day(sh) + ', because Sharadar has lapsed' if lapsed else 'Sharadar'}. Latest: {day(st['last'])}", bad_ if old else ok],
            ["Company accounts", f"From the SEC, updated every 30 days. Last: {day(acc)}", ok if (today - date.fromisoformat(acc)).days <= 45 else bad_]]
    note = f"<p>Last run: {e(day(when[:10]) + when[10:]) if when else 'none'}. " + ("No problems." if not bad else f"{len(bad)} problem{'s' if len(bad) > 1 else ''}:</p><ul>" + "".join(f"<li>{e(b[:220])}</li>" for b in bad[:6]) + "</ul><p>") + "</p>"
    return "<h2>Who does what, and is it working</h2>" + table(["Part", "Job", "Now"], [[f"<b>{a}</b>", b, c] for a, b, c in rows]) + note


CSS = """
:root{color-scheme:light;--page:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--axis:#c2c2c2;--wash:#f4f4f4;--good:#006c10;--bad:#b52a2b;
--v6:#257de0;--sp500:#f47230;--eight:#00b894;--gurus:#f2a600;--mega8:#ee7fac;--top100:#6a4ce2;--bot:#6a4ce2;--btc:#00b894}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--wash:#242424;--good:#53c556;--bad:#f07f7f;
--v6:#338ced;--sp500:#e76624;--eight:#00a888;--gurus:#d28e05;--mega8:#e24d8b;--top100:#9887ef;--bot:#9887ef;--btc:#00a888}}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1080px;margin:0 auto;padding:28px 24px 72px}header{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;color:var(--ink2);margin-bottom:28px}header b{color:var(--ink)}
h1{font-size:clamp(26px,4vw,38px);line-height:1.15;font-weight:650;letter-spacing:-.015em;margin:0 0 10px;text-wrap:balance}h2{font-size:19px;font-weight:650;margin:0 0 6px}h3{font-size:15px;margin:16px 0 4px}
p{margin:0 0 12px;max-width:68ch}.say{font-size:17px}section{border-top:1px solid var(--grid);padding:24px 0 0;margin:32px 0 0}.two{display:grid;grid-template-columns:minmax(0,1fr) 260px;gap:40px}
.warn{background:var(--wash);padding:10px 14px;border-radius:6px;margin-bottom:20px}.q{color:var(--ink2);font-size:13.5px;font-weight:400}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;margin:6px 0 12px}th{text-align:left;font-weight:500;color:var(--ink2);font-size:13.5px;padding:6px 14px 6px 0;border-bottom:1px solid var(--axis);white-space:nowrap}
td{padding:8px 14px 8px 0;border-bottom:1px solid var(--grid);vertical-align:top}th.n,td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}td p{margin:6px 0}
.hold td:nth-child(2){white-space:nowrap;font-variant-numeric:tabular-nums}.bar{display:inline-block;width:120px;height:8px;margin-right:10px;vertical-align:middle}.bar i{display:block;height:8px;background:var(--v6);border-radius:0 4px 4px 0}
.calls td:nth-child(1),.calls td:nth-child(5){white-space:nowrap}.talk{border-bottom:1px solid var(--grid);padding:8px 0}.talk summary{color:var(--ink);max-width:80ch}.talk h3{margin:18px 0 4px}h4{font-size:14px;margin:12px 0 2px}pre{overflow-x:auto;font-size:12.5px;background:var(--wash);padding:8px;border-radius:6px}
.hide{display:none}.more,summary{color:var(--ink);cursor:pointer;font:inherit;font-size:14px}.more{background:none;border:1px solid var(--axis);border-radius:6px;padding:6px 12px}summary{color:var(--ink2);padding:4px 0}
.more:focus-visible,summary:focus-visible,svg:focus-visible,a:focus-visible{outline:2px solid var(--v6);outline-offset:2px}a{color:inherit}
dl{margin:8px 0;display:grid;gap:10px}dt{color:var(--ink2);font-size:13.5px}dd{margin:-10px 0 0}.legend{display:flex;flex-wrap:wrap;gap:4px 18px;color:var(--ink2);font-size:13.5px;margin:4px 0 8px}
.legend i,.key,.tip i{display:inline-block;width:14px;height:2px;border-radius:1px;margin-right:7px;vertical-align:middle}.key{height:3px}.chart{position:relative}.chart svg{display:block;width:100%;outline-offset:4px}.chart text{fill:var(--ink2);font-size:12px;font-variant-numeric:tabular-nums}
.tip{position:absolute;top:0;background:var(--page);border:1px solid var(--axis);border-radius:6px;padding:8px 10px;font-size:13px;pointer-events:none;white-space:nowrap;box-shadow:0 2px 10px rgba(0,0,0,.12)}.tip b{font-variant-numeric:tabular-nums}.tip span{color:var(--ink2);margin-left:6px}
.ok{color:var(--good)}.bad{color:var(--bad)}.off{color:var(--ink2)}ul{margin:0 0 12px;padding-left:20px}
@media (max-width:760px){.two{grid-template-columns:minmax(0,1fr);gap:24px}.bar{width:64px}main{padding:20px 16px 56px}}
@media print{.more,details>summary{display:none}}
"""

JS = r"""
const NS='http://www.w3.org/2000/svg',mk=(n,a,p)=>{const x=document.createElementNS(NS,n);for(const k in a)x.setAttribute(k,a[k]);if(p)p.appendChild(x);return x};
const fmt={pct:v=>(v>0?'+':v<0?'\u2212':'')+Math.abs(v).toFixed(1)+'%',usd:v=>'$'+v.toFixed(2)},tick={pct:v=>(v>0?'+':v<0?'\u2212':'')+Math.abs(+v.toFixed(2))+'%',usd:v=>'$'+(+v.toFixed(2))};
const dm=d=>new Date(d).toLocaleDateString('en-GB',{day:'numeric',month:'short',timeZone:'UTC'}),dl=d=>new Date(d).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
document.querySelectorAll('.chart').forEach(box=>{
 const d=JSON.parse(document.getElementById(box.id+'-data').textContent),t=d.dates.map(x=>Date.parse(x+'T00:00:00Z')),svg=mk('svg',{role:'img','aria-label':d.label,tabindex:0},box),tip=document.createElement('div');
 tip.className='tip';tip.hidden=true;box.appendChild(tip);let at=-1,X,Y,W,H,m,cross;
 const all=d.series.flatMap(s=>s.values).filter(v=>v!==null);let lo=Math.min(...all),hi=Math.max(...all);if(d.unit==='pct'){lo=Math.min(lo,0);hi=Math.max(hi,0)}if(hi-lo<1e-9)hi=lo+1;
 const raw=(hi-lo)/4,p=10**Math.floor(Math.log10(raw)),step=[1,2,5,10].map(k=>k*p).find(k=>k>=raw);lo=Math.floor(lo/step)*step;hi=Math.ceil(hi/step)*step;
 function draw(){svg.replaceChildren();W=box.clientWidth;H=Math.round(Math.max(220,Math.min(330,W*.42)));m={l:48,r:14,t:10,b:26};svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.style.height=H+'px';
  X=v=>t.length<2?(m.l+W-m.r)/2:m.l+(v-t[0])/(t[t.length-1]-t[0])*(W-m.l-m.r);Y=v=>H-m.b-(v-lo)/(hi-lo)*(H-m.t-m.b);
  for(let v=lo;v<=hi+step/1e6;v+=step){const z=Math.abs(v)<step/1e6;mk('line',{x1:m.l,x2:W-m.r,y1:Y(v),y2:Y(v),stroke:z&&d.unit==='pct'?'var(--axis)':'var(--grid)'},svg);mk('text',{x:m.l-8,y:Y(v)+4,'text-anchor':'end'},svg).textContent=tick[d.unit](z?0:v)}
  const n=Math.min(t.length,Math.max(2,Math.floor(W/130)));for(let i=0;i<n;i++){const v=t[0]+(t[t.length-1]-t[0])*(n>1?i/(n-1):0);mk('text',{x:X(v),y:H-6,'text-anchor':i===0?'start':i===n-1?'end':'middle'},svg).textContent=dm(v)}
  cross=mk('line',{y1:m.t,y2:H-m.b,stroke:'var(--axis)',visibility:'hidden'},svg);
  d.series.forEach(s=>{let q='';s.values.forEach((v,i)=>{if(v!==null)q+=(q&&s.values[i-1]!==null?'L':'M')+X(t[i]).toFixed(1)+' '+Y(v).toFixed(1)});mk('path',{d:q,fill:'none',stroke:s.color,'stroke-width':2,'stroke-linejoin':'round','stroke-linecap':s.dash?'butt':'round','stroke-dasharray':s.dash||'none'},svg)});
  d.series.forEach(s=>{const i=s.values.length-1;if(s.values[i]!==null)mk('circle',{cx:X(t[i]),cy:Y(s.values[i]),r:4,fill:s.color,stroke:'var(--page)','stroke-width':2},svg)})}
 function show(i){at=i;const x=X(t[i]);cross.setAttribute('x1',x);cross.setAttribute('x2',x);cross.setAttribute('visibility','visible');tip.replaceChildren();const h=document.createElement('div');h.textContent=dl(t[i]);tip.appendChild(h);
  d.series.map(s=>({s,v:s.values[i]})).filter(r=>r.v!==null).sort((a,b)=>b.v-a.v).forEach(({s,v})=>{const r=document.createElement('div'),k=document.createElement('i'),b=document.createElement('b'),n=document.createElement('span');k.style.background=s.color;b.textContent=fmt[d.unit](v);n.textContent=s.name;r.append(k,b,n);tip.appendChild(r)});
  tip.hidden=false;const w=tip.offsetWidth;tip.style.left=Math.max(0,Math.min(W-w,x+12+w>W?x-w-12:x+12))+'px'}
 const hide=()=>{at=-1;tip.hidden=true;cross.setAttribute('visibility','hidden')};
 svg.addEventListener('pointermove',ev=>{const x=ev.clientX-svg.getBoundingClientRect().left;let b=0;t.forEach((v,i)=>{if(Math.abs(X(v)-x)<Math.abs(X(t[b])-x))b=i});show(b)});svg.addEventListener('pointerleave',hide);svg.addEventListener('blur',hide);
 svg.addEventListener('focus',()=>show(t.length-1));svg.addEventListener('keydown',ev=>{const k={ArrowLeft:-1,ArrowRight:1}[ev.key];if(k){ev.preventDefault();show(Math.max(0,Math.min(t.length-1,at+k)))}});
 draw();new ResizeObserver(()=>{if(box.clientWidth!==W){draw();hide()}}).observe(box)});
document.querySelectorAll('.more').forEach(b=>{const r=[...document.querySelectorAll('#'+b.dataset.table+' tbody tr')].slice(+b.dataset.keep),was=b.textContent;const set=o=>{r.forEach(x=>x.classList.toggle('hide',!o));b.textContent=o?'Show fewer':was;b.setAttribute('aria-expanded',o)};set(false);b.addEventListener('click',()=>set(b.getAttribute('aria-expanded')!=='true'))});
"""


def write(out: Path = OUT, today: date | None = None) -> Path:
    """Build the page. One broken section never takes the others down."""
    today = today or date.today(); st = json.loads(Path("paper/state.json").read_text()); age = (today - date.fromisoformat(st["last"])).days
    def part(f, *a) -> str:
        try: return f(*a)
        except Exception as x: return f"<p class='q'>This section could not be built ({e(type(x).__name__)}: {e(x)}).</p>"
    warn = f"<p class='warn'>Prices are {age} days old. The numbers below are from {day(st['last'])}.</p>" if age > 5 else ""
    sec = lambda x: f"<section>{x}</section>" if x else ""
    body = (f"<header><b>Quantin</b><span>Prices to {day(st['last'])}. Page written {datetime.now():%H:%M} on {day(today)}.</span></header>{warn}{part(lead, st)}"
            f"<section class='two'><div>{part(history)}</div><aside>{part(next_dates, st, today)}</aside></section>{sec(part(holdings, st))}{sec(part(news_desk))}{sec(part(bitcoin_bot))}{sec(part(lab))}{sec(part(calls, st['last']))}{sec(part(council))}"
            f"{sec(part(filings, st, today))}{sec(part(candidates))}{sec(part(machine, st, today))}")
    tmp = out.with_suffix(".part")
    tmp.write_text(f"<!DOCTYPE html>\n<html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Quantin</title><style>{CSS}</style></head><body><main>{body}</main><script>{JS}</script></body></html>\n", encoding="utf-8")
    tmp.replace(out); return out
