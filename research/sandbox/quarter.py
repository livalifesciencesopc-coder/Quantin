"""One quarter of the continuous sandbox run (Dream-RSI): the bookkeeping on the Mac.

The run is one fund that starts with $1,000,000 on 31 March 2012 (quarter 1) and is carried,
without a reset, to 30 September 2026 (quarter 59). Each quarter:

  prepare  build that quarter's anonymised screen, cash in any holding that stopped trading,
           value the fund, and write the files the AI agents read (qNN/agent/)
  [agents] sector analysts shortlist from the whole market; the portfolio manager decides
           what to buy, hold and sell (their files come back into qNN/in/)
  apply    check the manager's orders, trade at that quarter's closing prices, save the state

Trades use dividend-adjusted closing prices on the quarter date, with no trading costs. A
holding that stops trading (takeover, bankruptcy, delisting) is turned into cash at its last
traded price. Nothing dated after the quarter is ever written into qNN/agent/.

State lives in data/sandbox/runs/<run>/: state.json, holdings.csv, ledger.csv, nav.csv,
notes.md (the manager's notes to itself), watch.csv (shortlisted but not bought).
Run from ~/quantin:
  python research/sandbox/quarter.py <run> prepare <q> [full|light]
  python research/sandbox/quarter.py <run> apply <q>
  python research/sandbox/quarter.py <run> status
"""
import csv
import datetime
import json
import os
import shutil
import subprocess
import sys

import duckdb

RUN, CMD = sys.argv[1], sys.argv[2]
BASE = f"data/sandbox/runs/{RUN}"
# per-run prompt versions (data/sandbox/runs/<run>/config.json), so passes can use different rulebooks
CFG = json.load(open(f"{BASE}/config.json")) if os.path.exists(f"{BASE}/config.json") else {}
SHORTLIST_PROMPT = CFG.get("shortlist", "shortlist_part_v4.md")
PM_PROMPT = CFG.get("pm", "pm_v2.md")
MAX_HOLDINGS = CFG.get("max_holdings", 20) or 10**6  # 0/null = no limit
NO_HOLD_LIMIT = MAX_HOLDINGS >= 10**6
START_CASH = 1_000_000.0
MAX_POSITION = CFG.get("max_position", 0.10)   # a purchase may not take a position above this share of the fund
PX = CFG.get("px", "data/_work/px_v2.parquet")
SCREEN_ROOT = CFG.get("screen_root", "data/sandbox")      # where each date's screen.csv and key.csv live
SCREEN_FLAGS = CFG.get("screen_flags", [])                # e.g. ["--v3", "--out=data/sandbox_v3"]
CONTRIB = CFG.get("yearly_contribution", 0)               # new money added every 31 March after the first
ANALYSTS = CFG.get("analysts", True)                      # False: no sector analysts; the manager reads the lanes directly
LANES = CFG.get("lanes", False)                           # write lane.csv (companies in a v3 lane) for the manager
CLOUD_IN = f"/mnt/user-data/uploads/quantin/{BASE}"    # where qNN/agent/ lands in the cloud workspace
CLOUD_OUT = f"/mnt/user-data/outputs/{RUN}"            # where the agents write their replies
PROMPTS = "research/sandbox/prompts"
PARTS = {"A": ["Technology", "Communication Services"], "B": ["Industrials", "Basic Materials"],
         "C": ["Healthcare", "Consumer Defensive", "Utilities"]}
if CFG.get("part_e"):                                     # a fifth analyst for financial companies
    PARTS["E"] = ["Financial Services", "Real Estate"]
PART_LIST = "ABCDE" if CFG.get("part_e") else "ABCD"
PAGE = 110
BUY_COLS = ["op_margin", "sales_growth_1y", "op_income_vs_prior_avg", "earnings_yield",
            "ev_to_normal_op_income", "net_debt_to_normal_op_income"] + CFG.get("extra_buy_cols", [])
HOLD_FIELDS = ["id", "cik", "ticker", "units", "cost", "q_bought", "thesis_family", "why",
               "what_to_check", "sell_if", "buy_row"]
LEDGER_FIELDS = ["q", "date", "id", "ticker", "action", "dollars", "price_adj", "units", "reason"]


