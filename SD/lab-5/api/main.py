"""Personal Investment Dashboard API (Lab 5).

The routes, models, validation, errors, security and examples below are the
source of truth for the generated OpenAPI document (`generate_openapi.py`).

IMPORTANT - what is NOT real here:
  * Storage is an in-memory DEMO dataset (`demo_data.py`), not Market Data Store
    or User Data Store. Cache (L1/Redis from Lab 4) is not implemented.
  * Token verification is a DEMO lookup. The real AccessGuard verifies a JWT
    signed by the Identity Provider (JWKS) - marked NOT IMPLEMENTED below.
  * Rate limiting (429) is enforced by the Traffic Distributor (Lab 4), so it is
    documented here but not executed by this process.
"""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Optional
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Path, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import demo_data as db
from models import (
    SYMBOL_PATTERN,
    AddWatchlistItem,
    ErrorResponse,
    Exchange,
    InstrumentType,
    MarketOverview,
    Price,
    PriceBar,
    PriceHistory,
    PriceState,
    SessionState,
    StockDetail,
    StockPage,
    StockSummary,
    TrendingCategory,
    TrendingItem,
    TrendingPage,
    Watchlist,
    WatchlistItem,
)

ET = ZoneInfo("America/New_York")
WATCHLIST_MAX_ITEMS = 100

app = FastAPI(
    title="Personal Investment Dashboard API",
    version="1.0.0",
    summary="Delayed US market data and a private Watchlist",
    description=(
        "Public market reads (overview, trending, search/filter, Stock detail, latest accepted "
        "price, daily history) and owner-only Watchlist changes. All prices are delayed by the "
        "Market Data Provider (~15 min). Freshness is computed only from `providerTime`: "
        "`delayed` <= 20 min, `stale` 20-60 min, `unavailable` > 60 min or no price, `at_close` "
        "outside trading hours. A missing price is `null`, never `0`.\n\n"
        "Errors always use `{\"error\": {\"code\", \"message\"}}`. Rate limits return `429` with "
        "`Retry-After`; clients must wait before retrying."
    ),
    servers=[
        {"url": "https://api.pid.example", "description": "Production (example)"},
        {"url": "http://localhost:8000", "description": "Local development"},
    ],
)


# ======================================================================
# Errors
# ======================================================================


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, headers: Optional[dict] = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers


def error_json(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


@app.exception_handler(ApiError)
async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=error_json(exc.code, exc.message), headers=exc.headers)


FIELD_CODES = {
    "symbol": "invalid_symbol",
    "limit": "invalid_limit",
    "cursor": "invalid_cursor",
    "q": "invalid_query",
    "exchange": "invalid_exchange",
    "sector": "invalid_sector",
    "instrumentType": "invalid_instrument_type",
    "category": "invalid_category",
    "from": "invalid_date_range",
    "to": "invalid_date_range",
}


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """All input validation errors become 400 with the single error structure."""
    first = exc.errors()[0]
    loc = [str(p) for p in first.get("loc", [])]
    field = loc[-1] if loc else "request"
    code = FIELD_CODES.get(field, "invalid_request")
    if first.get("type") == "extra_forbidden":
        code = "invalid_request"
        message = f"unknown field '{field}' is not accepted"
    else:
        message = f"{field}: {first.get('msg', 'invalid value')}"
    return JSONResponse(status_code=400, content=error_json(code, message))


def err(description: str, code: str, message: str) -> dict:
    return {
        "model": ErrorResponse,
        "description": description,
        "content": {"application/json": {"example": error_json(code, message)}},
    }


R400 = lambda code, msg: {400: err("Invalid input", code, msg)}  # noqa: E731
R401 = {401: err("Authentication missing or invalid", "authentication_required", "Sign in to use the Dashboard")}
R429 = {
    429: {
        **err("Too many requests from this client", "rate_limited", "Too many requests, retry after the given time"),
        "headers": {"Retry-After": {"description": "Seconds to wait before retrying", "schema": {"type": "integer", "example": 2}}},
    }
}
R503 = lambda code, msg: {503: err("Storage unavailable or 2 s deadline exceeded", code, msg)}  # noqa: E731
R404_STOCK = {404: err("Stock is not in the supported scope", "stock_not_found", "No supported Stock has this symbol")}


# ======================================================================
# Authentication (AccessGuard)
# ======================================================================

bearer = HTTPBearer(auto_error=False, description="Access token (JWT) issued by the Identity Provider")


