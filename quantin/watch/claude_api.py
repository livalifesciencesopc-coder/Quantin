"""A small client for the Claude API, so the council needs no extra package.

It has the one call we use, shaped like the official client: Client(key).messages.create(model=..., max_tokens=..., system=...,
messages=[...], tools=[...]) returns an object with .content, .usage and .stop_reason. Long web-search turns that the API pauses
are continued until they finish, with the usage added up, so the budget sees the full cost.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from types import SimpleNamespace

from ..net import open_url

URL = "https://api.anthropic.com/v1/messages"
RETRY = {408, 409, 429, 500, 502, 503, 504, 529}
PAUSES = 6                                                  # how often a paused turn may be continued
SAYS = {400: "the request was refused", 401: "the key was refused", 403: "the key isn't allowed to do this", 404: "the model name is wrong", 429: "too many requests or the limit is reached"}


class ApiError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(f"Claude API {status}: {SAYS.get(status, 'error')} ({message[:200]})"); self.status = status


def _ns(x):
    if isinstance(x, dict): return SimpleNamespace(**{k: _ns(v) for k, v in x.items()})
    return [_ns(v) for v in x] if isinstance(x, list) else x


class Client:
    def __init__(self, key: str, tries: int = 4, wait: float = 15.0, timeout: int = 900):
        self._key, self.tries, self.wait, self.timeout = key.strip(), tries, wait, timeout
        self.messages = SimpleNamespace(create=self.create)

    def _send(self, body: dict) -> dict:
        req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"x-api-key": self._key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with open_url(req, timeout=self.timeout) as r: return json.loads(r.read())

    def _call(self, body: dict) -> dict:
        for n in range(1, self.tries + 1):
            try: return self._send(body)
            except urllib.error.HTTPError as e:
                try: msg = json.loads(e.read())["error"]["message"]
                except Exception: msg = str(e.reason)
                if e.code not in RETRY or n == self.tries: raise ApiError(e.code, msg) from None
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if n == self.tries: raise ApiError(0, f"no answer: {e}") from None
            time.sleep(self.wait * n)

    def create(self, **body) -> SimpleNamespace:
        first, content = list(body["messages"]), []; use = dict(input_tokens=0, output_tokens=0, cache_creation_input_tokens=0, cache_read_input_tokens=0); searches = 0
        for _ in range(PAUSES):
            r = self._call({**body, "messages": first + ([{"role": "assistant", "content": content}] if content else [])}); u = r.get("usage") or {}
            content = content + (r.get("content") or []); searches += (u.get("server_tool_use") or {}).get("web_search_requests", 0) or 0
            for k in use: use[k] += u.get(k) or 0
            if r.get("stop_reason") != "pause_turn": break
        return _ns(dict(content=content, stop_reason=r.get("stop_reason"), model=r.get("model"), usage={**use, "server_tool_use": {"web_search_requests": searches}}))
