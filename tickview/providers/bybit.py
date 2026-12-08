"""Read-only market data from Bybit public Spot endpoints."""

from __future__ import annotations

import asyncio
import time as time_module
from typing import Any, Optional

import httpx

from tickview.providers.base import Candle, DataProvider, RateLimiter, SymbolInfo

REST_BASE_URL = "https://api.bybit.com"
SYMBOLS_TTL_S = 24 * 60 * 60
KLINE_PAGE_LIMIT = 1000
MAX_KLINE_PAGES = 100


class BybitProvider(DataProvider):
    """Bybit Spot market data. Public market-data endpoints need no API key."""

    id = "bybit"
    name = "Bybit Spot"
    supports_stream = False
    is_live = False
    data_delay_ms = 60_000

    def __init__(self) -> None:
        # Bybit provides native daily, weekly, and monthly bars.
        self.timeframes = {
            "1m": "1",
            "3m": "3",
            "5m": "5",
            "15m": "15",
            "30m": "30",
            "1h": "60",
            "2h": "120",
            "4h": "240",
            "6h": "360",
            "12h": "720",
            "1D": "D",
            "1W": "W",
            "1M": "M",
        }
        self._client: Optional[httpx.AsyncClient] = None
        self._limiter = RateLimiter(min_interval=0.15)
        self._symbols: list[SymbolInfo] = []
        self._symbols_loaded_at = 0.0
        self._pairs: dict[str, tuple[Optional[str], Optional[str]]] = {}

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(base_url=REST_BASE_URL, timeout=20.0)
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _request(self, path: str, params: dict[str, Any]) -> dict:
        """Send a rate-limited public GET and check both HTTP and Bybit status."""
        client = await self._get_client()
        for attempt in range(5):
            await self._limiter.acquire()
            try:
                response = await client.get(path, params=params)
            except httpx.TransportError:
                if attempt == 4:
                    raise
                self._limiter.penalize()
                continue

            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                self._limiter.penalize(float(retry_after) if retry_after else None)
                continue
            if response.status_code >= 500:
                if attempt == 4:
                    response.raise_for_status()
                self._limiter.penalize()
                continue
            response.raise_for_status()
            payload = response.json()
            ret_code = payload.get("retCode", 0)
            if ret_code == 10006:
                self._limiter.penalize()
                continue
            if ret_code != 0:
                raise RuntimeError(
                    f"Bybit GET {path} failed ({ret_code}): {payload.get('retMsg', 'unknown error')}"
                )
            self._limiter.clear_backoff()
            return payload
        raise RuntimeError(f"Bybit GET {path} failed after retries")

    async def _ensure_symbols(self) -> None:
        now = time_module.monotonic()
        if self._symbols and now - self._symbols_loaded_at < SYMBOLS_TTL_S:
            return
        payload = await self._request(
            "/v5/market/instruments-info",
            {"category": "spot"},
        )
        rows = (payload.get("result") or {}).get("list") or []
        symbols: list[SymbolInfo] = []
        pairs: dict[str, tuple[Optional[str], Optional[str]]] = {}
        for row in rows:
            if row.get("status") != "Trading":
                continue
            symbol = str(row.get("symbol") or "").upper()
            base = row.get("baseCoin")
            quote = row.get("quoteCoin")
            if not symbol:
                continue
            pairs[symbol] = (base, quote)
            symbols.append(
                SymbolInfo(
                    provider_id=self.id,
                    symbol=symbol,
                    label=f"{symbol} – {base}/{quote}",
                    description=f"{base} / {quote}",
                    kind="crypto",
                    exchange=self.name,
                )
            )
        self._symbols = sorted(symbols, key=lambda item: item.symbol)
        self._pairs = pairs
        self._symbols_loaded_at = now

    async def _lookup_exact(self, symbol: str) -> Optional[SymbolInfo]:
        """Use Bybit's exact symbol filter if the broad Spot list omitted it."""
        q = symbol.strip().upper()
        try:
            payload = await self._request(
                "/v5/market/instruments-info",
                {"category": "spot", "symbol": q},
            )
        except RuntimeError as exc:
            # Bybit returns retCode 10001 for an unknown or malformed symbol.
            if "(10001)" in str(exc):
                return None
            raise
        rows = (payload.get("result") or {}).get("list") or []
        row = next(
            (item for item in rows
             if str(item.get("symbol") or "").upper() == q and item.get("status") == "Trading"),
            None,
        )
        if row is None:
            return None
        base, quote = row.get("baseCoin"), row.get("quoteCoin")
        self._pairs[q] = (base, quote)
        info = SymbolInfo(
            provider_id=self.id,
            symbol=q,
            label=f"{q} – {base}/{quote}",
            description=f"{base} / {quote}",
            kind="crypto",
            exchange=self.name,
        )
        self._symbols = sorted(
            [item for item in self._symbols if item.symbol != q] + [info],
            key=lambda item: item.symbol,
        )
        return info

    def symbol_kind(self, symbol: str) -> str:
        return "crypto"

    def currencies(self, symbol: str) -> tuple[Optional[str], str]:
        pair = self._pairs.get(symbol.upper())
        if pair and pair[0] and pair[1]:
            return pair[0], pair[1]
        for quote in ("USDT", "USDC", "BTC", "ETH", "EUR", "USD"):
            if symbol.upper().endswith(quote) and len(symbol) > len(quote):
                return symbol.upper()[:-len(quote)], quote
        return None, "USDT"

    def exchange_timezone(self, symbol: str) -> str:
        return "UTC"

    async def describe(self, symbol: str) -> dict:
        await self._ensure_symbols()
        base, quote = self._pairs.get(symbol.upper(), (None, None))
        name = f"{base} / {quote}" if base and quote else symbol.upper()
        return {"name": name, "exchange": self.name}

    async def search(self, query: str, limit: int = 30) -> list[SymbolInfo]:
        await self._ensure_symbols()
        q = query.strip().upper()
        if not q:
            popular = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT")
            by_symbol = {item.symbol: item for item in self._symbols}
            return [by_symbol[symbol] for symbol in popular if symbol in by_symbol][:limit]
        exact = [item for item in self._symbols if item.symbol == q]
        if not exact:
            item = await self._lookup_exact(q)
            if item is not None:
                exact = [item]
        prefix = sorted(
            (item for item in self._symbols if item.symbol.startswith(q) and item.symbol != q),
            key=lambda item: (not item.symbol.endswith("USDT"), item.symbol),
        )
        contains = sorted(
            (item for item in self._symbols if q in item.symbol and not item.symbol.startswith(q)),
            key=lambda item: (not item.symbol.endswith("USDT"), item.symbol),
        )
        return (exact + prefix + contains)[:limit]

    async def history(
        self, symbol: str, timeframe: str, start_ms: int, end_ms: int
    ) -> list[Candle]:
        interval = self.timeframes[timeframe]
        start = max(0, int(start_ms))
        end = int(end_ms)
        candles: dict[int, Candle] = {}
        pages = 0

        # Bybit returns newest-first. Move the end cursor back to the oldest
        # candle on each full page to cover long date ranges without gaps.
        while start <= end and pages < MAX_KLINE_PAGES:
            pages += 1
            payload = await self._request(
                "/v5/market/kline",
                {
                    "category": "spot",
                    "symbol": symbol.upper(),
                    "interval": interval,
                    "start": start,
                    "end": end,
                    "limit": KLINE_PAGE_LIMIT,
                },
            )
            rows = (payload.get("result") or {}).get("list") or []
            if not rows:
                break
            parsed: list[Candle] = []
            for row in rows:
                candle = Candle(
                    open_time=int(row[0]),
                    open=float(row[1]),
                    high=float(row[2]),
                    low=float(row[3]),
                    close=float(row[4]),
                    volume=float(row[5]),
                )
                if start <= candle.open_time <= int(end_ms):
                    parsed.append(candle)
                    candles[candle.open_time] = candle
            if len(rows) < KLINE_PAGE_LIMIT or not parsed:
                break
            oldest = min(candle.open_time for candle in parsed)
            next_end = oldest - 1
            if next_end >= end:
                break
            end = next_end

        return [candles[key] for key in sorted(candles)]

    async def tickers(self, symbols: list[str]) -> dict[str, dict]:
        """Return current price and 24-hour percentage change for watchlist rows."""
        result: dict[str, dict] = {}
        for symbol in dict.fromkeys(item.upper() for item in symbols if item):
            try:
                payload = await self._request(
                    "/v5/market/tickers",
                    {"category": "spot", "symbol": symbol},
                )
                rows = (payload.get("result") or {}).get("list") or []
                if not rows:
                    continue
                row = rows[0]
                result[symbol] = {
                    "price": float(row["lastPrice"]),
                    "change_pct": float(row["price24hPcnt"]) * 100,
                }
            except (httpx.HTTPError, KeyError, TypeError, ValueError, RuntimeError):
                continue
        return result