def current_user(creds: Annotated[Optional[HTTPAuthorizationCredentials], Depends(bearer)]) -> str:
    """Returns the external User id (`sub`).

    NOT IMPLEMENTED (real): verify JWT signature with the Identity Provider JWKS,
    check `exp`, `iss`, `aud`. DEMO: tokens are looked up in demo_data.TOKENS.
    """
    if creds is None or creds.scheme.lower() != "bearer":
        raise ApiError(401, "authentication_required", "Sign in to use the Dashboard")
    subject = db.TOKENS.get(creds.credentials)
    if subject is None:
        raise ApiError(401, "authentication_required", "Access token is invalid or expired")
    return subject


User = Annotated[str, Depends(current_user)]


# ======================================================================
# FreshnessPolicy and helpers
# ======================================================================


def now_utc() -> datetime:
    return db.NOW or datetime.now(timezone.utc)


def in_trading_hours(t: datetime) -> bool:
    """09:00-16:00 ET, Monday-Friday. NOT IMPLEMENTED: exchange holiday calendar."""
    et = t.astimezone(ET)
    return et.weekday() < 5 and (9, 0) <= (et.hour, et.minute) < (16, 0)


def session_state(t: datetime) -> SessionState:
    et = t.astimezone(ET)
    if et.weekday() >= 5:
        return SessionState.closed
    if (9, 0) <= (et.hour, et.minute) < (9, 30):
        return SessionState.pre_open
    return SessionState.open if in_trading_hours(t) else SessionState.closed


def fmt(d: Decimal) -> str:
    return str(d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def to_price(symbol: str, row: Optional[dict]) -> Price:
    """Builds the public Price and applies the freshness rule (CONS-1, Lab 2)."""
    now = now_utc()
    if row is None:
        return Price(symbol=symbol, price=None, previous_close=None, change=None, change_pct=None,
                     currency="USD", provider_time=None, state=PriceState.unavailable, age_seconds=None)
    age = int((now - row["provider_time"]).total_seconds())
    if in_trading_hours(now):
        state = PriceState.delayed if age <= 20 * 60 else PriceState.stale if age <= 60 * 60 else PriceState.unavailable
    else:
        state = PriceState.at_close
    if state is PriceState.unavailable:
        return Price(symbol=symbol, price=None, previous_close=fmt(row["previous_close"]), change=None, change_pct=None,
                     currency=row["currency"], provider_time=row["provider_time"], state=state, age_seconds=age)
    last, prev = row["last_price"], row["previous_close"]
    change = last - prev
    return Price(symbol=symbol, price=fmt(last), previous_close=fmt(prev), change=fmt(change),
                 change_pct=fmt(change / prev * 100), currency=row["currency"],
                 provider_time=row["provider_time"], state=state, age_seconds=age)


def get_stock_or_404(symbol: str) -> dict:
    stock = db.STOCKS.get(symbol)
    if stock is None:
        raise ApiError(404, "stock_not_found", "No supported Stock has this symbol")
    return stock


def encode_cursor(after: str, filters: dict) -> str:
    raw = json.dumps({"a": after, "f": filter_hash(filters)}).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str, filters: dict) -> str:
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        after = data["a"]
        same = data["f"] == filter_hash(filters)
    except Exception:  # noqa: BLE001
        raise ApiError(400, "invalid_cursor", "cursor is not valid")
    if not same:
        raise ApiError(400, "invalid_cursor", "cursor was created for different filters")
    return after


def filter_hash(filters: dict) -> str:
    return hashlib.sha256(json.dumps(filters, sort_keys=True, default=str).encode()).hexdigest()[:12]


SymbolPath = Annotated[str, Path(pattern=SYMBOL_PATTERN, description="Stock symbol, upper case", examples=["AAPL"])]
LimitQuery = lambda default, maximum: Query(ge=1, le=maximum, description=f"Page size, default {default}, max {maximum}")  # noqa: E731
CursorQuery = Query(max_length=200, description="Opaque `nextCursor` from the previous page; keep the same filters")


# ======================================================================
# Market data (public reads for authenticated Users)
# ======================================================================


