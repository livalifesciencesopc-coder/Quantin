"""Triggers as checks: events visible in SEC filings in the 12 months before each scan, tested against the next 5 years.
BIG = ended 3x ahead of the S&P 500; LOST = share price ended below half. Two periods. All non-financial companies. Mac only."""
import tempfile, duckdb, pandas as pd, numpy as np
df = pd.read_pickle(f"{tempfile.gettempdir()}/wp_mega.pkl")
c = duckdb.connect(); c.register("r0", df[["rid", "cik", "d"]])
ev = c.execute("""SELECT r0.rid,
  count(*) FILTER (WHERE f.form IN ('8-K','8-K/A') AND f.items LIKE '%5.02%') officer_changes,
  count(*) FILTER (WHERE f.form IN ('8-K','8-K/A') AND f.items LIKE '%1.01%') material_agreements,
  count(*) FILTER (WHERE f.form IN ('8-K','8-K/A') AND f.items LIKE '%2.05%') restructurings,
  count(*) FILTER (WHERE f.form IN ('8-K','8-K/A') AND f.items LIKE '%2.06%') impairments,
  count(*) FILTER (WHERE f.form IN ('8-K','8-K/A') AND f.items LIKE '%2.01%') acquisitions_done,
  count(*) FILTER (WHERE f.form IN ('8-K','8-K/A') AND (f.items LIKE '%4.01%' OR f.items LIKE '%4.02%')) auditor_or_restatement,
  count(*) FILTER (WHERE f.form IN ('8-K','8-K/A') AND f.items LIKE '%7.01%') investor_updates,
  count(*) FILTER (WHERE f.form IN ('8-K','8-K/A')) all_8k,
  count(*) FILTER (WHERE f.form = '4') insider_forms,
  count(*) FILTER (WHERE f.form = 'SC 13D') new_13d,
  count(*) FILTER (WHERE f.form IN ('SC 13D', 'SC 13D/A')) any_13d,
  count(*) FILTER (WHERE f.form = 'SC 13G') new_13g,
  count(*) FILTER (WHERE f.form IN ('S-3', 'S-3ASR', '424B5', 'S-1')) share_sale_filings,
  count(*) FILTER (WHERE f.form IN ('NT 10-K', 'NT 10-Q')) late_reports,
  count(*) FILTER (WHERE f.form IN ('DFAN14A', 'PREC14A', 'DEFC14A')) proxy_fight,
  count(*) FILTER (WHERE f.form IN ('CORRESP', 'UPLOAD')) sec_letters,
  count(*) FILTER (WHERE f.form = 'S-8') staff_share_plans
  FROM r0 LEFT JOIN 'data/filings.parquet' f ON f.cik = r0.cik AND f.filed > CAST(r0.d AS DATE) - INTERVAL 365 DAY AND f.filed <= CAST(r0.d AS DATE) GROUP BY 1""").df()
df = df.merge(ev, on="rid", how="left")
beaten = df.price_vs_3y_high <= -.4; loss = df.ebit <= 0; nc = df.net_cash_pct_of_mcap > 0; grow = df.g1 >= .2
T = {
 "3+ senior officer or director changes": df.officer_changes >= 3, "no officer changes": df.officer_changes == 0,
 "restructuring announced": df.restructurings >= 1, "write-down of assets": df.impairments >= 1,
 "3+ material agreements signed": df.material_agreements >= 3, "acquisition completed": df.acquisitions_done >= 1,
 "new active 5% holder (13D)": df.new_13d >= 1, "any 13D activity": df.any_13d >= 1, "2+ new passive 5% holders (13G)": df.new_13g >= 2,
 "outsider proxy fight": df.proxy_fight >= 1,
 "share sale filing": df.share_sale_filings >= 1, "late report notice": df.late_reports >= 1, "auditor change or restatement": df.auditor_or_restatement >= 1,
 "20+ insider trade filings": df.insider_forms >= 20, "no insider trade filings": df.insider_forms == 0,
 "8+ investor update filings": df.investor_updates >= 8, "SEC letters exchanged": df.sec_letters >= 1, "new staff share plan": df.staff_share_plans >= 1,
 "BEATEN DOWN (40%+ below 3-yr high)": beaten,
 "beaten down + 3+ officer changes": beaten & (df.officer_changes >= 3),
 "beaten down + restructuring": beaten & (df.restructurings >= 1),
 "beaten down + new 13D holder": beaten & (df.new_13d >= 1),
 "beaten down + more cash than debt": beaten & nc,
 "beaten down + sales growing 20%+": beaten & grow,
 "beaten down + sales growing 20%+ + cash": beaten & grow & nc,
 "beaten down + share sale filing": beaten & (df.share_sale_filings >= 1),
 "loss-making + 3+ officer changes": loss & (df.officer_changes >= 3),
 "loss-making + 3+ material agreements": loss & (df.material_agreements >= 3),
 "fast grower (20%+) + 3+ material agreements": grow & (df.material_agreements >= 3),
 "fast grower + 2+ new 13G holders": grow & (df.new_13g >= 2),
}
base = {s: (df[df.set == s].win.mean(), df[df.set == s].dis.mean()) for s in "DV"}
print(f"base chance BIG {base['D'][0]:.1%} / {base['V'][0]:.1%}; LOST {base['D'][1]:.1%} / {base['V'][1]:.1%}")
print(f"{'event in the 12 months before the scan':42s} | how common | chance BIG (x base)          | chance LOST   | typical vs S&P | verdict")
for k, m in T.items():
    m = m.fillna(False); o = f"{k:42s} |"; mu = []; lo = []; ok = True; parts = [[], [], [], []]
    for s in "DV":
        y = df[m & (df.set == s)]; a = df[df.set == s]
        if len(y) < 60: ok = False; break
        parts[0].append(f"{len(y)/len(a):4.0%}"); parts[1].append(f"{y.win.mean():5.1%} ({y.win.mean()/base[s][0]:.1f}x)"); parts[2].append(f"{y.dis.mean():5.1%}"); parts[3].append(f"{y.rel5.median():.2f}")
        mu.append(y.win.mean() / base[s][0]); lo.append(y.dis.mean() / base[s][1])
    if not ok: print(o + " too few cases"); continue
    v = "MORE big winners, no more lost" if min(mu) >= 1.3 and max(lo) <= 1.05 else "more big winners, more lost" if min(mu) >= 1.3 else "fewer big winners" if max(mu) <= .75 else "more lost (warning sign)" if min(lo) >= 1.25 else "safer" if max(lo) <= .75 else "-"
    print(o + f" {' / '.join(parts[0])} | {' / '.join(parts[1])} | {' / '.join(parts[2])} | {' / '.join(parts[3])}    | {v}")
df.to_pickle(f"{tempfile.gettempdir()}/wp_events.pkl")
