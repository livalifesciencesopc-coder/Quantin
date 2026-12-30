"""Download full-history Sharadar tables from the direct Sharadar API (api.sharadar.com).
Run on your Mac:  python3 ~/quantin/scripts/sharadar_download.py
Reads the key from ~/quantin/sharadar_key.txt. Never prints the key."""
import os, ssl, sys, urllib.request, urllib.error
try:
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()

HOME = os.path.expanduser("~/quantin")
KEY = open(os.path.join(HOME, "sharadar_key.txt")).read().strip()
OUT = os.path.join(HOME, "data", "sharadar")
TABLES = sys.argv[1:] or ["tickers", "actions", "stocks"]
API = "https://api.sharadar.com/v1.0/data/{}?years=full"
os.makedirs(OUT, exist_ok=True)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None  # we follow the 302 ourselves, without sending the key onward

api_opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX), NoRedirect)
file_opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX))

for t in TABLES:
    req = urllib.request.Request(API.format(t), headers={"x-api-key": KEY})
    try:
        r = api_opener.open(req, timeout=120)
        sys.exit(f"{t}: expected a redirect to a zip, got HTTP {r.status}:\n{r.read(800).decode(errors='replace')}")
    except urllib.error.HTTPError as e:
        if e.code not in (301, 302, 303, 307, 308):
            body = e.read().decode(errors="replace").replace(KEY, "KEY")
            print(f"{t}: HTTP {e.code} from Sharadar:\n{body[:800]}")
            sys.exit(3 if e.code in (401, 402, 403) else 1)      # 3 = refused (plan lapsed or doesn't cover this); retrying won't help
        link = e.headers["Location"]
    dest = os.path.join(OUT, f"{t}_full.zip")
    print(f"{t}: downloading to {dest} ...", flush=True)
    with file_opener.open(link, timeout=900) as r, open(dest + ".part", "wb") as fh:
        expected = int(r.headers.get("Content-Length") or 0)
        n = 0
        while chunk := r.read(1 << 20):
            fh.write(chunk); n += len(chunk)
            if n % (100 << 20) < (1 << 20):
                print(f"  {n >> 20} MB", flush=True)
    # a dropped connection can end the loop early without an error: check size and zip integrity
    if expected and n != expected:
        os.remove(dest + ".part")
        sys.exit(f"{t}: download cut off at {n >> 20} of {expected >> 20} MB; deleted, try again")
    import zipfile
    try:
        with zipfile.ZipFile(dest + ".part") as zf:
            bad = zf.testzip()
    except zipfile.BadZipFile as e:
        bad = str(e)
    if bad:
        os.remove(dest + ".part")
        sys.exit(f"{t}: downloaded zip is damaged ({bad}); deleted, try again")
    os.replace(dest + ".part", dest)
    print(f"{t}: done, {os.path.getsize(dest) >> 20} MB", flush=True)
print("ALL DONE")