def qdate(q):
    month = 3 * ((q - 1) % 4 + 1)
    return f"{2012 + (q - 1) // 4}-{month:02d}-{31 if month in (3, 12) else 30}"


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load_state():
    p = f"{BASE}/state.json"
    if not os.path.exists(p):
        os.makedirs(BASE, exist_ok=True)
        return {"cash": START_CASH, "last_applied_q": 0, "last_prepared_q": 0}
    return json.load(open(p))


def save_state(st):
    json.dump(st, open(f"{BASE}/state.json", "w"), indent=1)


def prices(tickers, d):
    """Last dividend-adjusted close on or before d: {ticker: (date, price)}."""
    tickers = sorted(set(tickers))
    if not tickers:
        return {}
    con = duckdb.connect()
    lst = ",".join("'" + t.replace("'", "''") + "'" for t in tickers)
    rows = con.execute(f"""SELECT ticker, max(date), arg_max(closeadj, date) FROM '{PX}'
      WHERE ticker IN ({lst}) AND date <= DATE '{d}' GROUP BY 1""").fetchall()
    return {r[0]: (r[1], r[2]) for r in rows}


def exit_reason(ticker, last_trade):
    con = duckdb.connect()
    rows = con.execute(f"""SELECT action FROM 'data/sharadar/actions.parquet'
      WHERE ticker = ? AND date >= DATE '{last_trade}' - INTERVAL 60 DAY ORDER BY date DESC""", [ticker]).fetchall()
    acts = [r[0] for r in rows]
    if any(a.startswith("acquisition") and a != "acquisitionof" or a in ("mergerto", "spacmerger") for a in acts):
        return "taken over"
    if "bankruptcyliquidation" in acts:
        return "bankrupt"
    return "delisted"


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"FAILED: {' '.join(cmd)}\n{r.stdout[-2000:]}\n{r.stderr[-3000:]}")
    return r.stdout


def part_of(sector):
    for k, v in PARTS.items():
        if sector in v:
            return k
    return "D"


def rnd(x, step):
    return round(round(x / step) * step, 2)


