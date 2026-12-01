"""Pole dialogu Settings kresby Fibonacci retracement / extension jako v TradingView.

Záložka Style: trendová čára, čáry úrovní, prodloužení, 24 úrovní
(zobrazení, hodnota, barva) ve dvou sloupcích, jedna barva pro všechny
úrovně, pozadí s průhledností, obrácení, ceny, popisky úrovní a jejich
umístění. Záložka Coordinates: cena a číslo baru obou bodů.
"""

from nicegui import ui

from tickview.i18n import tr, tr_options
from tickview.logic.styles import (
    DRAWING_LINE_STYLES,
    DRAWING_LINE_WIDTHS,
    FIB_DEFAULTS,
    FIB_EXTENDS,
    FIB_LEVEL_FORMATS,
    FIB_LEVEL_SLOTS,
    FIB_MAX_LEVEL,
    FIB_TREND_COLOR,
    LABEL_H_ALIGNS,
    LABEL_V_ALIGNS,
)
from tickview.ui.color_button import ColorButton
from tickview.ui.plot_style_button import PlotStyleButton

def _select(options: dict, key: str, css: str = "fib-select") -> ui.select:
    """Rozbalovací nabídka voleb s výchozí hodnotou FIB_DEFAULTS[key]."""
    return ui.select(options, value=FIB_DEFAULTS[key]).props("outlined dense options-dense").classes(css)


def _number(css: str, **kwargs) -> ui.number:
    """Prázdné číselné pole souřadnic (kwargs = krok a formát, cena bez formátu)."""
    return ui.number(value=None, **kwargs).props("outlined dense").classes(css)


