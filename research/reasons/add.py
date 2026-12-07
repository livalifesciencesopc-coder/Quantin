"""Append one stated-reason record. Usage: python add.py '<json>'"""
import json, sys
REQ = ["case", "grp", "source_type", "source_date", "source", "timing", "reason", "fear", "trigger", "sell_reason", "quality"]
r = json.loads(sys.argv[1])
missing = [k for k in REQ if k not in r]
assert not missing, missing
with open("/home/claude/quantin/research/reasons/stated_reasons.jsonl", "a") as f:
    f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("ok", r["case"])
