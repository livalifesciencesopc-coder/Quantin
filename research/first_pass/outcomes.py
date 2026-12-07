import duckdb
con=duckdb.connect('study.duckdb')
con.execute("""CREATE OR REPLACE TABLE c2 AS
SELECT c.*, 
  (c.ncav>0 AND c.float_usd<=c.ncav*2/3) AS nn, (c.net_cash>0 AND c.float_usd<c.net_cash) AS nc,
  l.last_period, l.last_filed,
  b2.ncav ncav2, b2.CommonStockSharesOutstanding sh2, b2.cash_sti cash2,
  f2.float_usd float2,
  fy.ocf, fy.rev,
  bp.CommonStockSharesOutstanding sh_prev
FROM cases c
LEFT JOIN lastseen l USING (cik)
LEFT JOIN LATERAL (SELECT * FROM bsn b WHERE b.cik=c.cik AND abs(datediff('day', b.period_end, c.bs_end + INTERVAL 730 DAY))<=20 ORDER BY abs(datediff('day', b.period_end, c.bs_end + INTERVAL 730 DAY)) LIMIT 1) b2 ON true
LEFT JOIN LATERAL (SELECT * FROM floats f WHERE f.cik=c.cik AND abs(datediff('day', f.fend, c.fend + INTERVAL 730 DAY))<=20 LIMIT 1) f2 ON true
LEFT JOIN LATERAL (SELECT * FROM fy WHERE fy.cik=c.cik AND fy.period_end<=c.bs_end AND fy.period_end>c.bs_end - INTERVAL 400 DAY ORDER BY fy.period_end DESC LIMIT 1) fy ON true
LEFT JOIN LATERAL (SELECT * FROM bsn b WHERE b.cik=c.cik AND abs(datediff('day', b.period_end, c.bs_end - INTERVAL 730 DAY))<=20 LIMIT 1) bp ON true
""")
def rep(label, where):
    r=con.execute(f"""SELECT count(*) n, count(distinct cik) cos,
      avg((last_period < bs_end + INTERVAL 700 DAY)::int) gone,
      avg(CASE WHEN ncav2 IS NOT NULL THEN (ncav2>=0.9*ncav)::int END) held,
      avg(CASE WHEN ncav2 IS NOT NULL THEN (ncav2<0.5*ncav)::int END) halved,
      count(float2) nf, median(float2/float_usd) medf, avg(CASE WHEN float2 IS NOT NULL THEN (float2>=1.5*float_usd)::int END) up50,
      avg(CASE WHEN float2 IS NOT NULL THEN (float2<=0.5*float_usd)::int END) down50,
      avg(CASE WHEN sh2 IS NOT NULL AND sh>0 THEN (sh2>1.25*sh)::int END) dil
      FROM c2 WHERE {where}""").fetchone()
    print(f"{label:38s} n={r[0]:5d} cos={r[1]:5d} gone2y={r[2]:.0%} ncav_held={r[3] if r[3] is None else round(r[3],2)} ncav_halved={r[4] if r[4] is None else round(r[4],2)} | float pairs={r[5]} med={r[6] if r[6] is None else round(r[6],2)} up50={r[7] if r[7] is None else round(r[7],2)} down50={r[8] if r[8] is None else round(r[8],2)} | diluted25={r[9] if r[9] is None else round(r[9],2)}")
Y="year(fend) BETWEEN 2011 AND 2021"
rep("all companies", Y)
rep("ncav>0, not cheap", Y+" AND ncav>0 AND NOT nn AND NOT nc")
rep("cheap (nn or nc)", Y+" AND (nn OR nc)")
rep("  net-net (float<=2/3 NCAV)", Y+" AND nn")
rep("  below net cash only", Y+" AND nc AND NOT nn")
B="(ocf<0 AND -ocf>0.25*ncav)"
rep("cheap, heavy burn", Y+" AND (nn OR nc) AND ncav>0 AND "+B)
rep("cheap, no heavy burn", Y+" AND (nn OR nc) AND ncav>0 AND NOT coalesce("+B+",false)")
rep("cheap, cash-generating (ocf>0)", Y+" AND (nn OR nc) AND ocf>0")
rep("cheap, no revenue", Y+" AND (nn OR nc) AND coalesce(rev,0)<=0")
rep("cheap, has revenue", Y+" AND (nn OR nc) AND rev>0")
rep("cheap, diluted >25% prior 2y", Y+" AND (nn OR nc) AND sh_prev>0 AND sh>1.25*sh_prev")
rep("cheap, not diluted prior 2y", Y+" AND (nn OR nc) AND sh_prev>0 AND sh<=1.25*sh_prev")
rep("cheap, float<50M", Y+" AND (nn OR nc) AND float_usd<50e6")
rep("cheap, float>=50M", Y+" AND (nn OR nc) AND float_usd>=50e6")
print(con.execute("select year(fend), count(*), avg((last_period < bs_end + INTERVAL 700 DAY)::int), median(float2/float_usd) from c2 where (nn or nc) and year(fend) between 2011 and 2021 group by 1 order by 1").fetchall())
print(con.execute("select count(*) from c2 where (nn or nc) and year(fend) between 2011 and 2021 and float_usd/nullif(ncav,0) < 0.1").fetchall())