def trending_items(category: TrendingCategory) -> list[TrendingItem]:
    rows = []
    for symbol, stock in db.STOCKS.items():
        p = to_price(symbol, db.LATEST_PRICES.get(symbol))
        if not stock["active"] or p.state in (PriceState.unavailable, PriceState.stale):
            continue
        rows.append((stock, p, db.LATEST_PRICES[symbol]))
    if category is TrendingCategory.gainers:
        rows = [r for r in rows if Decimal(r[1].change_pct) > 0]
        rows.sort(key=lambda r: (-Decimal(r[1].change_pct), r[0]["symbol"]))
    elif category is TrendingCategory.losers:
        rows = [r for r in rows if Decimal(r[1].change_pct) < 0]
        rows.sort(key=lambda r: (Decimal(r[1].change_pct), r[0]["symbol"]))
    else:
        rows.sort(key=lambda r: (-r[2]["day_volume"], r[0]["symbol"]))
    return [
        TrendingItem(rank=i + 1, symbol=s["symbol"], name=s["name"], price=p.price, change_pct=p.change_pct,
                     day_volume=raw["day_volume"], provider_time=p.provider_time, state=p.state)
        for i, (s, p, raw) in enumerate(rows)
    ]


@app.get(
    "/v1/market/overview",
    response_model=MarketOverview,
    tags=["Market data"],
    operation_id="getMarketOverview",
    summary="General market overview for US Stocks",
    description="Session state, advancing/declining counts and the top 5 of each trending category. "
    "Same result for every User (cacheable, Lab 4 case 2).",
    responses={**R401, **R429, **R503("overview_unavailable", "Overview is temporarily unavailable")},
)
def get_market_overview(_: User) -> MarketOverview:
    prices = [to_price(s, db.LATEST_PRICES.get(s)) for s, st in db.STOCKS.items() if st["active"]]
    usable = [p for p in prices if p.state not in (PriceState.unavailable,) and p.change is not None]
    times = [p.provider_time for p in usable if p.provider_time]
    return MarketOverview(
        market="US",
        session_state=session_state(now_utc()),
        as_of=max(times) if times else None,
        supported_stocks=len(db.STOCKS),
        advancing=sum(Decimal(p.change) > 0 for p in usable),
        declining=sum(Decimal(p.change) < 0 for p in usable),
        unchanged=sum(Decimal(p.change) == 0 for p in usable),
        top_gainers=trending_items(TrendingCategory.gainers)[:5],
        top_losers=trending_items(TrendingCategory.losers)[:5],
        most_active=trending_items(TrendingCategory.most_active)[:5],
        refreshing=False,
    )


@app.get(
    "/v1/stocks/trending",
    response_model=TrendingPage,
    tags=["Market data"],
    operation_id="listTrendingStocks",
    summary="List trending Stocks",
    description=(
        "Ordering: `gainers` by changePct descending, `losers` by changePct ascending, `most_active` by dayVolume "
        "descending; ties by symbol ascending. Only active Stocks whose price state is `delayed` or `at_close` are "
        "ranked; `stale` and `unavailable` prices are excluded."
    ),
    responses={**R400("invalid_category", "category must be gainers, losers or most_active"), **R401, **R429,
               **R503("trending_unavailable", "Trending Stocks are temporarily unavailable")},
)
def list_trending(
    _: User,
    category: Annotated[TrendingCategory, Query(description="Ranking to return", examples=["gainers"])] = TrendingCategory.gainers,
    limit: Annotated[int, LimitQuery(20, 50)] = 20,
    cursor: Annotated[Optional[str], CursorQuery] = None,
) -> TrendingPage:
    items = trending_items(category)
    filters = {"category": category.value}
    if cursor:
        after = decode_cursor(cursor, filters)
        idx = next((i for i, it in enumerate(items) if it.symbol == after), None)
        items = items[idx + 1:] if idx is not None else []
    page, rest = items[:limit], items[limit:]
    return TrendingPage(
        category=category,
        as_of=max((i.provider_time for i in page), default=None),
        items=page,
        next_cursor=encode_cursor(page[-1].symbol, filters) if rest else None,
    )


