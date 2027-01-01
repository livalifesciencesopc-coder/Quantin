"""Daily prices of 24 other markets and Ethereum from Yahoo, to test the Bitcoin bot's rule on them. Runs once, in the nightly job.

Why: Bitcoin alone is one bet. Funds that live from trends follow dozens of markets, so that some trend is always running (Moskowitz, Ooi and Pedersen, 2012: 58 markets).
The list was fixed on 1 Jan 2027, before any of these prices was looked at: one large US-listed fund a market, dividends included. Guesses come before the test (guesses.md).
Output: data/trend/prices.csv (one column a market) and data/trend/done.txt."""
import sys
from pathlib import Path

MARKETS = {"SPY": "large US companies", "QQQ": "US technology", "IWM": "small US companies", "EFA": "rich countries outside the US", "EEM": "emerging markets", "EWJ": "Japan", "VNQ": "US property",
           "TLT": "long US government bonds", "IEF": "7-10 year US government bonds", "LQD": "company bonds", "HYG": "risky company bonds", "TIP": "inflation-linked bonds",
           "GLD": "gold", "SLV": "silver", "DBC": "all commodities", "USO": "oil", "UNG": "natural gas", "DBA": "farm goods", "DBB": "industrial metals",
           "FXE": "euro", "FXY": "yen", "FXB": "pound", "FXA": "Australian dollar", "UUP": "US dollar", "ETH-USD": "Ethereum"}
OUT = Path("data/trend")


def main() -> None:
    import yfinance as yf
    p = yf.download(list(MARKETS), start="2000-01-01", auto_adjust=True, progress=False)["Close"].dropna(how="all"); n = p.count(); short = [t for t in MARKETS if n.get(t, 0) < 2000]
    OUT.mkdir(parents=True, exist_ok=True); p.to_csv(OUT / "prices.csv"); line = f"{len(MARKETS) - len(short)} of {len(MARKETS)} markets, {str(p.index.min())[:10]} to {str(p.index.max())[:10]}" + (f"; missing or short: {', '.join(short)}" if short else "")
    if len(short) > 3: print(f"Not finished: {line}. The next run tries again."); sys.exit(0)
    (OUT / "done.txt").write_text(line + "\n"); print(f"Finished: {line}. Tell Claude.")


if __name__ == "__main__": main()
