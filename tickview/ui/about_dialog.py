"""Dialog O aplikaci: informace o produktu, autorovi a systému, odkazy na web projektu,
na hlášení chyb na GitHubu a na seznam změn podle verzí (CHANGELOG.md)."""

import base64
import platform
import sys
from functools import cache
from importlib.metadata import PackageNotFoundError, version

from nicegui import ui

from tickview import __version__
from tickview.config import DATA_DIR, PROJECT_ROOT
from tickview.i18n import N_, get_language, tr
from tickview.ui.templates import settings_header

# Web projektu (GitHub Pages), zdrojový kód a hlášení chyb
WEB_URL = "https://svopex.github.io/TickView/"
GITHUB_URL = "https://github.com/svopex/TickView"
ISSUES_URL = f"{GITHUB_URL}/issues"
LICENSE_URL = f"{GITHUB_URL}/blob/main/LICENSE"

# Web autora a kontaktní e-mail; e-mail je ve zdrojovém kódu obrácený a v base64,
# aby ho v repozitáři na GitHubu nenašli roboti; stejný řetězec je v data-email
# tlačítka Poslat e-mail v index.html (při změně upravit obojí)
AUTHOR_URL = "https://svopex.eu"
CONTACT_EMAIL = base64.b64decode("dWUueGVwb3ZzQHdlaXZrY2l0").decode()[::-1]

# Seznam změn podle verzí v kořeni projektu: česky CHANGELOG.md, ostatní jazyky
# CHANGELOG.<jazyk>.md (chybí-li, zobrazí se česká verze)
CHANGELOG_FILE = PROJECT_ROOT / "CHANGELOG.md"


def package_version(name: str) -> str:
    """Vrátí nainstalovanou verzi balíčku, nebo pomlčku, když balíček chybí.

    Parametry:
        name: název distribuce v pip (např. "nicegui").
    """
    try:
        return version(name)
    except PackageNotFoundError:
        return "–"


# Údaje se za běhu procesu nemění – zjistí se jen jednou, ne při každém
# sestavení stránky (dotazy na metadata balíčků čtou disk)
@cache
def system_rows() -> list[tuple[str, str]]:
    """Vrátí dvojice (popisek, hodnota) s údaji o systému a prostředí aplikace."""
    return [
        # Systém s verzí, např. „macOS-15.1“, „Windows-11“
        # Popisky jsou označené N_ (funkce je cachovaná); přeloží je info_table
        (N_("Systém"), platform.platform(terse=True)),
        (N_("Architektura"), platform.machine() or "–"),
        ("Python", f"{platform.python_version()} ({platform.python_implementation()})"),
        ("NiceGUI", package_version("nicegui")),
        ("pandas", package_version("pandas")),
        ("pandas-ta", package_version("pandas-ta")),
        (N_("Interpret"), sys.executable),
        (N_("Složka dat"), str(DATA_DIR)),
    ]


def changelog_text(language: str) -> str:
    """Vrátí seznam změn v Markdownu od první verze (bez nadpisu a úvodu souboru).

    Parametry:
        language: kód jazyka rozhraní ("cs", "en"); vybírá soubor s překladem.
    """
    translated = CHANGELOG_FILE.with_name(f"CHANGELOG.{language}.md")
    path = translated if translated.exists() else CHANGELOG_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return tr("Seznam změn se nepodařilo načíst.")
    # Nadpis souboru a úvodní věta jsou jen pro GitHub; dialog má vlastní titulek,
    # proto se zobrazí až od první sekce verze („## 0.1.0 …“)
    _, sep, versions = text.partition("\n## ")
    return f"## {versions}" if sep else text


def build_changelog_dialog() -> ui.dialog:
    """Vytvoří (zavřený) dialog se seznamem změn podle verzí; otevírá se z dialogu O aplikaci."""
    with ui.dialog() as dialog, ui.card().classes("tv-settings changelog-dialog"):
        settings_header(dialog, tr("Seznam změn"))
        with ui.column().classes("changelog-content w-full"):
            ui.markdown(changelog_text(get_language())).classes("tv-markdown")
        with ui.row().classes("tv-settings-actions w-full"):
            ui.space()
            ui.button(tr("Zavřít"), color=None, on_click=dialog.close).props("flat no-caps").classes("tv-btn-cancel")
    return dialog


def info_table(rows: list[tuple[str, ...]]) -> None:
    """Vykreslí dvousloupcovou tabulku popisků a hodnot (volá se v kontextu stránky).

    Parametry:
        rows: trojice (popisek, hodnota[, URL]); s URL je hodnota odkazem. Popisky
            se překládají zde (mohou přijít označené N_ z cachovaných údajů).
    """
    with ui.grid(columns="auto 1fr").classes("about-grid w-full"):
        for label, value, *url in rows:
            ui.label(tr(label)).classes("about-key")
            # Hodnota s URL se zobrazí jako odkaz do nové záložky; mailto: otevře
            # poštovního klienta, nová záložka by zůstala prázdná
            if url:
                new_tab = not url[0].startswith("mailto:")
                ui.link(value, url[0], new_tab=new_tab).classes("about-value about-link")
            else:
                ui.label(value).classes("about-value")


def build_about_dialog() -> ui.dialog:
    """Vytvoří (zavřený) dialog O aplikaci v aktuálním kontextu stránky.

    Vrací dialog; otevírá se ikonou (i) dole v pravé svislé liště.
    """
    # Seznam změn je samostatný dialog vedle (ne uvnitř) dialogu O aplikaci
    changelog_dialog = build_changelog_dialog()
    with ui.dialog() as dialog, ui.card().classes("tv-settings about-dialog"):
        settings_header(dialog, tr("O aplikaci"))
        # Produkt: název, verze, krátký popis a odkaz na web projektu
        with ui.row().classes("about-product w-full"):
            ui.icon("candlestick_chart").classes("about-logo")
            with ui.column().classes("about-product-text"):
                ui.label("TickView").classes("about-name")
                ui.label(tr("Verze {version}").format(version=__version__)).classes("about-version")
        ui.label(
            tr("Burzovní a krypto grafy ve stylu TradingView – pouze pro čtení, bez obchodování.")
        ).classes("about-description")
        with ui.row().classes("about-links w-full"):
            ui.link(tr("Web projektu"), WEB_URL, new_tab=True).classes("about-link")
            ui.link(tr("Zdrojový kód na GitHubu"), GITHUB_URL, new_tab=True).classes("about-link")
            ui.link(tr("Nahlásit chybu na GitHubu"), ISSUES_URL, new_tab=True).classes("about-link")
            ui.label(tr("Seznam změn")).classes("about-link").on("click", changelog_dialog.open)

        # Autor a licence
        ui.label(tr("Autor a licence")).classes("tv-settings-section")
        info_table(
            [
                (N_("Autor"), "© 2026 Svopex"),
                (N_("Web autora"), "svopex.eu", AUTHOR_URL),
                ("E-mail", tr("Poslat e-mail"), f"mailto:{CONTACT_EMAIL}"),
                (N_("Licence"), "Apache License 2.0", LICENSE_URL),
            ]
        )

        # Systém a prostředí, ve kterém aplikace běží (pro hlášení chyb)
        ui.label(tr("Systém")).classes("tv-settings-section")
        info_table(system_rows())

        with ui.row().classes("tv-settings-actions w-full"):
            ui.space()
            ui.button(tr("Zavřít"), color=None, on_click=dialog.close).props("flat no-caps").classes("tv-btn-cancel")
    return dialog