STOCK_LIST_EXAMPLES = {
    200: {
        "content": {
            "application/json": {
                "examples": {
                    "filteredPage": {
                        "summary": "Filtered page: exchange=NASDAQ&sector=Technology&limit=2",
                        "value": {
                            "items": [
                                {"symbol": "AAPL", "name": "Apple Inc.", "exchange": "NASDAQ", "instrumentType": "common", "sector": "Technology", "active": True},
                                {"symbol": "AMD", "name": "Advanced Micro Devices, Inc.", "exchange": "NASDAQ", "instrumentType": "common", "sector": "Technology", "active": True},
                            ],
                            "nextCursor": "eyJhIjogIkFNRCIsICJmIjogImMyMDQ2YTA5ZjExZCJ9",
                        },
                    },
                    "searchByName": {
                        "summary": "Search: q=micro",
                        "value": {
                            "items": [
                                {"symbol": "MSFT", "name": "Microsoft Corporation", "exchange": "NASDAQ", "instrumentType": "common", "sector": "Technology", "active": True},
                                {"symbol": "AMD", "name": "Advanced Micro Devices, Inc.", "exchange": "NASDAQ", "instrumentType": "common", "sector": "Technology", "active": True},
                            ],
                            "nextCursor": None,
                        },
                    },
                    "emptyResult": {
                        "summary": "Valid filter with no matches: q=zzzz",
                        "value": {"items": [], "nextCursor": None},
                    },
                }
            }
        }
    }
}


@app.get(
    "/v1/stocks",
    response_model=StockPage,
    tags=["Market data"],
    operation_id="listStocks",
    summary="Search and filter supported Stocks",
    description=(
        "`q` searches symbol and name (case-insensitive). Ordering with `q`: exact symbol match, then symbol prefix, "
        "then name contains, each group by symbol ascending. Without `q`: symbol ascending. Filters are applied "
        "before the page limit. Delisted Stocks are included only with `active=false` or `active` omitted."
    ),
    responses={**STOCK_LIST_EXAMPLES, **R400("invalid_limit", "limit must be between 1 and 100"), **R401, **R429,
               **R503("stocks_unavailable", "Stock list is temporarily unavailable")},
)
def list_stocks(
    _: User,
    q: Annotated[Optional[str], Query(min_length=1, max_length=50, description="Text in symbol or name", examples=["micro"])] = None,
    exchange: Annotated[Optional[Exchange], Query(description="Filter by exchange")] = None,
    sector: Annotated[Optional[str], Query(min_length=1, max_length=40, description="Filter by sector, exact match", examples=["Technology"])] = None,
    instrument_type: Annotated[Optional[InstrumentType], Query(alias="instrumentType", description="common or adr")] = None,
    active: Annotated[Optional[bool], Query(description="true = only traded Stocks; false = only delisted")] = True,
    limit: Annotated[int, LimitQuery(20, 100)] = 20,
    cursor: Annotated[Optional[str], CursorQuery] = None,
) -> StockPage:
    filters = {"q": q, "exchange": exchange, "sector": sector, "type": instrument_type, "active": active}
    rows = list(db.STOCKS.values())
    if exchange:
        rows = [r for r in rows if r["exchange"] == exchange.value]
    if sector:
        rows = [r for r in rows if r["sector"] == sector]
    if instrument_type:
        rows = [r for r in rows if r["instrument_type"] == instrument_type.value]
    if active is not None:
        rows = [r for r in rows if r["active"] == active]
    if q:
        ql = q.lower()

        def group(r: dict) -> int:
            s = r["symbol"].lower()
            return 0 if s == ql else 1 if s.startswith(ql) else 2 if ql in r["name"].lower() else 3

        rows = sorted((r for r in rows if group(r) < 3), key=lambda r: (group(r), r["symbol"]))
    else:
        rows.sort(key=lambda r: r["symbol"])
    if cursor:
        after = decode_cursor(cursor, filters)
        idx = next((i for i, r in enumerate(rows) if r["symbol"] == after), None)
        rows = rows[idx + 1:] if idx is not None else []
    page, rest = rows[:limit], rows[limit:]
    return StockPage(
        items=[StockSummary(**{k: r[k] for k in StockSummary.model_fields}) for r in page],
        next_cursor=encode_cursor(page[-1]["symbol"], filters) if rest else None,
    )


@app.get(
    "/v1/stocks/{symbol}",
    response_model=StockDetail,
    tags=["Market data"],
    operation_id="getStock",
    summary="Read Stock detail with its latest accepted price",
    responses={**R400("invalid_symbol", "symbol must be 1-10 characters: A-Z, 0-9, '.' or '-'"), **R401, **R404_STOCK, **R429,
               **R503("stock_unavailable", "Stock data is temporarily unavailable")},
)
def get_stock(symbol: SymbolPath, _: User) -> StockDetail:
    s = get_stock_or_404(symbol)
    return StockDetail(**{k: s[k] for k in StockDetail.model_fields if k != "latest_price"},
                       latest_price=to_price(symbol, db.LATEST_PRICES.get(symbol)))


