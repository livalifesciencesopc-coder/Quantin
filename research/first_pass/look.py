import duckdb
con=duckdb.connect('study.duckdb')
con.execute("CREATE OR REPLACE TABLE names AS SELECT * FROM read_csv('/mnt/user-data/uploads/quantin/data/entity_names.csv', header=true, types={'cik':'BIGINT','name':'VARCHAR'}, ignore_errors=true)")
Y="year(fend) BETWEEN 2011 AND 2021"
print("extreme float/ncav<0.1 sample:")
for r in con.execute(f"select n.name, year(fend), round(float_usd/1e6,1), round(ncav/1e6,1), round(assets/1e6,1) from c2 left join names n using(cik) where (nn or nc) and {Y} and float_usd/nullif(ncav,0)<0.1 order by random() limit 14").fetchall(): print(' ',r)
print("net-net sample (0.1..0.67):")
for r in con.execute(f"select n.name, year(fend), round(float_usd/1e6,1), round(ncav/1e6,1), (last_period < bs_end + INTERVAL 700 DAY) gone from c2 left join names n using(cik) where nn and {Y} and float_usd/ncav>=0.1 order by random() limit 22").fetchall(): print(' ',r)
print("gone sample:")
for r in con.execute(f"select n.name, year(fend), round(float_usd/1e6,1), round(ncav/1e6,1), last_period from c2 left join names n using(cik) where (nn or nc) and {Y} and (last_period < bs_end + INTERVAL 700 DAY) order by random() limit 22").fetchall(): print(' ',r)
# share-adjusted float change
def rep(label, where):
    r=con.execute(f"""SELECT count(*) n, count(adj) na, median(adj), avg((adj>=1.5)::int), avg((adj<=0.5)::int), avg((adj>=1.0)::int) FROM
      (SELECT CASE WHEN float2 IS NOT NULL AND sh>0 AND sh2>0 THEN (float2/float_usd)/(sh2/sh) END adj FROM c2 WHERE {where})""").fetchone()
    print(f"{label:36s} n={r[0]} pairs={r[1]} median={r[2] and round(r[2],2)} up50={r[3] and round(r[3],2)} down50={r[4] and round(r[4],2)} up={r[5] and round(r[5],2)}")
G="float_usd/nullif(ncav,0)>=0.1"
rep("ncav>0, not cheap", Y+" AND ncav>0 AND NOT nn AND NOT nc")
rep("cheap", Y+" AND (nn OR nc)")
rep("net-net", Y+" AND nn")
rep("net-net excl extreme", Y+" AND nn AND "+G)
rep("below net cash only", Y+" AND nc AND NOT nn")
B="(ocf<0 AND -ocf>0.25*ncav)"
rep("cheap heavy burn", Y+" AND (nn OR nc) AND ncav>0 AND "+B)
rep("cheap ocf>0", Y+" AND (nn OR nc) AND ocf>0")
rep("cheap no revenue", Y+" AND (nn OR nc) AND coalesce(rev,0)<=0")
rep("cheap has revenue", Y+" AND (nn OR nc) AND rev>0")
