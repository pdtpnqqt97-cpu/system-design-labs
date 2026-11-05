"""Calls the API in-process (pure ASGI, no extra packages) and prints status + body.

Run from this folder:  python smoke_test.py
"""

import asyncio
import json

from main import app


async def call(method, path, token="demo-token-u123", body=None):
    query = ""
    if "?" in path:
        path, query = path.split("?", 1)
    headers = [(b"host", b"localhost")]
    if token:
        headers.append((b"authorization", f"Bearer {token}".encode()))
    data = json.dumps(body).encode() if body is not None else b""
    if body is not None:
        headers.append((b"content-type", b"application/json"))
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
             "path": path, "raw_path": path.encode(), "query_string": query.encode(), "headers": headers,
             "server": ("localhost", 8000), "client": ("127.0.0.1", 5000), "root_path": ""}
    sent, out = False, {"body": b""}

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": data, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(msg):
        if msg["type"] == "http.response.start":
            out["status"] = msg["status"]
        elif msg["type"] == "http.response.body":
            out["body"] += msg.get("body", b"")

    await app(scope, receive, send)
    return out["status"], (json.loads(out["body"]) if out["body"] else None)


CASES = [
    ("GET", "/v1/stocks/trending?category=gainers&limit=3", "demo-token-u123", None),
    ("GET", "/v1/stocks?exchange=NASDAQ&sector=Technology&limit=2", "demo-token-u123", None),
    ("GET", "/v1/stocks?q=zzzz", "demo-token-u123", None),
    ("GET", "/v1/stocks/AAPL", "demo-token-u123", None),
    ("GET", "/v1/stocks/XYZ/price", "demo-token-u123", None),
    ("GET", "/v1/stocks/AAPL/history?from=2026-10-29&to=2026-11-04", "demo-token-u123", None),
    ("GET", "/v1/me/watchlist", "demo-token-u123", None),
    ("POST", "/v1/me/watchlist/items", "demo-token-u123", {"symbol": "MSFT"}),
    ("POST", "/v1/me/watchlist/items", "demo-token-u123", {"symbol": "MSFT"}),
    ("GET", "/v1/me/watchlist", "demo-token-u123", None),
    ("POST", "/v1/me/watchlist/items", "demo-token-u123", {"symbol": "MSFT", "userId": "auth0|u-777"}),
    ("DELETE", "/v1/me/watchlist/items/KO", "demo-token-u123", None),
    ("GET", "/v1/stocks/aapl!", "demo-token-u123", None),
    ("GET", "/v1/stocks?limit=500", "demo-token-u123", None),
    ("GET", "/v1/stocks/NOPE", "demo-token-u123", None),
    ("GET", "/v1/me/watchlist", None, None),
]

if __name__ == "__main__":
    for method, path, token, body in CASES:
        status, data = asyncio.run(call(method, path, token, body))
        print(f"\n### {method} {path}" + (f"  body={json.dumps(body)}" if body else "") + ("" if token else "  (no token)"))
        print(f"-> {status}")
        print(json.dumps(data, indent=2, ensure_ascii=False) if data is not None else "(no body)")