class FibFields:
    """Pole záložek Style a Coordinates Fibonacci kreseb.

    Prvky se vytvoří metodami build_* v aktuálním kontejneru NiceGUI; fill /
    values převádějí barvu a volby kresby, fill_coordinates / coordinates
    body kresby.
    """

    def __init__(self) -> None:
        self.fields: dict = {}
        # Úrovně po pozicích: (zobrazení, hodnota, barva)
        self.levels: list[tuple[ui.checkbox, ui.number, ColorButton]] = []
        # Pole souřadnic: [(cena, bar)] pro body #1 a #2
        self.points: list[tuple[ui.number, ui.number]] = []

    def build_style(self) -> ui.column:
        """Záložka Style; vrátí sloupec polí (dialog ho skrývá u jiných kreseb)."""
        with ui.column().classes("indicator-style-group fib-fields w-full") as column:
            # Trendová čára: zobrazení a tlačítko barvy, šířky a stylu (barva kresby)
            with ui.row().classes("param-row w-full"):
                self.fields["trendLine"] = ui.checkbox("Trend line").classes("param-check tv-check fib-label")
                self.trend = PlotStyleButton(
                    {"color": FIB_TREND_COLOR, "width": 1, "lineStyle": "dashed"},
                    title=tr("{name} – barva a čára").format(name="Trend line"),
                    # Šířky čar kreseb včetně 1,5 px (výchozí jsou šířky výstupů indikátorů)
                    widths=DRAWING_LINE_WIDTHS,
                )
            # Čáry úrovní: šířka a styl (barvu má každá úroveň zvlášť)
            with ui.row().classes("param-row w-full"):
                ui.label("Levels line").classes("fib-label")
                self.fields["levelsWidth"] = _select(tr_options(DRAWING_LINE_WIDTHS), "levelsWidth")
                self.fields["levelsStyle"] = _select(tr_options(DRAWING_LINE_STYLES), "levelsStyle")
            with ui.row().classes("param-row w-full"):
                ui.label("Extend").classes("fib-label")
                self.fields["extend"] = _select(FIB_EXTENDS, "extend", "param-control")
            # Úrovně ve dvou sloupcích jako v TradingView (pořadí FIB_LEVEL_SLOTS)
            with ui.element("div").classes("fib-levels-grid w-full"):
                for value, color in FIB_LEVEL_SLOTS:
                    check = ui.checkbox().props("dense").classes("tv-check fib-level-check")
                    number = ui.number(value=value, min=-FIB_MAX_LEVEL, max=FIB_MAX_LEVEL, step=0.1).props(
                        "outlined dense"
                    ).classes("fib-level-value")
                    button = ColorButton(color, title=tr("Barva úrovně"))
                    self.levels.append((check, number, button))
            with ui.row().classes("param-row w-full"):
                self.fields["useOneColor"] = ui.checkbox("Use one color").classes("param-check tv-check fib-label")
                self.fields["oneColor"] = ColorButton(FIB_DEFAULTS["oneColor"], title="Use one color")
            # Pozadí mezi úrovněmi s průhledností (posuvník 0–100 %)
            with ui.row().classes("param-row w-full"):
                self.fields["background"] = ui.checkbox("Background").classes("param-check tv-check fib-label")
                self.fields["backgroundTransparency"] = ui.slider(
                    min=0, max=100, step=1, value=FIB_DEFAULTS["backgroundTransparency"]
                ).props("label").classes("fib-transparency").tooltip(tr("Průhlednost pozadí (%)"))
            self.fields["reverse"] = ui.checkbox("Reverse").classes("param-check tv-check")
            self.fields["prices"] = ui.checkbox("Prices").classes("param-check tv-check")
            with ui.row().classes("param-row w-full"):
                self.fields["levelLabels"] = ui.checkbox("Levels").classes("param-check tv-check fib-label")
                self.fields["levelsFormat"] = _select(FIB_LEVEL_FORMATS, "levelsFormat")
            # Umístění popisků úrovní vodorovně (vlevo / střed / vpravo) a svisle
            with ui.row().classes("param-row w-full"):
                ui.label("Labels").classes("fib-label")
                self.fields["labelsHAlign"] = _select(LABEL_H_ALIGNS, "labelsHAlign")
                self.fields["labelsVAlign"] = _select(LABEL_V_ALIGNS, "labelsVAlign")
        return column

    def build_coordinates(self) -> ui.column:
        """Záložka Coordinates: cena a číslo baru obou bodů; vrátí sloupec polí (dialog ho skrývá)."""
        with ui.column().classes("indicator-style-group w-full") as column:
            for index in (1, 2):
                with ui.row().classes("param-row w-full"):
                    ui.label(f"#{index} (price, bar)").classes("fib-label")
                    price = _number("fib-coord-price")
                    bar = _number("fib-coord-bar", step=1, format="%d")
                self.points.append((price, bar))
            ui.label(tr("Bary se číslují od první načtené svíčky grafu.")).classes("settings-note")
        return column

    @property
    def price_fields(self) -> list[ui.number]:
        """Cenová pole záložky Coordinates (přesnost nastaví dialog podle instrumentu)."""
        return [price for price, _bar in self.points]

    def fill(self, color: str, options: dict) -> None:
        """Vyplní záložku Style z barvy a normalizovaných voleb kresby (normalize_drawing_style).

        Parametry:
            color: barva kresby (barva trendové čáry).
            options: normalizované volby včetně "levels" (24 úrovní).
        """
        self.trend.value = {"color": color, "width": options["width"], "lineStyle": options["lineStyle"]}
        for key, field in self.fields.items():
            field.value = options[key]
        for (check, number, button), level in zip(self.levels, options["levels"]):
            check.value = level["visible"]
            number.value = level["value"]
            button.value = level["color"]

    def values(self) -> tuple[str, dict]:
        """Barva trendové čáry a volby záložky Style (normalizuje je normalize_drawing_style)."""
        trend = self.trend.value or {}
        options = {key: field.value for key, field in self.fields.items()}
        options["width"] = trend.get("width")
        options["lineStyle"] = trend.get("lineStyle")
        # Prázdné pole hodnoty úrovně = výchozí hodnota pozice (doplní normalizace)
        options["levels"] = [
            {"visible": check.value, "value": number.value, "color": button.value}
            for check, number, button in self.levels
        ]
        return trend.get("color"), options

    def fill_coordinates(self, points: list[dict], bars, digits: int) -> None:
        """Vyplní záložku Coordinates cenami bodů (zaokrouhlenými na digits) a čísly barů.

        Parametry:
            points: body kresby [{"time", "price"}].
            bars: pořadová čísla barů bodů z grafu (jiný tvar = prázdná pole).
            digits: počet desetinných míst ceny instrumentu.
        """
        valid_bars = isinstance(bars, list) and len(bars) == 2
        for index, (price, bar) in enumerate(self.points):
            point = points[index] if index < len(points) else None
            price.value = round(point["price"], digits) if point else None
            bar.value = bars[index] if valid_bars else None

    def coordinates(self) -> tuple[list[float], list[int]] | None:
        """Ceny a čísla barů ze záložky Coordinates; neplatné / prázdné pole = None."""
        try:
            prices = [float(price.value) for price, _bar in self.points]
            bars = [int(bar.value) for _price, bar in self.points]
        except (TypeError, ValueError):
            return None
        return prices, bars