@app.get(
    "/v1/stocks/{symbol}/price",
    response_model=Price,
    tags=["Market data"],
    operation_id="getStockPrice",
    summary="Read the latest accepted price of a Stock",
    description="Reads only stored accepted data (never calls the provider). `state=unavailable` returns 200 with "
    "`price: null`; storage failure returns 503. Cacheable (Lab 4 case 1).",
    responses={
        200: {
            "content": {
                "application/json": {
                    "examples": {
                        "delayed": {"summary": "Normal delayed price", "value": {
                            "symbol": "AAPL", "price": "271.40", "previousClose": "268.95", "change": "2.45", "changePct": "0.91",
                            "currency": "USD", "providerTime": "2026-11-05T15:45:00Z", "state": "delayed", "ageSeconds": 912}},
                        "unavailable": {"summary": "No accepted price within 60 min", "value": {
                            "symbol": "XYZ", "price": None, "previousClose": "12.40", "change": None, "changePct": None,
                            "currency": "USD", "providerTime": "2026-11-05T14:10:00Z", "state": "unavailable", "ageSeconds": 6612}},
                    }
                }
            }
        },
        **R400("invalid_symbol", "symbol must be 1-10 characters: A-Z, 0-9, '.' or '-'"), **R401, **R404_STOCK, **R429,
        **R503("price_unavailable", "Price is not available right now"),
    },
)
def get_stock_price(symbol: SymbolPath, _: User) -> Price:
    get_stock_or_404(symbol)
    return to_price(symbol, db.LATEST_PRICES.get(symbol))


@app.get(
    "/v1/stocks/{symbol}/history",
    response_model=PriceHistory,
    tags=["Market data"],
    operation_id="getStockHistory",
    summary="Read daily price history",
    description="Daily bars (interval 1d) ordered by tradeDate ascending. Default range: last 365 days. "
    "Maximum range: 10 years. Missing trading days are omitted, never filled with zeros.",
    responses={**R400("invalid_date_range", "from must be before to and the range must be at most 10 years"), **R401,
               **R404_STOCK, **R429, **R503("history_unavailable", "Price history is temporarily unavailable")},
)
def get_stock_history(
    symbol: SymbolPath,
    _: User,
    from_: Annotated[Optional[date], Query(alias="from", description="First trade date (inclusive)", examples=["2026-10-01"])] = None,
    to: Annotated[Optional[date], Query(description="Last trade date (inclusive), default today", examples=["2026-11-04"])] = None,
    limit: Annotated[int, LimitQuery(260, 1000)] = 260,
    cursor: Annotated[Optional[str], CursorQuery] = None,
) -> PriceHistory:
    get_stock_or_404(symbol)
    to = to or now_utc().date()
    from_ = from_ or (to - timedelta(days=365))
    if from_ > to or (to - from_).days > 3653:
        raise ApiError(400, "invalid_date_range", "from must be before to and the range must be at most 10 years")
    filters = {"s": symbol, "from": from_, "to": to}
    bars = [b for b in db.BARS.get(symbol, []) if from_ <= b["trade_date"] <= to]
    if cursor:
        after = decode_cursor(cursor, filters)
        bars = [b for b in bars if b["trade_date"].isoformat() > after]
    page, rest = bars[:limit], bars[limit:]
    return PriceHistory(
        symbol=symbol, interval="1d", currency="USD",
        bars=[PriceBar(trade_date=b["trade_date"], open=fmt(b["open"]), high=fmt(b["high"]), low=fmt(b["low"]),
                       close=fmt(b["close"]), volume=b["volume"]) for b in page],
        next_cursor=encode_cursor(page[-1]["trade_date"].isoformat(), filters) if rest else None,
    )


# ======================================================================
# Watchlist (owner-only; owner always comes from the access token)
# ======================================================================


