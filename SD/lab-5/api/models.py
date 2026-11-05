"""API models (camelCase) for the Personal Investment Dashboard.

Stored fields use snake_case (see SD/lab-5/README.md, section 1). The server maps
stored records to these public models. Derived values (change, changePct,
state, ageSeconds, itemCount) are computed when the response is built and are
never accepted from the client.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

SYMBOL_PATTERN = r"^[A-Z][A-Z0-9.\-]{0,9}$"


class ApiModel(BaseModel):
    """Base model: Python snake_case attributes, camelCase JSON names."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        serialize_by_alias=True,
    )


class InputModel(ApiModel):
    """Request bodies accept only documented fields."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        serialize_by_alias=True,
        extra="forbid",
    )


# ---------------------------------------------------------------- enums


class Exchange(str, Enum):
    NASDAQ = "NASDAQ"
    NYSE = "NYSE"


class InstrumentType(str, Enum):
    common = "common"
    adr = "adr"


class PriceState(str, Enum):
    """Freshness rule CONS-1 from Lab 2, computed from providerTime."""

    delayed = "delayed"  # trading hours, age <= 20 min
    stale = "stale"  # trading hours, 20 min < age <= 60 min
    at_close = "at_close"  # outside trading hours, last session close
    unavailable = "unavailable"  # no accepted price or age > 60 min


class SessionState(str, Enum):
    pre_open = "pre_open"
    open = "open"
    closed = "closed"


class TrendingCategory(str, Enum):
    gainers = "gainers"
    losers = "losers"
    most_active = "most_active"


# ---------------------------------------------------------------- errors


class ErrorBody(ApiModel):
    code: str = Field(description="Stable machine-readable code", examples=["invalid_symbol"])
    message: str = Field(description="Human-readable explanation", examples=["symbol must be 1-10 characters: A-Z, 0-9, '.' or '-'"])


class ErrorResponse(ApiModel):
    error: ErrorBody


# ---------------------------------------------------------------- prices


class Price(ApiModel):
    symbol: str = Field(examples=["AAPL"])
    price: Optional[str] = Field(
        description="Last accepted price as a decimal string; null when state is unavailable. Never 0 for a missing price.",
        examples=["271.40"],
    )
    previous_close: Optional[str] = Field(examples=["268.95"])
    change: Optional[str] = Field(description="Derived: price - previousClose", examples=["2.45"])
    change_pct: Optional[str] = Field(description="Derived: change / previousClose x 100, 2 decimals", examples=["0.91"])
    currency: str = Field(examples=["USD"])
    provider_time: Optional[datetime] = Field(
        description="When the Market Data Provider observed the price. Freshness is computed only from this time.",
        examples=["2026-11-05T15:45:00Z"],
    )
    state: PriceState = Field(examples=["delayed"])
    age_seconds: Optional[int] = Field(description="Derived: now - providerTime in seconds", examples=[912])

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        serialize_by_alias=True,
        json_schema_extra={
            "examples": [
                {
                    "symbol": "AAPL",
                    "price": "271.40",
                    "previousClose": "268.95",
                    "change": "2.45",
                    "changePct": "0.91",
                    "currency": "USD",
                    "providerTime": "2026-11-05T15:45:00Z",
                    "state": "delayed",
                    "ageSeconds": 912,
                }
            ]
        },
    )


# ---------------------------------------------------------------- stocks


class StockSummary(ApiModel):
    symbol: str = Field(examples=["AAPL"])
    name: str = Field(examples=["Apple Inc."])
    exchange: Exchange
    instrument_type: InstrumentType
    sector: Optional[str] = Field(description="null when the provider gives no sector", examples=["Technology"])
    active: bool = Field(description="false when the Stock is delisted; history stays readable", examples=[True])


class StockDetail(StockSummary):
    industry: Optional[str] = Field(examples=["Consumer Electronics"])
    currency: str = Field(examples=["USD"])
    country: str = Field(examples=["US"])
    listed_on: Optional[date] = Field(examples=["1980-12-12"])
    delisted_on: Optional[date] = Field(description="null while the Stock is active", examples=[None])
    latest_price: Price


class StockPage(ApiModel):
    items: list[StockSummary]
    next_cursor: Optional[str] = Field(description="Opaque token for the next page; null at the end", examples=[None])


class TrendingItem(ApiModel):
    rank: int = Field(ge=1, examples=[1])
    symbol: str = Field(examples=["NVDA"])
    name: str = Field(examples=["NVIDIA Corporation"])
    price: str = Field(examples=["201.12"])
    change_pct: str = Field(examples=["4.31"])
    day_volume: int = Field(examples=[312004500])
    provider_time: datetime = Field(examples=["2026-11-05T15:45:00Z"])
    state: PriceState = Field(examples=["delayed"])


class TrendingPage(ApiModel):
    category: TrendingCategory
    as_of: Optional[datetime] = Field(description="Newest providerTime used in the ranking", examples=["2026-11-05T15:45:00Z"])
    items: list[TrendingItem]
    next_cursor: Optional[str] = Field(examples=[None])


class MarketOverview(ApiModel):
    market: str = Field(examples=["US"])
    session_state: SessionState
    as_of: Optional[datetime] = Field(examples=["2026-11-05T15:45:00Z"])
    supported_stocks: int = Field(examples=[5273])
    advancing: int = Field(description="Derived count of Stocks with change > 0", examples=[3120])
    declining: int = Field(description="Derived count of Stocks with change < 0", examples=[1980])
    unchanged: int = Field(examples=[173])
    top_gainers: list[TrendingItem] = Field(description="First 5 of /v1/stocks/trending?category=gainers")
    top_losers: list[TrendingItem]
    most_active: list[TrendingItem]
    refreshing: bool = Field(description="true when a cached Overview is older than 30 s and is being refreshed", examples=[False])


class PriceBar(ApiModel):
    trade_date: date = Field(examples=["2026-11-04"])
    open: str = Field(examples=["269.10"])
    high: str = Field(examples=["272.30"])
    low: str = Field(examples=["267.85"])
    close: str = Field(examples=["268.95"])
    volume: int = Field(examples=[51234000])


class PriceHistory(ApiModel):
    symbol: str = Field(examples=["AAPL"])
    interval: str = Field(description="Only 1d in the first version", examples=["1d"])
    currency: str = Field(examples=["USD"])
    bars: list[PriceBar]
    next_cursor: Optional[str] = Field(examples=[None])


# ---------------------------------------------------------------- watchlist


class WatchlistItem(ApiModel):
    symbol: str = Field(examples=["MSFT"])
    name: str = Field(examples=["Microsoft Corporation"])
    active: bool = Field(examples=[True])
    added_at: datetime = Field(examples=["2026-11-05T15:52:10Z"])
    latest_price: Price


class Watchlist(ApiModel):
    item_count: int = Field(description="Derived: number of items", examples=[1])
    max_items: int = Field(examples=[100])
    items: list[WatchlistItem] = Field(description="Ordered by addedAt, newest first")


class AddWatchlistItem(InputModel):
    symbol: str = Field(pattern=SYMBOL_PATTERN, examples=["MSFT"], description="Symbol of a supported Stock")
