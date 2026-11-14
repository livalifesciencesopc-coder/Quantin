"""Downloads from the SEC. Plain HTTP, rate-limited, with an identifying User-Agent.

The SEC asks every client to identify itself with a name and contact address
and to stay under 10 requests a second. We stay well under.
"""

from __future__ import annotations

import json
import shutil
import time
import urllib.request
from decimal import Decimal
from pathlib import Path

COMPANYFACTS_ZIP = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"
TICKERS_EXCHANGE = "https://www.sec.gov/files/company_tickers_exchange.json"
SUBMISSION_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"

_MIN_INTERVAL = 0.15   # seconds between requests: under 7 per second
_last = 0.0


def _get(url: str, identity: str):
    global _last
    if not identity or "@" not in identity:
        raise ValueError("the SEC requires an identity like 'Your Name you@example.com'")
    wait = _MIN_INTERVAL - (time.monotonic() - _last)
    if wait > 0:
        time.sleep(wait)
    _last = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": f"Quantin research {identity}",
                                               "Accept-Encoding": "identity"})
    return urllib.request.urlopen(req, timeout=120)


def download(url: str, dest: Path, identity: str) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with _get(url, identity) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, length=1 << 20)
    tmp.replace(dest)
    return dest


def fetch_json(url: str, identity: str) -> dict:
    with _get(url, identity) as r:
        return json.loads(r.read(), parse_float=Decimal)


def fetch_submission(cik: int, identity: str) -> dict:
    return fetch_json(SUBMISSION_URL.format(cik=cik), identity)