def build_watchlist(owner: str) -> Watchlist:
    items = sorted(db.WATCHLISTS.get(owner, {}).items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    out = []
    for symbol, added_at in items:
        s = db.STOCKS[symbol]
        out.append(WatchlistItem(symbol=symbol, name=s["name"], active=s["active"], added_at=added_at,
                                 latest_price=to_price(symbol, db.LATEST_PRICES.get(symbol))))
    return Watchlist(item_count=len(out), max_items=WATCHLIST_MAX_ITEMS, items=out)


@app.get(
    "/v1/me/watchlist",
    response_model=Watchlist,
    tags=["Watchlist"],
    operation_id="getMyWatchlist",
    summary="Read the caller's private Watchlist",
    description="Returns all items (at most 100, so no pagination), newest first. A User without items gets an "
    "empty list. Reads the User Data Store primary, so a confirmed change is always visible (CONS-2).",
    responses={
        200: {"content": {"application/json": {"examples": {
            "withItems": {"summary": "Watchlist with one item", "value": {
                "itemCount": 1, "maxItems": 100, "items": [{
                    "symbol": "MSFT", "name": "Microsoft Corporation", "active": True, "addedAt": "2026-11-05T15:52:10Z",
                    "latestPrice": {"symbol": "MSFT", "price": "512.30", "previousClose": "509.80", "change": "2.50",
                                    "changePct": "0.49", "currency": "USD", "providerTime": "2026-11-05T15:45:00Z",
                                    "state": "delayed", "ageSeconds": 912}}]}},
            "empty": {"summary": "Empty Watchlist", "value": {"itemCount": 0, "maxItems": 100, "items": []}},
        }}}},
        **R401, **R429, **R503("watchlist_unavailable", "Watchlist is temporarily unavailable"),
    },
)
def get_my_watchlist(owner: User) -> Watchlist:
    return build_watchlist(owner)


@app.post(
    "/v1/me/watchlist/items",
    response_model=Watchlist,
    status_code=status.HTTP_201_CREATED,
    tags=["Watchlist"],
    operation_id="addWatchlistItem",
    summary="Add a Stock to the caller's Watchlist",
    description="Idempotent: `201` when added, `200` when the Stock was already present. Success is returned only "
    "after the durable write is confirmed. Body accepts only `symbol`; owner comes from the token.",
    responses={
        200: {"model": Watchlist, "description": "Stock was already in the Watchlist (no change)"},
        201: {"description": "Stock added; the returned Watchlist includes it"},
        **R400("invalid_request", "unknown field 'userId' is not accepted"),
        **R401,
        404: err("Stock is not in the supported scope", "stock_not_found", "No supported Stock has this symbol"),
        409: err("Watchlist already has the maximum number of items", "watchlist_full", "A Watchlist can hold at most 100 Stocks"),
        **R429,
        **R503("watchlist_unavailable", "Could not save the Watchlist, try again"),
    },
)
def add_watchlist_item(body: AddWatchlistItem, owner: User, response: Response) -> Watchlist:
    stock = get_stock_or_404(body.symbol)
    if not stock["active"]:
        raise ApiError(404, "stock_not_found", "Delisted Stocks cannot be added")
    items = db.WATCHLISTS.setdefault(owner, {})
    if body.symbol in items:
        response.status_code = status.HTTP_200_OK
    elif len(items) >= WATCHLIST_MAX_ITEMS:
        raise ApiError(409, "watchlist_full", "A Watchlist can hold at most 100 Stocks")
    else:
        items[body.symbol] = now_utc()  # DEMO: real code commits to User Data Store, then reports success
        response.headers["Location"] = f"/v1/me/watchlist/items/{body.symbol}"
    return build_watchlist(owner)


@app.delete(
    "/v1/me/watchlist/items/{symbol}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Watchlist"],
    operation_id="removeWatchlistItem",
    summary="Remove a Stock from the caller's Watchlist",
    response_class=Response,
    responses={
        **R400("invalid_symbol", "symbol must be 1-10 characters: A-Z, 0-9, '.' or '-'"),
        **R401,
        404: err("Stock is not in the caller's Watchlist", "watchlist_item_not_found", "This Stock is not in your Watchlist"),
        **R429,
        **R503("watchlist_unavailable", "Could not save the Watchlist, try again"),
    },
)
def remove_watchlist_item(symbol: SymbolPath, owner: User) -> Response:
    items = db.WATCHLISTS.get(owner, {})
    if symbol not in items:
        raise ApiError(404, "watchlist_item_not_found", "This Stock is not in your Watchlist")
    del items[symbol]  # DEMO: real code deletes in User Data Store and confirms before 204
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ======================================================================
# OpenAPI post-processing: validation errors are 400, never 422
# ======================================================================


def custom_openapi() -> dict:
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, summary=app.summary, description=app.description,
                         routes=app.routes, servers=app.servers)
    for path in schema["paths"].values():
        for op in path.values():
            op.get("responses", {}).pop("422", None)
    for name in ("HTTPValidationError", "ValidationError"):
        schema.get("components", {}).get("schemas", {}).pop(name, None)
    schema["security"] = [{"HTTPBearer": []}]
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi
