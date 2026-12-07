"""Price fetching: cache, and retry what Yahoo refused. Uses a fake yfinance."""
import sys
import types

import pandas as pd

from quantin import prices


def fake_yf(refuse_first: set):
    calls = {"n": 0}
    state = {"refused": set(refuse_first)}

    def download(chunk, **kw):
        calls["n"] += 1
        frames = {}
        for t in chunk:
            if t in state["refused"]:
                state["refused"].discard(t)          # refused once, fine next time
                continue
            frames[t] = pd.DataFrame({"Close": [10.0, 11.0], "Volume": [1000, 2000]})
        if not frames:
            return pd.DataFrame()
        return pd.concat(frames, axis=1)

    mod = types.SimpleNamespace(download=download, shared=types.SimpleNamespace(_ERRORS={}))
    return mod, calls


def test_cache_and_retry(tmp_path, monkeypatch):
    yf, calls = fake_yf(refuse_first={f"T{i}" for i in range(10)})
    monkeypatch.setitem(sys.modules, "yfinance", yf)
    monkeypatch.setattr(prices.time, "sleep", lambda s: None)
    out = tmp_path / "p.csv"
    tick = [f"T{i}" for i in range(10)] + [f"U{i}" for i in range(10)]
    n = prices.fetch_to_csv(tick, out, batch=10)
    assert n == 20                                  # refused batch was retried
    first_calls = calls["n"]
    assert prices.fetch_to_csv(tick, out, batch=10) == 20
    assert calls["n"] == first_calls                # second run fetched nothing
    assert prices.read_cache(out)["U3"][0] == "11.0"
