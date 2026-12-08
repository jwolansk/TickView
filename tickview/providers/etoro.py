"""Read-only market data from the official eToro Public API."""

from __future__ import annotations

import asyncio
import math
import os
import time as time_module
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Optional

import httpx

from tickview.config import load_config
from tickview.providers.base import (
    DAY_MS,
    TIMEFRAME_MS,
    Candle,
    DataProvider,
    RateLimiter,
    StreamItem,
    SymbolInfo,
    period_start,
    poll_latest_candles,
    utc_now_ms,
)

BASE_URL = "https://public-api.etoro.com"
MAX_CANDLES = 1000
INSTRUMENT_TTL_S = 24 * 3600
EXCHANGE_TTL_S = 24 * 3600
TICKER_TTL_S = 5.0
DAILY_CLOSE_TTL_S = 3600.0
CHART_POLL_S = 10.0


class EtoroProvider(DataProvider):
    """eToro public market data. This provider exposes no trading methods."""

    id = "etoro"
    name = "eToro"
    supports_stream = True
    is_live = False
    data_delay_ms = 0
    timeframes = {"1D": "OneDay", "1W": "OneWeek", "1M": None}
    aggregated = {"1M": "1D"}

    def __init__(self) -> None:
        config = load_config().get("etoro", {})
        self._api_key = os.environ.get("ETORO_API_KEY", "").strip() or str(config.get("api_key") or "").strip()
        self._user_key = os.environ.get("ETORO_USER_KEY", "").strip() or str(config.get("user_key") or "").strip()
        self._client: Optional[httpx.AsyncClient] = None
        # eToro documents up to 60 read requests per minute per user key.
        self._limiter = RateLimiter(min_interval=1.05)
        self._instruments: dict[str, dict] = {}
        self._instruments_loaded_at = 0.0
        self._exchanges: dict[int, str] = {}
        self._exchanges_loaded_at = 0.0
        self._ticker_cache: dict[str, tuple[float, dict]] = {}
        self._daily_close_cache: dict[str, tuple[float, float]] = {}
        self._daily_close_tasks: dict[str, asyncio.Task] = {}

    @property
    def configured(self) -> bool:
        return bool(self._api_key and self._user_key)

    def _headers(self) -> dict[str, str]:
        if not self.configured:
            raise RuntimeError("eToro is not configured. Set ETORO_API_KEY and ETORO_USER_KEY.")
        return {
            "Accept": "application/json",
            "x-api-key": self._api_key,
            "x-user-key": self._user_key,
            "x-request-id": str(uuid.uuid4()),
        }

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(base_url=BASE_URL, timeout=20.0)
        return self._client

    async def _get(self, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        client = await self._get_client()
        server_errors = 0
        while True:
            await self._limiter.acquire()
            response = await client.get(path, params=params, headers=self._headers())
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                self._limiter.penalize(float(retry_after) if retry_after else None)
                continue
            if response.status_code >= 500:
                server_errors += 1
                if server_errors > 3:
                    response.raise_for_status()
                self._limiter.penalize()
                continue
            response.raise_for_status()
            self._limiter.clear_backoff()
            return response.json()

    async def _load_exchanges(self) -> None:
        now = time_module.monotonic()
        if self._exchanges and now - self._exchanges_loaded_at < EXCHANGE_TTL_S:
            return
        data = await self._get("/api/v1/market-data/exchanges")
        self._exchanges = {
            int(row["exchangeID"]): str(row.get("exchangeDescription") or "")
            for row in data.get("exchangeInfo", [])
            if row.get("exchangeID") is not None
        }
        self._exchanges_loaded_at = now

    @staticmethod
    def _symbol_key(symbol: str) -> str:
        return symbol.strip().upper()

    def _remember(self, rows: list[dict]) -> None:
        for row in rows:
            symbol = row.get("symbol") or row.get("internalSymbolFull")
            instrument_id = row.get("instrumentId", row.get("instrumentID"))
            if symbol and instrument_id is not None:
                stored = dict(row)
                stored["instrumentId"] = int(instrument_id)
                self._instruments[self._symbol_key(str(symbol))] = stored
        self._instruments_loaded_at = time_module.monotonic()

    async def _lookup(self, symbol: str) -> dict:
        key = self._symbol_key(symbol)
        cached = self._instruments.get(key)
        now = time_module.monotonic()
        if cached and now - self._instruments_loaded_at < INSTRUMENT_TTL_S:
            return cached
        data = await self._get(
            "/api/v2/market-data/instruments",
            {"symbols": key, "pageSize": 100},
        )
        rows = data.get("results") or []
        await self._load_exchanges()
        self._remember(rows)
        match = self._instruments.get(key)
        if match is None:
            # Do not silently use a similar ticker or another exchange's security.
            raise LookupError(f"eToro instrument not found for {symbol}.")
        return match

    @staticmethod
    def _kind(row: dict) -> str:
        value = str(row.get("instrumentType") or row.get("type") or "").casefold()
        if any(word in value for word in ("stock", "equity")):
            return "stock"
        if any(word in value for word in ("etf", "fund")):
            return "fund"
        if any(word in value for word in ("forex", "currency")):
            return "forex"
        if any(word in value for word in ("crypto", "coin")):
            return "crypto"
        if "index" in value:
            return "index"
        if any(word in value for word in ("commodity", "metal", "oil")):
            return "commodity"
        if any(word in value for word in ("future", "forward")):
            return "futures"
        return ""

    async def search(self, query: str, limit: int = 30) -> list[SymbolInfo]:
        """Find exact symbol matches in eToro's market-data instrument catalog."""
        q = query.strip().upper()
        if not q:
            return []
        data = await self._get(
            "/api/v2/market-data/instruments",
            {"symbols": q, "pageSize": min(max(int(limit), 1), 100)},
        )
        rows = data.get("results") or []
        await self._load_exchanges()
        self._remember(rows)
        result = []
        for row in rows:
            symbol = row.get("symbol") or row.get("internalSymbolFull")
            if not symbol:
                continue
            exchange_id = row.get("exchangeId", row.get("exchangeID"))
            exchange = self._exchanges.get(int(exchange_id), "") if exchange_id is not None else ""
            name = str(row.get("instrumentName") or row.get("name") or symbol)
            result.append(SymbolInfo(
                provider_id=self.id,
                symbol=str(symbol).upper(),
                label=f"{symbol} – {name}",
                description=name,
                kind=self._kind(row),
                exchange=exchange or self.name,
            ))
        return result[:limit]

    async def describe(self, symbol: str) -> dict:
        row = await self._lookup(symbol)
        await self._load_exchanges()
        exchange_id = row.get("exchangeId", row.get("exchangeID"))
        exchange = self._exchanges.get(int(exchange_id), self.name) if exchange_id is not None else self.name
        return {
            "name": row.get("instrumentName") or row.get("name") or row.get("symbol") or symbol,
            "exchange": exchange,
        }

    async def _lookup_many(self, symbols: list[str]) -> dict[str, dict]:
        """Resolve several exact catalog symbols with batched instrument requests."""
        now = time_module.monotonic()
        keys = list(dict.fromkeys(self._symbol_key(symbol) for symbol in symbols if symbol))
        missing = [
            key for key in keys
            if key not in self._instruments or now - self._instruments_loaded_at >= INSTRUMENT_TTL_S
        ]
        for offset in range(0, len(missing), 100):
            chunk = missing[offset:offset + 100]
            if not chunk:
                continue
            data = await self._get(
                "/api/v2/market-data/instruments",
                {"symbols": ",".join(chunk), "pageSize": 100},
            )
            self._remember(data.get("results") or [])
        return {key: self._instruments[key] for key in keys if key in self._instruments}

    async def tickers(self, symbols: list[str]) -> dict[str, dict]:
        """Fetch batched current bid/ask rates for watchlist rows.

        The rates API omits daily percent change. This method uses a cached prior
        daily close and loads missing closes in the background.
        """
        now = time_module.monotonic()
        wanted = list(dict.fromkeys(self._symbol_key(symbol) for symbol in symbols if symbol))
        result: dict[str, dict] = {}
        missing = []
        for symbol in wanted:
            cached = self._ticker_cache.get(symbol)
            if cached and now - cached[0] < TICKER_TTL_S:
                result[symbol] = self._with_daily_change(symbol, cached[1])
            else:
                missing.append(symbol)
        if not missing:
            return result

        instruments = await self._lookup_many(missing)
        ids_to_symbols: dict[int, str] = {}
        for symbol in missing:
            instrument = instruments.get(symbol)
            if instrument and instrument.get("instrumentId") is not None:
                ids_to_symbols[int(instrument["instrumentId"])] = symbol

        instrument_ids = list(ids_to_symbols)
        for offset in range(0, len(instrument_ids), 1000):
            chunk = instrument_ids[offset:offset + 1000]
            if not chunk:
                continue
            data = await self._get(
                "/api/v2/market-data/rates",
                {"instrumentIds": ",".join(map(str, chunk))},
            )
            # The endpoint returns 206 when only some requested instruments have rates.
            for rate in data.get("results") or []:
                try:
                    instrument_id = int(rate["instrumentId"])
                    bid = float(rate["bid"]) if rate.get("bid") is not None else None
                    ask = float(rate["ask"]) if rate.get("ask") is not None else None
                    sides = [value for value in (bid, ask) if value is not None and value > 0]
                    if not sides or not all(math.isfinite(value) for value in sides):
                        continue
                    price = sum(sides) / len(sides)
                    symbol = ids_to_symbols.get(instrument_id)
                    if not symbol:
                        continue
                    quote = {
                        "price": price,
                        "quote_type": rate.get("quoteType"),
                        "date": rate.get("date"),
                    }
                    self._ticker_cache[symbol] = (time_module.monotonic(), quote)
                    result[symbol] = self._with_daily_change(symbol, quote)
                    close = self._daily_close_cache.get(symbol)
                    if not close or time_module.monotonic() - close[0] >= DAILY_CLOSE_TTL_S:
                        self._schedule_daily_close(symbol)
                except (KeyError, TypeError, ValueError, OverflowError):
                    continue
        return result

    def _with_daily_change(self, symbol: str, quote: dict) -> dict:
        """Add percent change from the prior daily close when it is cached."""
        result = dict(quote)
        cached = self._daily_close_cache.get(symbol)
        if cached and time_module.monotonic() - cached[0] < DAILY_CLOSE_TTL_S and cached[1] > 0:
            result["change_pct"] = (float(result["price"]) / cached[1] - 1.0) * 100.0
        return result

    def _schedule_daily_close(self, symbol: str) -> None:
        """Load a prior close in the background so quote refresh stays fast."""
        task = self._daily_close_tasks.get(symbol)
        if task is not None and not task.done():
            return

        async def load() -> None:
            try:
                end_ms = utc_now_ms()
                candles = await self.history(symbol, "1D", end_ms - 10 * DAY_MS, end_ms)
                if len(candles) >= 2 and candles[-2].close > 0:
                    self._daily_close_cache[symbol] = (time_module.monotonic(), candles[-2].close)
            except Exception:
                # Keep the quote available if eToro has no recent daily history.
                return
            finally:
                self._daily_close_tasks.pop(symbol, None)

        self._daily_close_tasks[symbol] = asyncio.create_task(load())

    async def current_quote(self, symbol: str) -> dict:
        """Return the current bid/ask quote for one symbol, when eToro provides it."""
        instrument = await self._lookup(symbol)
        instrument_id = instrument["instrumentId"]
        data = await self._get(
            "/api/v2/market-data/rates",
            {"instrumentIds": str(instrument_id)},
        )
        rates = data.get("rates") or data.get("results") or []
        for rate in rates:
            rate_id = rate.get("instrumentId", rate.get("instrumentID"))
            if rate_id is not None and int(rate_id) == instrument_id:
                return dict(rate)
        return {}

    @staticmethod
    def _candles(data: dict) -> list[Candle]:
        groups = data.get("candles") or []
        if not groups:
            return []
        result = []
        for row in groups[0].get("candles") or []:
            try:
                timestamp = datetime.fromisoformat(str(row["fromDate"]).replace("Z", "+00:00"))
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                result.append(Candle(
                    open_time=int(timestamp.timestamp() * 1000),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row.get("volume") or 0),
                ))
            except (KeyError, TypeError, ValueError):
                continue
        return sorted(result, key=lambda candle: candle.open_time)

    async def history(self, symbol: str, timeframe: str, start_ms: int, end_ms: int) -> list[Candle]:
        """Return available eToro candles in the requested range.

        eToro caps a response at 1,000 bars and documents no date cursor or offset.
        This method filters the one exposed response window; it does not invent older bars.
        """
        if timeframe in self.aggregated:
            return await self._aggregated_history(symbol, timeframe, start_ms, end_ms)
        if timeframe not in ("1D", "1W"):
            return []
        instrument = await self._lookup(symbol)
        interval = self.timeframes[timeframe]
        data = await self._get(
            f"/api/v1/market-data/instruments/{instrument['instrumentId']}/history/candles/asc/{interval}/{MAX_CANDLES}"
        )
        return [candle for candle in self._candles(data) if start_ms <= candle.open_time <= end_ms]

    def stream(self, symbol: str, timeframe: str) -> AsyncIterator[StreamItem]:
        """Poll current eToro rates and update the open chart candle every 10 seconds."""
        current: Candle | None = None
        current_period: int | None = None

        async def fetch_latest() -> list[Candle]:
            nonlocal current, current_period
            now_ms = utc_now_ms()
            period = period_start(now_ms, timeframe)
            if current is None or current_period != period:
                candles = await self.history(
                    symbol,
                    timeframe,
                    max(0, period - 2 * TIMEFRAME_MS[timeframe]),
                    now_ms,
                )
                current = next((candle for candle in candles if candle.open_time == period), None)
                current_period = period
            if current is None:
                return []

            quote = (await self.tickers([symbol])).get(self._symbol_key(symbol))
            if quote is None:
                return []
            price = float(quote["price"])
            current = Candle(
                open_time=current.open_time,
                open=current.open,
                high=max(current.high, price),
                low=min(current.low, price),
                close=price,
                volume=current.volume,
            )
            return [current]

        return poll_latest_candles(fetch_latest, CHART_POLL_S)

    def symbol_kind(self, symbol: str) -> str:
        row = self._instruments.get(self._symbol_key(symbol), {})
        return self._kind(row)

    def currencies(self, symbol: str) -> tuple[Optional[str], str]:
        row = self._instruments.get(self._symbol_key(symbol), {})
        text = str(row.get("symbol") or symbol).upper()
        kind = self._kind(row)
        if kind == "forex" and len(text) == 6 and text.isalpha():
            return text[:3], text[3:]
        currency = str(row.get("currency") or row.get("currencyCode") or "USD")
        return None, currency

    def exchange_timezone(self, symbol: str) -> str:
        # eToro candle timestamps are UTC. The market exchange can differ from the feed session.
        return "UTC"

    def reload_config(self) -> None:
        config = load_config().get("etoro", {})
        self._api_key = os.environ.get("ETORO_API_KEY", "").strip() or str(config.get("api_key") or "").strip()
        self._user_key = os.environ.get("ETORO_USER_KEY", "").strip() or str(config.get("user_key") or "").strip()

    async def close(self) -> None:
        tasks = list(self._daily_close_tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._daily_close_tasks.clear()
        if self._client is not None:
            await self._client.aclose()
            self._client = None
