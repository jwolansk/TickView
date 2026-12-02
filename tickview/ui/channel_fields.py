"""Pole dialogu Settings paralelního kanálu jako v TradingView.

Záložka Style: 7 úrovní (zobrazení, hodnota, barva a čára; čáry 0 a 1 jsou
vždy vidět), prodloužení a pozadí. Záložka Coordinates: cena a číslo baru
obou bodů první čáry a cenový posun druhé čáry (šířka kanálu).
"""

from nicegui import ui

from tickview.i18n import tr
from tickview.logic.styles import (
    CHANNEL_FIXED_LEVELS,
    CHANNEL_LEVEL_VALUES,
    DEFAULT_DRAWING_COLOR,
    DRAWING_LINE_WIDTHS,
    FIB_EXTENDS,
    FIB_MAX_LEVEL,
    channel_background_color,
)
from tickview.ui.color_button import ColorButton
from tickview.ui.plot_style_button import PlotStyleButton

# Index čáry 0 v úrovních (nese barvu, šířku a styl kresby)
ZERO_INDEX = CHANNEL_LEVEL_VALUES.index(0)


def _number(css: str, **kwargs) -> ui.number:
    """Prázdné číselné pole souřadnic (kwargs = krok a formát)."""
    return ui.number(value=None, **kwargs).props("outlined dense").classes(css)


def channel_price_offset(prices: list[float], bars: list[int], third_price: float, third_bar: int) -> float:
    """Cenový posun druhé čáry kanálu od první (Price offset v Coordinates).

    Druhá čára prochází třetím bodem rovnoběžně s první; posun je rozdíl ceny
    třetího bodu a ceny první čáry na jeho baru (lineární cenová osa).

    Parametry:
        prices, bars: ceny a čísla barů dvou bodů první čáry.
        third_price, third_bar: cena a číslo baru třetího bodu.
    """
    span = bars[1] - bars[0]
    slope = (prices[1] - prices[0]) / span if span else 0.0
    return third_price - (prices[0] + slope * (third_bar - bars[0]))


