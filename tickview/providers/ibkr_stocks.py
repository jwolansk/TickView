"""Akcie a ETF Interactive Brokers mimo americké burzy (Xetra, Euronext, LSE…).

Americká akcie má v aplikaci holý symbol ("AAPL" = SMART v USD). Zahraniční
kotace nese burzu i měnu: "VWCE@IBIS2.EUR" – bez nich TWS kontrakt nenajde
(VWCE v USD neexistuje) nebo je nejednoznačný (SAP na IBIS v EUR i CHF).
Modul obsahuje jen čisté funkce a tabulky (bez spojení s TWS), aby šel testovat.
"""

from dataclasses import dataclass
from typing import Optional

from tickview.providers.ibkr_futures import CONTINUOUS_SUFFIX

# Primární burzy IB amerických akcií: kotace z nich se ukládá holým symbolem
# (SMART v USD), aby zůstaly platné dříve uložené symboly
US_EXCHANGES = frozenset({
    "NASDAQ", "NYSE", "ARCA", "AMEX", "BATS", "BYX", "IEX", "PINK", "ISLAND", "NYSENAT", "PSX", "LTSE", "MEMX",
})

# Seance sdílené více kódy IB jedné burzy (Xetra / Frankfurt, Milán, Londýn)
_GERMANY = ("Europe/Berlin", "09:00", "17:30")
_MILAN = ("Europe/Rome", "09:00", "17:30")
_LONDON = ("Europe/London", "08:00", "16:30")

# Hlavní seance zahraničních burz IB pro filtr RTH a volbu „Exchange“ u času
# grafu: (IANA pásmo, "HH:MM" od, "HH:MM" do) v místním čase burzy
STOCK_SESSIONS: dict[str, tuple[str, str, str]] = {
    "IBIS": _GERMANY,
    "IBIS2": _GERMANY,
    "FWB": _GERMANY,
    "FWB2": _GERMANY,
    "SWB": _GERMANY,
    "AEB": ("Europe/Amsterdam", "09:00", "17:30"),
    "SBF": ("Europe/Paris", "09:00", "17:30"),
    "ENEXT.BE": ("Europe/Brussels", "09:00", "17:30"),
    "BVL": ("Europe/Lisbon", "08:00", "16:30"),
    "BVME": _MILAN,
    "BVME.ETF": _MILAN,
    "BM": ("Europe/Madrid", "09:00", "17:30"),
    "EBS": ("Europe/Zurich", "09:00", "17:30"),
    "VSE": ("Europe/Vienna", "09:00", "17:30"),
    "LSE": _LONDON,
    "LSEETF": _LONDON,
    "ISED": ("Europe/Dublin", "08:00", "16:30"),
    "SFB": ("Europe/Stockholm", "09:00", "17:30"),
    "CPH": ("Europe/Copenhagen", "09:00", "17:00"),
    "OSE": ("Europe/Oslo", "09:00", "16:20"),
    "HEX": ("Europe/Helsinki", "10:00", "18:30"),
    "WSE": ("Europe/Warsaw", "09:00", "17:00"),
    "PRA": ("Europe/Prague", "09:00", "16:30"),
    "TSE": ("America/Toronto", "09:30", "16:00"),
    "ASX": ("Australia/Sydney", "10:00", "16:00"),
    "SEHK": ("Asia/Hong_Kong", "09:30", "16:00"),
    "TSEJ": ("Asia/Tokyo", "09:00", "15:30"),
}


@dataclass(frozen=True)
class StockListing:
    """Zahraniční kotace akcie / ETF.

    Atributy:
        ticker: symbol v TWS ("VWCE", "NOVO.B").
        exchange: primární burza IB ("IBIS2", "BVME.ETF").
        currency: měna kotace ("EUR").
    """

    ticker: str
    exchange: str
    currency: str

    @property
    def session(self) -> Optional[tuple[str, str, str]]:
        """Hlavní seance burzy; None = burza není v tabulce STOCK_SESSIONS."""
        return STOCK_SESSIONS.get(self.exchange)


def listing_symbol(ticker: str, exchange: str, currency: str) -> str:
    """Symbol aplikace pro kotaci z TWS: americká burza (nebo neznámá kotace) →
    holý ticker, jinak "TICKER@BURZA.MĚNA"."""
    if not exchange or not currency or exchange in US_EXCHANGES:
        return ticker
    return f"{ticker}@{exchange}.{currency}"


def stock_listing(symbol: str) -> Optional[StockListing]:
    """Rozloží "VWCE@IBIS2.EUR" na kotaci; holý symbol nebo futures ("VIX1!@CFE") → None."""
    ticker, at, rest = symbol.partition("@")
    # Futures "KOŘEN1!@BURZA" sdílí oddělovač "@" – pojistka, kdyby burza
    # futures měla tvar "X.ABC" a vypadala jako burza s měnou
    if not at or ticker.endswith(CONTINUOUS_SUFFIX):
        return None
    # Burza může obsahovat tečku ("BVME.ETF"), měna je vždy za poslední
    exchange, dot, currency = rest.rpartition(".")
    if not (ticker and dot and exchange and len(currency) == 3 and currency.isalpha()):
        return None
    return StockListing(ticker, exchange, currency)