def prepare(q, mode):
    d = qdate(q)
    st = load_state()
    if st["last_applied_q"] != q - 1:
        raise SystemExit(f"quarter {q - 1} has not been applied yet (last applied: {st['last_applied_q']})")
    qd, ag = f"{BASE}/q{q:02d}", f"{BASE}/q{q:02d}/agent"
    if os.path.exists(ag):
        shutil.move(ag, f"{ag}_old_{datetime.datetime.now():%H%M%S}")
    os.makedirs(ag)
    os.makedirs(f"{qd}/in", exist_ok=True)
    hold = read_csv(f"{BASE}/holdings.csv")

    # 1. the screen for this date (holdings are kept in it even below $100m)
    sd = f"{SCREEN_ROOT}/{d}"
    os.makedirs(sd, exist_ok=True)
    with open(f"{sd}/keep.csv", "w") as f:
        f.write("cik\n" + "".join(h["cik"] + "\n" for h in hold))
    out = run([sys.executable, "research/sandbox/build_screen.py", d, f"--keep={sd}/keep.csv"] + SCREEN_FLAGS)
    if "no currency check yet" in out:
        cur = run([sys.executable, "research/sandbox/reporting_currency.py", f"{sd}/key.csv", "100"])
        out = run([sys.executable, "research/sandbox/build_screen.py", d, f"--keep={sd}/keep.csv"] + SCREEN_FLAGS)
        if "no currency check yet" in out:
            print("NOTE: currency check not finished:", cur.strip(), "- run prepare again")
    screen = {r["id"]: r for r in read_csv(f"{sd}/screen.csv")}
    cols = list(next(iter(screen.values())).keys())

    # 2. holdings that stopped trading are turned into cash at their last price
    px = prices([h["ticker"] for h in hold], d)
    new_money = 0.0
    if CONTRIB and q > 1 and q % 4 == 1 and st.get("last_contrib_q") != q:     # new money every 31 March
        st["cash"] += CONTRIB
        st["paid_in"] = st.get("paid_in", START_CASH) + CONTRIB
        st["last_contrib_q"] = q
    if CONTRIB and st.get("last_contrib_q") == q:
        new_money = CONTRIB
    paid_in = st.get("paid_in", START_CASH)
    events = json.load(open(f"{qd}/events.json")) if os.path.exists(f"{qd}/events.json") else []
    ledger = read_csv(f"{BASE}/ledger.csv")
    dd = datetime.date.fromisoformat(d)
    live = []
    for h in hold:
        last, adj = px.get(h["ticker"], (None, 0.0))
        units = float(h["units"])
        if last is None or (dd - last).days > 10:
            proceeds = units * (adj or 0.0)
            st["cash"] += proceeds
            why = exit_reason(h["ticker"], last) if last else "delisted"
            events.append({"id": h["id"], "what": why, "proceeds": proceeds, "cost": float(h["cost"])})
            ledger.append({"q": q, "date": str(last), "id": h["id"], "ticker": h["ticker"], "action": "STOPPED",
                           "dollars": round(proceeds, 2), "price_adj": adj, "units": units, "reason": why})
        else:
            h["value"] = units * adj
            live.append(h)
    nav = st["cash"] + sum(h["value"] for h in live)
    write_csv(f"{BASE}/holdings.csv", live, HOLD_FIELDS)
    write_csv(f"{BASE}/ledger.csv", ledger, LEDGER_FIELDS)
    json.dump(events, open(f"{qd}/events.json", "w"))
    navs = [r for r in read_csv(f"{BASE}/nav.csv") if int(r["q"]) != q]
    navs.append({"q": q, "date": d, "nav": round(nav, 2), "cash": round(st["cash"], 2), "holdings": len(live),
                 "paid_in": round(paid_in, 2)})
    write_csv(f"{BASE}/nav.csv", sorted(navs, key=lambda r: int(r["q"])),
              ["q", "date", "nav", "cash", "holdings"] + (["paid_in"] if CONTRIB else []))
    st["last_prepared_q"] = q
    save_state(st)

    # 3. files for the agents (nothing here is dated after the quarter)
    files = []
    if not ANALYSTS:
        cand_path = ""
    elif mode == "full":
        tmpl = open(f"{PROMPTS}/{SHORTLIST_PROMPT}").read()
        rows = list(screen.values())
        for p in PART_LIST:
            rs = [r for r in rows if part_of(r["sector"]) == p]
            n = (len(rs) + PAGE - 1) // PAGE
            size = (len(rs) + n - 1) // n
            names = []
            for i in range(n):
                fn = f"part_{p}_page_{i + 1}.csv"
                write_csv(f"{ag}/{fn}", rs[i * size:(i + 1) * size], cols)
                names.append(fn)
            listing = "\n".join(f"{i + 1}. {CLOUD_IN}/q{q:02d}/agent/{fn}" for i, fn in enumerate(names))
            brief = (tmpl.replace("{FILES}", listing).replace("{SECTORS}", ", ".join(sorted({r["sector"] for r in rs})))
                     .replace("{OUT}", f"{CLOUD_OUT}/q{q:02d}").replace("{PART}", p))
            open(f"{ag}/brief_{p}.md", "w").write(brief)
            files += names + [f"brief_{p}.md"]
        cand_path = f"{CLOUD_OUT}/q{q:02d}/candidates.csv"
    else:
        watch = read_csv(f"{BASE}/watch.csv")
        keep = []
        for w in watch:
            if w["id"] in screen:
                keep.append({**{k: w.get(k, "") for k in ("id", "part", "thesis_family", "p_big_win", "p_lose_half",
                                                           "why", "what_to_check")},
                             **{k: v for k, v in screen[w["id"]].items() if k != "id"}})
        write_csv(f"{ag}/candidates.csv", keep, ["id", "part", "thesis_family", "p_big_win", "p_lose_half", "why",
                                                 "what_to_check"] + cols[1:])
        files.append("candidates.csv")
        cand_path = f"{CLOUD_IN}/q{q:02d}/agent/candidates.csv"

    view = []
    for h in sorted(live, key=lambda h: -h["value"]):
        buy = json.loads(h["buy_row"] or "{}")
        row = {"id": h["id"], "weight_pct": round(100 * h["value"] / nav, 1),
               "quarters_held": q - int(h["q_bought"]),
               "value_vs_cost": rnd(h["value"] / float(h["cost"]), 0.05),
               "thesis_family": h["thesis_family"], "why_bought": h["why"], "what_to_check": h["what_to_check"],
               "sell_if": h["sell_if"], "fresh_accounts": h["id"] in screen}
        row.update({f"at_buy_{c}": buy.get(c, "") for c in BUY_COLS})
        row.update({k: v for k, v in screen.get(h["id"], {}).items() if k != "id"})
        view.append(row)
    write_csv(f"{ag}/holdings.csv", view, ["id", "weight_pct", "quarters_held", "value_vs_cost", "thesis_family",
                                           "why_bought", "what_to_check", "sell_if", "fresh_accounts"]
              + [f"at_buy_{c}" for c in BUY_COLS] + cols[1:])
    prev = json.load(open(f"{BASE}/q{q - 1:02d}/applied.json")) if q > 1 and os.path.exists(f"{BASE}/q{q - 1:02d}/applied.json") else {}
    fund = [f"# The fund, quarter {q}", "",
            f"- Cash: {100 * st['cash'] / nav:.1f}% of the fund",
            (f"- Holdings: {len(live)} (no limit on the number)" if NO_HOLD_LIMIT else f"- Holdings: {len(live)} (limit {MAX_HOLDINGS})"),
            f"- Fund value: {nav / paid_in:.2f}x the money paid in so far" if CONTRIB else f"- Fund value: {nav / START_CASH:.2f}x its starting value"]
    if new_money:
        fund.append(f"- New money arrived this quarter: {100 * new_money / nav:.1f}% of the fund, now in cash. "
                    "The same amount of new money arrives once a year.")
    fund.append("")
    if events:
        fund.append("## Holdings that stopped trading since last quarter (now cash)")
        fund += [f"- {e['id']}: {e['what']}; the fund received {e['proceeds'] / e['cost']:.2f}x what it paid" for e in events]
        fund.append("")
    if prev.get("adjustments"):
        fund.append("## Last quarter's orders that were changed or not filled")
        fund += [f"- {a}" for a in prev["adjustments"]]
        fund.append("")
    if ANALYSTS and mode != "full":
        fund.append("No new full-market screen this quarter: the candidates are earlier shortlisted companies "
                    "that were not bought, with this quarter's prices and figures.")
    open(f"{ag}/fund.md", "w").write("\n".join(fund) + "\n")
    notes = f"{BASE}/notes.md"
    open(f"{ag}/notes_prev.md", "w").write(open(notes).read() if os.path.exists(notes)
                                           else "No notes yet: this is the fund's first quarter.\n")
    lane_path = ""
    if LANES:
        held = {h["id"] for h in live}
        score = lambda r: float(r.get("return_on_capital") or 0) + float(r.get("sales_growth_1y") or 0)
        lane_rows = sorted((dict(r, growth_plus_return=round(score(r), 2), held=(r["id"] in held))
                            for r in screen.values() if r.get("lane")), key=lambda r: (-r["growth_plus_return"], r["id"]))
        if CFG.get("short_lane_when_no_cash") and not new_money and st["cash"] < 0.03 * nav and len(lane_rows) > 60:     # nothing to buy with: a short list saves reading
            lane_rows = lane_rows[:60]
            with open(f"{ag}/fund.md", "a") as f:
                f.write("\nThe fund has almost no cash this quarter, so the lane file lists only the 60 strongest lane companies.\n")
        write_csv(f"{ag}/lane.csv", lane_rows, ["id", "lane", "growth_plus_return", "held"] + [c for c in cols[1:] if c != "lane"])
        files.append("lane.csv")
        lane_path = f"{CLOUD_IN}/q{q:02d}/agent/lane.csv"
    pm = open(f"{PROMPTS}/{PM_PROMPT}").read()
    if q % 4 == 0:    # December: the year's letter to partners
        year_orders = [x for x in ledger if q - 3 <= int(x["q"]) <= q - 1]
        with open(f"{ag}/fund.md", "a") as f:
            f.write("\n## Orders earlier this year\n")
            f.write("".join(f"- quarter {x['q']}: {x['action']} {x['id']}: {x['reason']}\n" for x in year_orders)
                    or "- none\n")
        pm = (pm.replace("{LETTER_RULE}", "Write three files with the Write tool, and use Write for nothing else. "
                         "This is the last quarter of the fund's year, so the third file is the annual letter.")
              .replace("{LETTER_ITEM}", """
3. `{OUT}/pm_letter.md`: the fund's annual letter to its partners, in the style of a long-term
   investor's annual letter, covering the whole year: every order made this year (the ones
   listed in the fund file and this quarter's), and why. For each holding, say in a line
   whether the business has changed since purchase and why you kept it. Say which companies
   came closest and why you passed.
"""))
    else:
        pm = (pm.replace("{LETTER_RULE}", "Write two files with the Write tool, and use Write for nothing else. "
                         "No letter this quarter: the letter to partners is written once a year.")
              .replace("{LETTER_ITEM}", ""))
    here = f"{CLOUD_IN}/q{q:02d}/agent"
    open(f"{ag}/brief_pm.md", "w").write(
        pm.replace("{QN}", str(q)).replace("{FUND}", f"{here}/fund.md").replace("{HOLDINGS}", f"{here}/holdings.csv")
        .replace("{CANDIDATES}", cand_path).replace("{LANE}", lane_path).replace("{NOTES}", f"{here}/notes_prev.md")
        .replace("{OUT}", f"{CLOUD_OUT}/q{q:02d}").replace("At most {MAXH} holdings. ", "There is no limit on the number of holdings. " if NO_HOLD_LIMIT else "At most {MAXH} holdings. ").replace("{MAXH}", str(MAX_HOLDINGS))
        .replace("{MAXP}", str(int(100 * MAX_POSITION))))
    files += ["holdings.csv", "fund.md", "notes_prev.md", "brief_pm.md"]
    root = os.path.abspath(ag).split("/mnt/quantin/")[-1]
    print(json.dumps({"q": q, "date": d, "mode": mode, "companies": len(screen), "nav": round(nav),
                      "cash_pct": round(100 * st["cash"] / nav, 1), "holdings": len(live),
                      "stopped": [(e["id"], e["what"]) for e in events], "agent_dir": root, "files": files}))


