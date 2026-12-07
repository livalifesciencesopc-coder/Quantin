#!/usr/bin/env python3
"""Download the 10-K for each row of data/sandbox/factform/todo.csv from SEC EDGAR and save the Business and Risk Factors sections.
Run in Terminal on the Mac (needs internet). Standard library only.
  cd ~/quantin && SEC_UA="Your Name you@example.com" python3 research/sandbox/fetch_10k.py [limit]
SEC asks every downloader to identify itself in SEC_UA; that text goes only to sec.gov. Files already saved are skipped."""
import csv, json, os, re, ssl, sys, time, html, urllib.request
try:
    import certifi; CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()
from html.parser import HTMLParser
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data/sandbox/factform/text")
UA = os.environ.get("SEC_UA", "").strip()
if not UA: sys.exit('Set SEC_UA first, e.g.  SEC_UA="Your Name you@example.com" python3 research/sandbox/fetch_10k.py')
LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 10**9
BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "table", "td"}
class Strip(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.out = []; self.skip = 0
    def handle_starttag(self, t, a):
        if t in ("script", "style"): self.skip += 1
        if t in BLOCK: self.out.append("\n" if t != "td" else " ")
    def handle_endtag(self, t):
        if t in ("script", "style") and self.skip: self.skip -= 1
        if t in BLOCK and t != "td": self.out.append("\n")
    def handle_data(self, d):
        if not self.skip: self.out.append(d)
def to_text(doc):
    if re.search(r"<(html|div|p|table|font)\b", doc[:200000], re.I):
        s = Strip(); s.feed(doc); doc = "".join(s.out)
    doc = html.unescape(doc).replace("\xa0", " ")
    doc = re.sub(r"[ \t\r\f]+", " ", doc); doc = re.sub(r" ?\n ?", "\n", doc); return re.sub(r"\n{3,}", "\n\n", doc)
def main_doc(sub):
    for m in re.finditer(r"<DOCUMENT>(.*?)</DOCUMENT>", sub, re.S):
        d = m.group(1); t = re.search(r"<TYPE>([^\n<]+)", d)
        if t and t.group(1).strip().upper().startswith("10-K"):
            x = re.search(r"<TEXT>(.*)", d, re.S); return x.group(1) if x else d
    return ""
SEP = r"\s*[\.\:\-–—]?\s*"
P_BUS = re.compile(r"(?im)^[ \t]*item\s*1" + SEP + r"business")
P_RISK = re.compile(r"(?im)^[ \t]*item\s*1a" + SEP + r"risk\s+factors")
P_1B = re.compile(r"(?im)^[ \t]*item\s*1b" + SEP + r"unresolved")
P_2 = re.compile(r"(?im)^[ \t]*item\s*2" + SEP + r"propert")
P_3 = re.compile(r"(?im)^[ \t]*item\s*3" + SEP + r"legal")
def section(text, start, ends):
    best = ""
    for m in start.finditer(text):
        tail = text[m.start():m.start() + 600000]; cut = len(tail)
        for e in ends:
            x = e.search(tail, m.end() - m.start())
            if x: cut = min(cut, x.start())
        if cut < len(tail) and cut > len(best): best = tail[:cut]
    return best.strip()
def get(url):
    for k in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=60, context=CTX) as r: return r.read().decode("utf-8", "replace")
        except Exception as e:
            err = e; time.sleep(2 + 3 * k)
    raise err
rows = list(csv.DictReader(open(os.path.join(ROOT, "data/sandbox/factform/todo.csv"))))
os.makedirs(OUT, exist_ok=True); done = ok = 0
for r in rows:
    path = os.path.join(OUT, r["fid"] + ".json")
    if os.path.exists(path): continue
    if done >= LIMIT: break
    done += 1; acc = r["accession"]
    url = f"https://www.sec.gov/Archives/edgar/data/{int(float(r['cik']))}/{acc.replace('-', '')}/{acc}.txt"
    try:
        text = to_text(main_doc(get(url)))
        bus = section(text, P_BUS, [P_RISK, P_1B, P_2]); risk = section(text, P_RISK, [P_1B, P_2, P_3])
        json.dump({"fid": r["fid"], "filed": r["filed"], "chars_total": len(text), "business": bus[:70000], "risk_factors": risk[:50000],
                   "business_chars": len(bus), "risk_chars": len(risk)}, open(path, "w"))
        ok += bool(bus); print(f"{done:4d} {r['fid']} business {len(bus):7d} risk {len(risk):7d}", flush=True)
    except Exception as e:
        print(f"{done:4d} {r['fid']} FAILED {type(e).__name__}: {e}", flush=True)
    time.sleep(0.25)
print(f"done: {done} tried, {ok} with a business section. Saved in {OUT}")