class ChannelFields:
    """Pole záložek Style a Coordinates paralelního kanálu.

    Prvky se vytvoří metodami build_* v aktuálním kontejneru NiceGUI; fill /
    values převádějí barvu a volby kresby, fill_coordinates / coordinates
    body kresby.
    """

    def __init__(self) -> None:
        # Úrovně po pozicích: (zobrazení nebo None u pevné čáry, hodnota, barva a čára)
        self.levels: list[tuple[ui.checkbox | None, ui.number, PlotStyleButton]] = []
        # Pole souřadnic: [(cena, bar)] pro body #1 a #2 a cenový posun druhé čáry
        self.points: list[tuple[ui.number, ui.number]] = []
        self.offset: ui.number | None = None

    def build_style(self) -> ui.column:
        """Záložka Style; vrátí sloupec polí (dialog ho skrývá u jiných kreseb)."""
        with ui.column().classes("indicator-style-group w-full") as column:
            # Úrovně v jednom sloupci jako v TradingView: zaškrtnutí, hodnota, barva a čára
            with ui.element("div").classes("channel-levels-grid w-full"):
                for value in CHANNEL_LEVEL_VALUES:
                    fixed = value in CHANNEL_FIXED_LEVELS
                    if fixed:
                        # Pevná čára nemá zaškrtnutí – prázdná buňka mřížky
                        check = None
                        ui.element("div")
                    else:
                        check = ui.checkbox().props("dense").classes("tv-check fib-level-check")
                    number = ui.number(value=value, min=-FIB_MAX_LEVEL, max=FIB_MAX_LEVEL, step=0.25).props(
                        "outlined dense" + (" readonly" if fixed else "")
                    ).classes("fib-level-value")
                    button = PlotStyleButton(
                        {"color": DEFAULT_DRAWING_COLOR, "width": 1.5, "lineStyle": "solid"},
                        title=tr("Barva a čára úrovně"),
                        # Šířky čar kreseb včetně 1,5 px
                        widths=DRAWING_LINE_WIDTHS,
                    )
                    self.levels.append((check, number, button))
            with ui.row().classes("param-row w-full"):
                ui.label("Extend").classes("fib-label")
                self.extend = ui.select(FIB_EXTENDS, value="none").props(
                    "outlined dense options-dense"
                ).classes("param-control")
            with ui.row().classes("param-row w-full"):
                self.background = ui.checkbox("Background").classes("param-check tv-check fib-label")
                self.background_color = ColorButton(
                    channel_background_color(DEFAULT_DRAWING_COLOR), title=tr("Barva pozadí")
                )
        return column

    def build_coordinates(self) -> ui.column:
        """Záložka Coordinates: cena a bar bodů první čáry a posun druhé; vrátí sloupec polí."""
        with ui.column().classes("indicator-style-group w-full") as column:
            for index in (1, 2):
                with ui.row().classes("param-row w-full"):
                    ui.label(f"#{index} (price, bar)").classes("fib-label")
                    price = _number("fib-coord-price")
                    bar = _number("fib-coord-bar", step=1, format="%d")
                self.points.append((price, bar))
            with ui.row().classes("param-row w-full"):
                ui.label("Price offset").classes("fib-label")
                self.offset = _number("fib-coord-price")
            ui.label(tr("Bary se číslují od první načtené svíčky grafu.")).classes("settings-note")
        return column

    @property
    def price_fields(self) -> list[ui.number]:
        """Cenová pole záložky Coordinates (přesnost nastaví dialog podle instrumentu)."""
        return [price for price, _bar in self.points] + [self.offset]

    def fill(self, options: dict) -> None:
        """Vyplní záložku Style z normalizovaných voleb kanálu (normalize_drawing_style).

        Parametry:
            options: normalizované volby včetně "levels" (7 úrovní), "extend" a pozadí.
        """
        for (check, number, button), level in zip(self.levels, options["levels"]):
            if check is not None:
                check.value = level["visible"]
            number.value = level["value"]
            button.value = {"color": level["color"], "width": level["width"], "lineStyle": level["lineStyle"]}
        self.extend.value = options["extend"]
        self.background.value = options["background"]
        self.background_color.value = options["backgroundColor"]

    def values(self) -> tuple[str | None, dict]:
        """Barva kresby (čáry 0) a volby záložky Style včetně šířky a stylu čáry kresby."""
        levels = []
        for check, number, button in self.levels:
            style = button.value or {}
            levels.append({
                "visible": True if check is None else check.value,
                "value": number.value,
                "color": style.get("color"),
                "width": style.get("width"),
                "lineStyle": style.get("lineStyle"),
            })
        zero = levels[ZERO_INDEX]
        options = {
            "width": zero["width"],
            "lineStyle": zero["lineStyle"],
            "levels": levels,
            "extend": self.extend.value,
            "background": self.background.value,
            "backgroundColor": self.background_color.value,
        }
        return zero["color"], options

    def fill_coordinates(self, points: list[dict], bars, digits: int) -> list[float] | None:
        """Vyplní záložku Coordinates; vrátí zobrazené hodnoty [cena #1, cena #2, posun] (None = chybí bary).

        Parametry:
            points: body kresby [{"time", "price"}] (třetí bod určuje druhou čáru).
            bars: pořadová čísla barů tří bodů z grafu (jiný tvar = prázdná pole).
            digits: počet desetinných míst ceny instrumentu.
        """
        valid = isinstance(bars, list) and len(bars) == 3 and len(points) >= 3
        for index, (price, bar) in enumerate(self.points):
            point = points[index] if index < len(points) else None
            price.value = round(point["price"], digits) if point else None
            bar.value = bars[index] if valid else None
        if not valid:
            self.offset.value = None
            return None
        offset = channel_price_offset([p["price"] for p in points[:2]], bars[:2], points[2]["price"], bars[2])
        self.offset.value = round(offset, digits)
        return [price.value for price, _bar in self.points] + [self.offset.value]

    def coordinates(self) -> tuple[list[float], list[int], float] | None:
        """Ceny a bary bodů první čáry a cenový posun; neplatné / prázdné pole = None."""
        try:
            prices = [float(price.value) for price, _bar in self.points]
            bars = [int(bar.value) for _price, bar in self.points]
            offset = float(self.offset.value)
        except (TypeError, ValueError):
            return None
        return prices, bars, offset
