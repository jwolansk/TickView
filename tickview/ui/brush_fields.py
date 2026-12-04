"""Pole dialogu Settings štětce jako v TradingView.

Záložka Style: řádek Line (barva, tloušťka a styl čáry, konec vlevo
a vpravo – normální nebo šipka) a pozadí uzavřeného tahu.
"""

from nicegui import ui

from tickview.i18n import tr
from tickview.logic.styles import (
    DEFAULT_DRAWING_COLOR,
    DEFAULT_LINE_WIDTH,
    DRAWING_LINE_WIDTHS,
    channel_background_color,
)
from tickview.ui.color_button import ColorButton
from tickview.ui.plot_style_button import PlotStyleButton

# Volby konců tahu jako piktogramy v TradingView (kroužek = normální konec)
LEFT_END_OPTIONS = {"normal": "○—", "arrow": "←—"}
RIGHT_END_OPTIONS = {"normal": "—○", "arrow": "—→"}


def _end_select(options: dict[str, str], tooltip: str) -> ui.select:
    """Kompaktní výběr konce tahu (options = volba → piktogram)."""
    return ui.select(options, value="normal").props("outlined dense options-dense").classes("brush-end").tooltip(tooltip)


class BrushFields:
    """Pole záložky Style štětce.

    Prvky se vytvoří metodou build_style v aktuálním kontejneru NiceGUI;
    fill / values převádějí barvu a volby kresby.
    """

    def build_style(self) -> ui.column:
        """Záložka Style; vrátí sloupec polí (dialog ho skrývá u jiných kreseb)."""
        with ui.column().classes("indicator-style-group w-full") as column:
            with ui.row().classes("param-row w-full"):
                ui.label("Line").classes("fib-label")
                self.line = PlotStyleButton(
                    {"color": DEFAULT_DRAWING_COLOR, "width": DEFAULT_LINE_WIDTH, "lineStyle": "solid"},
                    title=tr("Barva a čára"),
                    # Šířky čar kreseb včetně 1,5 px
                    widths=DRAWING_LINE_WIDTHS,
                )
                self.left_end = _end_select(LEFT_END_OPTIONS, tr("Začátek tahu"))
                self.right_end = _end_select(RIGHT_END_OPTIONS, tr("Konec tahu"))
            with ui.row().classes("param-row w-full"):
                self.background = ui.checkbox("Background").classes("param-check tv-check fib-label")
                self.background_color = ColorButton(
                    channel_background_color(DEFAULT_DRAWING_COLOR), title=tr("Barva pozadí")
                )
        return column

    def fill(self, color: str, options: dict) -> None:
        """Vyplní záložku Style z normalizovaného stylu štětce (normalize_drawing_style).

        Parametry:
            color: barva kresby.
            options: normalizované volby se šířkou, stylem čáry, konci a pozadím.
        """
        self.line.value = {"color": color, "width": options["width"], "lineStyle": options["lineStyle"]}
        self.left_end.value = options["leftEnd"]
        self.right_end.value = options["rightEnd"]
        self.background.value = options["background"]
        self.background_color.value = options["backgroundColor"]

    def values(self) -> tuple[str | None, dict]:
        """Barva kresby a volby záložky Style včetně šířky a stylu čáry."""
        line = self.line.value or {}
        options = {
            "width": line.get("width"),
            "lineStyle": line.get("lineStyle"),
            "leftEnd": self.left_end.value,
            "rightEnd": self.right_end.value,
            "background": self.background.value,
            "backgroundColor": self.background_color.value,
        }
        return line.get("color"), options