def apply(q):
    d = qdate(q)
    st = load_state()
    if st["last_applied_q"] != q - 1 or st["last_prepared_q"] != q:
        raise SystemExit(f"cannot apply quarter {q}: last applied {st['last_applied_q']}, last prepared {st['last_prepared_q']}")
    qd = f"{BASE}/q{q:02d}"
    sd = f"{SCREEN_ROOT}/{d}"
    key = {r["id"]: r for r in read_csv(f"{sd}/key.csv")}
    screen = {r["id"]: r for r in read_csv(f"{sd}/screen.csv")}
    cpath = f"{qd}/in/candidates.csv" if os.path.exists(f"{qd}/in/candidates.csv") else f"{qd}/agent/candidates.csv"
    cands = {r["id"]: r for r in read_csv(cpath)}
    dec = read_csv(f"{qd}/in/decisions.csv")
    if not os.path.exists(f"{qd}/in/decisions.csv"):
        raise SystemExit("no decisions.csv in " + qd + "/in")
    hold = read_csv(f"{BASE}/holdings.csv")
    by_id = {h["id"]: h for h in hold}
    buys = [x for x in dec if x["action"].strip().upper() in ("BUY", "ADD")]
    px = prices([h["ticker"] for h in hold] + [key[x["id"].strip()]["ticker"] for x in buys if x["id"].strip() in key], d)
    val = lambda h: float(h["units"]) * px[h["ticker"]][1]
    nav = st["cash"] + sum(val(h) for h in hold)
    ledger = read_csv(f"{BASE}/ledger.csv")
    adjustments, trades = [], []

    def log(h_id, ticker, action, dollars, price, units, reason):
        ledger.append({"q": q, "date": d, "id": h_id, "ticker": ticker, "action": action, "dollars": round(dollars, 2),
                       "price_adj": price, "units": units, "reason": reason})
        trades.append(f"{action} {h_id} {key.get(h_id, {}).get('co_name', ticker)} ${dollars:,.0f}")

    for x in dec:                                   # sells first
        i, act = x["id"].strip(), x["action"].strip().upper()
        if act not in ("SELL", "TRIM"):
            continue
        h = by_id.get(i)
        if h is None:
            adjustments.append(f"{act} {i}: not a holding, ignored")
            continue
        frac = 1.0 if act == "SELL" else min(1.0, max(0.0, float(x.get("pct") or 0) / 100))
        units = float(h["units"]) * frac
        dollars = units * px[h["ticker"]][1]
        st["cash"] += dollars
        log(i, h["ticker"], act, dollars, px[h["ticker"]][1], units, x.get("reason", ""))
        h["cost"] = float(h["cost"]) * (1 - frac)
        h["units"] = float(h["units"]) - units
        if frac >= 1.0:
            del by_id[i]
    want = []
    for x in buys:
        i = x["id"].strip()
        if i not in key or i not in screen:
            adjustments.append(f"BUY {i}: not in this quarter's market, ignored")
            continue
        t = key[i]["ticker"]
        if t not in px or (datetime.date.fromisoformat(d) - px[t][0]).days > 10:
            adjustments.append(f"BUY {i}: no price this quarter, ignored")
            continue
        if i not in by_id and len(by_id) + sum(1 for w in want if w[0] not in by_id) >= MAX_HOLDINGS:
            adjustments.append(f"BUY {i}: the fund already has {MAX_HOLDINGS} holdings, ignored")
            continue
        dollars = max(0.0, float(x.get("pct") or 0)) / 100 * nav
        have = val(by_id[i]) if i in by_id else 0.0
        if have + dollars > MAX_POSITION * nav + 1:
            adjustments.append(f"BUY {i}: cut to keep the position at {int(100 * MAX_POSITION)}% of the fund")
            dollars = max(0.0, MAX_POSITION * nav - have)
        if dollars > 0:
            want.append((i, t, dollars, x))
    total = sum(w[2] for w in want)
    scale = min(1.0, st["cash"] / total) if total > 0 else 1.0
    if scale < 0.999:
        adjustments.append(f"Purchases scaled to {100 * scale:.0f}% of what was ordered: not enough cash")
    for i, t, dollars, x in want:
        dollars *= scale
        price = px[t][1]
        units = dollars / price
        st["cash"] -= dollars
        if i in by_id:
            h = by_id[i]
            h["units"] = float(h["units"]) + units
            h["cost"] = float(h["cost"]) + dollars
            log(i, t, "ADD", dollars, price, units, x.get("reason", ""))
        else:
            c = cands.get(i, {})
            by_id[i] = {"id": i, "cik": key[i]["cik"], "ticker": t, "units": units, "cost": dollars, "q_bought": q,
                        "thesis_family": c.get("thesis_family", ""), "why": x.get("reason") or c.get("why", ""),
                        "what_to_check": c.get("what_to_check", ""), "sell_if": x.get("sell_if", ""),
                        "buy_row": json.dumps({k: screen[i].get(k, "") for k in BUY_COLS})}
            log(i, t, "BUY", dollars, price, units, x.get("reason", ""))
    write_csv(f"{BASE}/holdings.csv", list(by_id.values()), HOLD_FIELDS)
    write_csv(f"{BASE}/ledger.csv", ledger, LEDGER_FIELDS)
    if os.path.exists(f"{qd}/in/candidates.csv"):       # a full-screen quarter refreshes the watch list
        watch = [c for c in cands.values() if c["id"] not in by_id]
    else:
        watch = [w for w in read_csv(f"{BASE}/watch.csv") if w["id"] not in by_id]
    if watch:
        write_csv(f"{BASE}/watch.csv", watch, list(watch[0].keys()))
    if os.path.exists(f"{qd}/in/pm_notes.md"):
        shutil.copy(f"{qd}/in/pm_notes.md", f"{BASE}/notes.md")
    json.dump({"trades": trades, "adjustments": adjustments}, open(f"{qd}/applied.json", "w"), indent=1)
    st["last_applied_q"] = q
    save_state(st)
    print(json.dumps({"q": q, "date": d, "nav": round(nav), "cash_pct": round(100 * st["cash"] / nav, 1),
                      "holdings": len(by_id), "trades": trades, "adjustments": adjustments}))


def status():
    st = load_state()
    print(json.dumps(st))
    for r in read_csv(f"{BASE}/nav.csv")[-6:]:
        print(r)


if CMD == "prepare":
    prepare(int(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else "full")
elif CMD == "apply":
    apply(int(sys.argv[3]))
elif CMD == "hold":
    # quarters with no decisions: value the fund, cash in stopped holdings, keep everything else
    for q in range(int(sys.argv[3]), int(sys.argv[4]) + 1):
        prepare(q, "light")
        os.makedirs(f"{BASE}/q{q:02d}/in", exist_ok=True)
        open(f"{BASE}/q{q:02d}/in/decisions.csv", "w").write("id,action,pct,reason,sell_if\n")
        apply(q)
elif CMD == "status":
    status()
else:
    raise SystemExit(__doc__)
