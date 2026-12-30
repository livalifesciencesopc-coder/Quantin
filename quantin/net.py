"""One way to fetch from the internet. Python from python.org on a Mac ships without security certificates, so plain urllib
calls fail there ("certificate verify failed"); this uses the certifi package's certificates, which yfinance already brings."""
from __future__ import annotations

import ssl
import urllib.request


def context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def open_url(req, timeout: float = 30):
    """urllib.request.urlopen with working certificates. `req` is a URL or a Request."""
    return urllib.request.urlopen(req, timeout=timeout, context=context())
