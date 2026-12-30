"""One way to fetch from the internet. Python from python.org on a Mac ships without security certificates, so plain urllib
calls fail there ("certificate verify failed"); this uses the certifi package's certificates, which yfinance already brings."""
from __future__ import annotations

import ssl
import urllib.request


def context() -> ssl.SSLContext:
    """The computer's own certificates plus certifi's (either may be missing)."""
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except ImportError:
        pass
    return ctx


def open_url(req, timeout: float = 30):
    """urllib.request.urlopen with working certificates. `req` is a URL or a Request."""
    return urllib.request.urlopen(req, timeout=timeout, context=context())
