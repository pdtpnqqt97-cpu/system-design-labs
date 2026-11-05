"""DEMO in-memory data. NOT the real Market Data Store or User Data Store.

Field names are the stored (snake_case) names from the data model.
Prices are illustrative examples, not real market data.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

# Fixed "now" so examples and smoke tests are repeatable: 11:00 ET, trading hours.
NOW = datetime(2026, 11, 5, 16, 0, 0, tzinfo=timezone.utc)
PT = datetime(2026, 11, 5, 15, 45, 0, tzinfo=timezone.utc)  # provider_time, 15 min old


def _stock(symbol, name, exchange, sector, industry, listed_on, instrument_type="common", active=True, delisted_on=None):
    return {
        "symbol": symbol, "name": name, "exchange": exchange, "instrument_type": instrument_type,
        "sector": sector, "industry": industry, "currency": "USD", "country": "US",
        "active": active, "listed_on": listed_on, "delisted_on": delisted_on,
    }


STOCKS = {s["symbol"]: s for s in [
    _stock("AAPL", "Apple Inc.", "NASDAQ", "Technology", "Consumer Electronics", date(1980, 12, 12)),
    _stock("AMD", "Advanced Micro Devices, Inc.", "NASDAQ", "Technology", "Semiconductors", date(1979, 9, 27)),
    _stock("MSFT", "Microsoft Corporation", "NASDAQ", "Technology", "Software", date(1986, 3, 13)),
    _stock("NVDA", "NVIDIA Corporation", "NASDAQ", "Technology", "Semiconductors", date(1999, 1, 22)),
    _stock("INTC", "Intel Corporation", "NASDAQ", "Technology", "Semiconductors", date(1971, 10, 13)),
    _stock("TSLA", "Tesla, Inc.", "NASDAQ", "Consumer Cyclical", "Auto Manufacturers", date(2010, 6, 29)),
    _stock("JPM", "JPMorgan Chase & Co.", "NYSE", "Financial Services", "Banks", date(1969, 3, 5)),
    _stock("KO", "The Coca-Cola Company", "NYSE", "Consumer Defensive", "Beverages", date(1919, 9, 5)),
    _stock("TSM", "Taiwan Semiconductor Manufacturing Company Limited", "NYSE", "Technology", "Semiconductors",
           date(1997, 10, 9), instrument_type="adr"),
    _stock("XYZ", "Example Stale Corp.", "NYSE", None, None, date(2015, 5, 1)),
    _stock("OLDCO", "Old Delisted Co.", "NYSE", "Industrials", "Machinery", date(2001, 1, 2), active=False,
           delisted_on=date(2025, 6, 30)),
]}


def _p(last, prev, volume, provider_time=PT):
    return {"last_price": Decimal(last), "previous_close": Decimal(prev), "day_volume": volume,
            "currency": "USD", "provider_time": provider_time}


LATEST_PRICES = {
    "AAPL": _p("271.40", "268.95", 41200300),
    "AMD": _p("256.70", "247.18", 60100200),
    "MSFT": _p("512.30", "509.80", 18900400),
    "NVDA": _p("201.12", "192.81", 312004500),
    "INTC": _p("38.02", "39.17", 88000100),
    "TSLA": _p("452.10", "448.00", 98123400),
    "JPM": _p("301.55", "302.10", 7200500),
    "KO": _p("70.12", "70.12", 9100000),
    "TSM": _p("298.40", "291.05", 15300200),
    # XYZ: last accepted price is 110 min old -> unavailable
    "XYZ": _p("12.95", "12.40", 120000, provider_time=datetime(2026, 11, 5, 14, 10, tzinfo=timezone.utc)),
    # OLDCO: delisted, no current price
}


def _bars(symbol, start_close, days=30):
    out, d, close = [], date(2026, 11, 4), Decimal(start_close)
    while len(out) < days:
        if d.weekday() < 5:
            out.append({"trade_date": d, "open": close - Decimal("1.10"), "high": close + Decimal("1.40"),
                        "low": close - Decimal("2.05"), "close": close, "volume": 50000000 - len(out) * 100000})
            close -= Decimal("0.35")
        d -= timedelta(days=1)
    return list(reversed(out))


BARS = {"AAPL": _bars("AAPL", "268.95"), "MSFT": _bars("MSFT", "509.80")}

# DEMO access tokens -> external User id (`sub` from the Identity Provider).
TOKENS = {
    "demo-token-u123": "auth0|u-123",
    "demo-token-u777": "auth0|u-777",
}

# Watchlists keyed by owner (external User id): symbol -> added_at
WATCHLISTS = {
    "auth0|u-777": {"KO": datetime(2026, 11, 3, 14, 0, tzinfo=timezone.utc)},
}
