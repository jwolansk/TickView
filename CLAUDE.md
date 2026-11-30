# Instrukce pro tento projekt

## Dokumentace

- `README.md` průběžně aktualizuj: při každé změně, která mění chování aplikace, ovládání,
  zobrazení v grafu, nastavení, strategii, export, spuštění nebo strukturu
  projektu, uprav odpovídající část `README.md` ve stejném commitu.
- Před commitem zkontroluj, zda `README.md` odpovídá změnám v commitu; pokud úprava není
  potřeba (refaktoring, testy, kosmetika), README neměň.
- `README.md` má nejvýš 150 řádků: piš stručně a přehledně pro člověka, detaily
  nepiš. Když se nová informace nevejde, zkrať nebo slouč jinou část.
- Při větších změnách (např. nový zdroj dat) aktualizuj i web `index.html` a `en/index.html`.
- Seznam změn `CHANGELOG.md` (česky) a `CHANGELOG.en.md` (anglicky, obsah 1:1)
  zobrazuje aplikace v dialogu O aplikaci → Seznam změn. Každou změnu viditelnou
  pro uživatele zapiš stručně (jedna odrážka) do obou souborů pod aktuální verzi
  (`__version__` v `tickview/__init__.py`) ve stejném commitu. Nová verze = nová
  sekce `## <verze>` nahoře, zvýšení `__version__` a `softwareVersion` na webu.
