// Výběr emoji pro sticker (jako v TradingView): nahoře lišta kategorií, pod ní
// posuvná mřížka emoji rozdělená do sekcí (první jsou naposledy použitá).
// Klik na emoji ho uloží mezi naposledy použitá (localStorage) a zavolá onPick.
// Okno se sestaví jednou a při dalším otevření se jen znovu připojí; zavírá
// ho graf (třída tool-flyout jako ostatní nabídky lišty).
// Seznam emoji je v static/emoji_data.js (window.TickViewEmojiData).
(function () {
  'use strict';

  // Klíč localStorage s naposledy použitými emoji a jejich nejvyšší počet (3 řady)
  const RECENT_KEY = 'tickview.emoji.recent';
  const MAX_RECENT = 27;
  // Emoji nového stickeru, dokud uživatel žádné nevybral
  const DEFAULT_EMOJI = '😀';

  // Kategorie v pořadí lišty: id (klíč v TickViewEmojiData), ikona, popisek
  const CATEGORIES = [
    { id: 'recent', icon: 'emoji_recent', label: tvTr('Naposledy použité') },
    { id: 'people', icon: 'sticker', label: tvTr('Smajlíci a lidé') },
    { id: 'nature', icon: 'emoji_nature', label: tvTr('Zvířata a příroda') },
    { id: 'food', icon: 'emoji_food', label: tvTr('Jídlo a pití') },
    { id: 'activity', icon: 'emoji_activity', label: tvTr('Aktivity') },
    { id: 'travel', icon: 'emoji_travel', label: tvTr('Cestování a místa') },
    { id: 'objects', icon: 'emoji_objects', label: tvTr('Předměty') },
    { id: 'symbols', icon: 'emoji_symbols', label: tvTr('Symboly') },
    { id: 'flags', icon: 'emoji_flags', label: tvTr('Vlajky') },
  ];

  // Naposledy použitá emoji (nejnovější první); drží se i v paměti, protože
  // localStorage nemusí být dostupné (soukromé okno, zablokovaná data)
  let recent = loadRecent();
  // Sestavené okno: {root, grid, tabs: Map(id → tlačítko), sections: Map(id → sekce)}
  let picker = null;
  // Callback výběru posledního otevření (okno se znovu používá)
  let pickHandler = null;

  // Načte naposledy použitá emoji z localStorage (při chybě prázdný seznam)
  function loadRecent() {
    try {
      const list = JSON.parse(window.localStorage.getItem(RECENT_KEY) || '[]');
      return Array.isArray(list) ? list.filter((item) => typeof item === 'string').slice(0, MAX_RECENT) : [];
    } catch (error) {
      return [];
    }
  }

  // Přesune emoji na začátek naposledy použitých a seznam zkusí uložit
  function rememberEmoji(emoji) {
    recent = [emoji, ...recent.filter((item) => item !== emoji)].slice(0, MAX_RECENT);
    try {
      window.localStorage.setItem(RECENT_KEY, JSON.stringify(recent));
    } catch (error) {
      // Bez localStorage zůstane seznam jen do obnovení stránky
    }
  }

  // Emoji pro nový sticker: naposledy vybrané, jinak výchozí
  function currentEmoji() {
    return recent[0] || DEFAULT_EMOJI;
  }

  // Vytvoří element se třídou a volitelným textem
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  // Naplní mřížku sekce emoji (řetězec / pole emoji)
  function fillItems(items, emojis) {
    items.replaceChildren(...emojis.map((emoji) => el('span', 'emoji-picker-item', emoji)));
  }

  // Sestaví okno výběru; icon(name, className) = prvek s SVG ikonou lišty (icons.py)
  function build(icon) {
    const data = window.TickViewEmojiData || {};
    const root = el('div', 'tool-flyout emoji-picker');
    const tabBar = el('div', 'emoji-picker-tabs');
    const grid = el('div', 'emoji-picker-grid');
    const tabs = new Map();
    const sections = new Map();
    for (const category of CATEGORIES) {
      // Tlačítko kategorie: SVG ikona, popisek v title
      const tab = icon(category.icon, 'emoji-picker-tab');
      tab.title = category.label;
      tab.addEventListener('click', () => scrollToCategory(category.id));
      tabBar.appendChild(tab);
      tabs.set(category.id, tab);
      // Sekce mřížky: nadpis a emoji (naposledy použitá se plní při otevření)
      const section = el('div', 'emoji-picker-section');
      section.appendChild(el('div', 'tool-flyout-section', category.label));
      const items = el('div', 'emoji-picker-items');
      if (category.id !== 'recent') fillItems(items, (data[category.id] || '').split(' ').filter(Boolean));
      section.appendChild(items);
      grid.appendChild(section);
      sections.set(category.id, section);
    }
    // Klik na emoji (delegace na mřížku): uloží ho a předá grafu
    grid.addEventListener('click', (event) => {
      const item = event.target.closest('.emoji-picker-item');
      if (!item) return;
      rememberEmoji(item.textContent);
      if (pickHandler) pickHandler(item.textContent);
    });
    // Posun mřížky zvýrazní kategorii, jejíž sekce je právě nahoře (nejvýš
    // jednou za snímek – scroll chodí častěji)
    let paintPending = false;
    grid.addEventListener('scroll', () => {
      if (paintPending) return;
      paintPending = true;
      requestAnimationFrame(() => {
        paintPending = false;
        paintActiveTab();
      });
    });
    root.append(tabBar, grid);
    return { root: root, grid: grid, tabs: tabs, sections: sections };
  }

  // Posune mřížku na začátek sekce kategorie (sekce leží v mřížce s position: relative)
  function scrollToCategory(id) {
    const section = picker.sections.get(id);
    if (section) picker.grid.scrollTop = section.offsetTop;
  }

  // Zvýrazní tlačítko kategorie, jejíž sekce je nahoře viditelné části mřížky
  function paintActiveTab() {
    const top = picker.grid.scrollTop + 1;
    let active = null;
    for (const [id, section] of picker.sections) {
      if (section.hidden) continue;
      if (active === null || section.offsetTop <= top) active = id;
    }
    for (const [id, tab] of picker.tabs) tab.classList.toggle('active', id === active);
  }

  // Vrátí okno výběru připravené k připojení do stránky (při prvním volání
  // ho sestaví); icon viz build, onPick(emoji) se zavolá po kliku na emoji
  function element(icon, onPick) {
    if (!picker) picker = build(icon);
    pickHandler = onPick;
    // Naposledy použitá: aktuální seznam, bez nich se sekce i tlačítko skryjí
    const hasRecent = recent.length > 0;
    fillItems(picker.sections.get('recent').querySelector('.emoji-picker-items'), recent);
    picker.sections.get('recent').hidden = !hasRecent;
    picker.tabs.get('recent').hidden = !hasRecent;
    // Okno se otevírá vždy od začátku (zvýraznění tlačítka po připojení do stránky)
    picker.grid.scrollTop = 0;
    requestAnimationFrame(paintActiveTab);
    return picker.root;
  }

  window.TickViewEmojiPicker = {
    element: element,
    currentEmoji: currentEmoji,
  };
})();
