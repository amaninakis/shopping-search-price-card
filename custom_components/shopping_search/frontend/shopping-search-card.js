/**
 * Shopping Search Card for Home Assistant                        version 1.0.1
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Source: https://github.com/amaninakis/shopping-search-price-card
 *
 * Home Assistant's own To-do list card with a search box on top.
 *
 * The list below the search box is the real built-in card, not a copy: editing,
 * due dates, drag and drop, menus and settings are Home Assistant's own and
 * keep improving with it. This file only
 *   - passes that card only the matching items while you type,
 *   - puts items back on top of the list when you uncheck them,
 *   - offers to add an item only when it isn't on the list yet,
 *   - shows the prices that the Shopping Search integration keeps.
 *
 * If a future release changes the built-in card so that it can no longer be
 * filtered, the search box disappears and the plain built-in card remains.
 *
 * No dependencies, no requests to anything but Home Assistant, and neither item
 * text nor anything from the price site is handled as HTML here.
 */

const VERSION = "1.0.1";
const TYPE = "shopping-search-card";
const NATIVE_TAG = "hui-todo-list-card";
const DONE = "completed";
const ACTIVE = "needs_action";
const FEATURE = { CREATE: 1, UPDATE: 4, MOVE: 8 };
const ROW = ".editRow"; // a row in the built-in card
const MAX_RESULTS = 50; // drawing hundreds of rows per letter would be slow

const TEXT = {
  en: {
    search: "Search",
    searchAdd: "Search or add an item",
    clear: "Clear search",
    add: "Add “{x}”",
    none: "No matching items",
    more: "Showing {x} matches. Keep typing to narrow it down.",
    failed: "That change could not be saved",
    link: "Link a price to {x}",
    find: "Search products, e.g. brand and size",
    go: "Search",
    unlink: "Remove link",
    close: "Close",
    busy: "Searching…",
    from: "from {x}",
    sale: "On sale",
    drop: "Price drop",
    giortes: "Holiday offer{x}",
    reduced: "Reduced price{x}",
    usual: "usually {x}",
    noShop: "Not sold at your shops",
    asOf: "prices from {x}",
    waiting: "Waiting for prices",
    onSale: "On sale now ({x})",
    checked: "Prices: {x}",
    count: "{x} of {y} items",
    closed: "Prices are not updating: the price site refused the request. Next try {x}.",
    limited: "The price site asked for a break. Next try {x}.",
    down: "Prices are not updating: the price site did not answer. Next try {x}.",
    showPrices: "Show prices and the € button",
    showPricesHelp: "Hides them on this card only. To turn prices off everywhere, use the settings of the Shopping Search integration.",
    priceShops: "Shops to show, in order of preference",
    source: "Prices: posokanei.gov.gr. Not an official app.",
  },
  el: {
    search: "Αναζήτηση",
    searchAdd: "Αναζήτηση ή προσθήκη",
    clear: "Καθαρισμός αναζήτησης",
    add: "Προσθήκη «{x}»",
    none: "Δεν βρέθηκε κάτι",
    more: "Εμφανίζονται {x} αποτελέσματα. Συνεχίστε να πληκτρολογείτε.",
    failed: "Η αλλαγή δεν αποθηκεύτηκε",
    link: "Σύνδεση τιμής: {x}",
    find: "Αναζήτηση προϊόντος, π.χ. μάρκα και μέγεθος",
    go: "Αναζήτηση",
    unlink: "Κατάργηση σύνδεσης",
    close: "Κλείσιμο",
    busy: "Αναζήτηση…",
    from: "από {x}",
    sale: "Προσφορά",
    drop: "Πτώση τιμής",
    giortes: "Γιορτές για όλους{x}",
    reduced: "Μειωμένη τιμή{x}",
    usual: "συνήθως {x}",
    noShop: "Δεν υπάρχει στα καταστήματά σας",
    asOf: "τιμές από {x}",
    waiting: "Αναμονή για τιμές",
    onSale: "Σε προσφορά τώρα ({x})",
    checked: "Τιμές: {x}",
    count: "{x} από {y} είδη",
    closed: "Οι τιμές δεν ενημερώνονται: ο ιστότοπος αρνήθηκε το αίτημα. Επόμενη προσπάθεια {x}.",
    limited: "Ο ιστότοπος των τιμών ζήτησε διάλειμμα. Επόμενη προσπάθεια {x}.",
    down: "Οι τιμές δεν ενημερώνονται: ο ιστότοπος δεν απάντησε. Επόμενη προσπάθεια {x}.",
    showPrices: "Εμφάνιση τιμών και κουμπιού €",
    showPricesHelp: "Ισχύει μόνο για αυτή την κάρτα. Για απενεργοποίηση παντού, δείτε τις ρυθμίσεις της ενσωμάτωσης Shopping Search.",
    priceShops: "Καταστήματα προς εμφάνιση, με σειρά προτίμησης",
    source: "Τιμές: posokanei.gov.gr. Ανεπίσημη εφαρμογή.",
  },
};

/** Ignore case, accents, final sigma and extra spaces: "Γάλα" = "γαλα". */
const fold = (text) =>
  String(text ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/ς/g, "σ")
    .replace(/\s+/g, " ")
    .trim();

const SHOPS = {
  sklavenitis: "Σκλαβενίτης",
  ab_vasilopoulos: "ΑΒ Βασιλόπουλος",
  masoutis: "Μασούτης",
  mymarket: "My Market",
  lidl: "Lidl",
  galaxias: "Γαλαξίας",
  kritikos: "Κρητικός",
  market_in: "Market In",
  bazaar: "Bazaar",
  halkiadakis: "Χαλκιαδάκης",
  synka: "ΣΥΝ.ΚΑ",
};

const say = (language, key, value = "") =>
  (TEXT[(language ?? "en").split("-")[0]] ?? TEXT.en)[key].replace("{x}", () => value);
const languageOf = (hass) => hass?.locale?.language ?? hass?.language ?? "en";

const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};

const STYLE = `
  :host { display: block; height: 100%; }
  ha-card { display: flex; flex-direction: column; height: 100%;
    box-sizing: border-box; overflow: hidden; color: var(--primary-text-color); }
  [hidden] { display: none !important; }
  h2 { flex: none; margin: 0; padding: 16px 16px 0; font-size: 1.25rem; font-weight: 500; }
  .search { flex: none; position: relative; padding: 12px 16px 8px; }
  input { width: 100%; box-sizing: border-box; height: 48px; padding: 0 48px 0 14px;
    font: inherit; font-size: 16px; color: inherit;
    background: var(--secondary-background-color); border: 1px solid var(--divider-color);
    border-radius: 10px; outline: none; }
  input:focus { border-color: var(--primary-color); box-shadow: 0 0 0 1px var(--primary-color); }
  input::placeholder { color: var(--secondary-text-color); opacity: 1; }
  button { font: inherit; background: none; border: 0; margin: 0; cursor: pointer;
    -webkit-tap-highlight-color: transparent; }
  button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
  .clear { position: absolute; right: 16px; top: 12px; width: 48px; height: 48px;
    font-size: 22px; line-height: 1; color: var(--secondary-text-color); }
  .add { flex: none; min-height: 48px; padding: 6px 16px; text-align: start;
    color: var(--primary-color); font-weight: 500; overflow-wrap: anywhere; }
  .sale { flex: none; align-self: flex-start; margin: 0 16px 8px; min-height: 36px;
    padding: 0 14px; border-radius: 18px; font-size: 0.875rem; font-weight: 500;
    color: var(--primary-text-color);
    background: color-mix(in srgb, var(--success-color, #43a047) 26%, transparent); }
  .sale[aria-pressed="true"] { box-shadow: inset 0 0 0 2px var(--success-color, #43a047); }
  .message { flex: none; padding: 12px 16px; color: var(--secondary-text-color); }
  .error { color: var(--error-color); }
  .small { padding: 4px 16px 8px; font-size: 0.8125rem; }
  .checked { padding: 8px 16px 12px; }
  dialog { width: min(480px, calc(100vw - 24px)); max-height: min(640px, calc(100dvh - 48px));
    box-sizing: border-box; padding: 0; border: 0; border-radius: 16px; overflow: hidden;
    color: var(--primary-text-color); box-shadow: 0 8px 32px rgb(0 0 0 / 30%);
    background: var(--ha-card-background, var(--card-background-color, #fff)); }
  dialog[open] { display: flex; flex-direction: column; }
  dialog::backdrop { background: rgb(0 0 0 / 45%); }
  dialog h2 { overflow-wrap: anywhere; }
  dialog p { margin: 0; }
  dialog form { flex: none; display: flex; gap: 8px; padding: 12px 16px 8px; }
  dialog input { padding: 0 14px; min-width: 0; }
  .go { flex: none; padding: 0 16px; border-radius: 10px; font-weight: 500;
    color: var(--text-primary-color, #fff); background: var(--primary-color); }
  .go:disabled { opacity: 0.5; }
  .results { flex: 1; min-height: 0; overflow-y: auto; }
  .product { display: flex; gap: 12px; justify-content: space-between; align-items: center;
    width: 100%; min-height: 48px; padding: 8px 16px; text-align: start;
    color: inherit; border-top: 1px solid var(--divider-color); }
  .price { flex: none; color: var(--secondary-text-color); }
  .actions { flex: none; display: flex; justify-content: flex-end; gap: 8px; padding: 8px;
    border-top: 1px solid var(--divider-color); }
  .actions button { min-height: 44px; padding: 0 12px; color: var(--primary-color); font-weight: 500; }
  .actions .unlink { margin-right: auto; color: var(--error-color); }
  .native { display: block; flex: 1; min-height: 0;
    --ha-card-border-width: 0; --ha-card-box-shadow: none;
    --ha-card-border-radius: 0; --ha-card-background: transparent; }
`;

/**
 * Added to the built-in card, and only active while searching. The section
 * menus are hidden then because they act on the whole list ("Remove completed
 * items" would also delete the ones you can't see).
 */
const NATIVE_STYLE = `
  :host([data-searching]) .header,
  :host([data-searching]) .divider,
  :host([data-searching]) .empty,
  :host([data-searching]) .reorderButton { display: none !important; }
  .ssc-line { display: block; margin-top: 2px; font-size: 0.8125rem; line-height: 1.35;
    color: var(--secondary-text-color); white-space: normal; text-decoration: none; }
  .ssc-line b { font-weight: 600; }
  .ssc-line[data-sale] { width: fit-content; padding: 1px 8px; border-radius: 6px;
    color: var(--primary-text-color);
    background: color-mix(in srgb, var(--success-color, #43a047) 26%, transparent); }
  .ssc-euro { width: 44px; height: 44px; margin: -6px -8px -6px 0; border: 0; background: none;
    font: inherit; font-weight: 600; cursor: pointer; color: var(--secondary-text-color);
    -webkit-tap-highlight-color: transparent; }
  .ssc-euro[data-linked] { color: var(--primary-color); }
  .ssc-euro:focus-visible { outline: 2px solid var(--primary-color); }
  .reorderButton ~ .ssc-euro { display: none; }
`;

/* ==================================================================== */
/*  Prices                                                              */
/* ==================================================================== */

const HOUR = 3600e3;
const FRESH_DAYS = 3; // older prices are dated and never shown as a sale
// National schemes the site marks per product, not per shop -> text
const PROMOS = { giortes_gia_olous: "giortes", price_drop: "reduced" };

/** The integration keeps the links and prices; every phone sees the same. */
class Prices {
  _state = { enabled: false, pause: null, links: {} };

  constructor(changed) {
    this._changed = changed;
  }

  connect(hass) {
    this._hass = hass;
    if (this._sub) return;
    const sub = (this._sub = hass.connection.subscribeMessage(
      (state) => {
        if (this._sub !== sub) return;
        this._state = state;
        this._changed();
      },
      { type: "shopping_search/subscribe" }
    ));
    sub.catch(() => {}); // integration removed: the card works without prices
  }

  stop() {
    this._sub?.then((end) => end()).catch(() => {});
    this._sub = undefined;
    this._asked = undefined;
  }

  get enabled() {
    return this._state.enabled;
  }

  get pause() {
    const { pause } = this._state;
    return pause && pause.until * 1000 > Date.now() ? pause : undefined;
  }

  /** Prices older than this (in ms) are from an earlier day. */
  get since() {
    return (this._state.since ?? 0) * 1000;
  }

  get any() {
    return Object.keys(this._state.links).length > 0;
  }

  get(key) {
    return Object.hasOwn(this._state.links, key) ? this._state.links[key] : undefined;
  }

  _send(command, data) {
    return this._hass.callWS({ type: `shopping_search/${command}`, ...data });
  }

  search(query) {
    return this._send("search", { query });
  }

  link(name, product) {
    return this._send("link", { name, product_id: product.id, title: product.title });
  }

  unlink(name) {
    return this._send("unlink", { name });
  }

  async rename(from, to) {
    if (this.get(fold(from))) await this._send("rename", { old: from, new: to });
  }

  /** Someone is looking at this list: the integration gets what is missing today. */
  refresh(list, names) {
    const linked = names.filter((name) => this.get(name));
    const asked = `${list} ${linked.join("|")} ${Math.floor(Date.now() / HOUR)}`;
    if (!this.enabled || !linked.length || asked === this._asked) return;
    this._asked = asked;
    this._send("refresh", { entity_id: list }).catch(() => {});
  }

  /** The card's file-only version kept the links in a to-do list. Copies them once. */
  async import(list) {
    if (this._imported || !this.enabled || this.any) return;
    this._imported = true;
    const { items } = await this._hass.callWS({ type: "todo/item/list", entity_id: list });
    for (const { summary, description } of items) {
      const [, title, id] =
        /^(.*)\nposokanei:\{"id":"([\w-]{8,64})"/s.exec(description ?? "") ?? [];
      if (id) await this.link(summary, { id, title: title.slice(0, 200) });
    }
  }
}

class ShoppingSearchCard extends HTMLElement {
  _all = undefined; //     the full list, exactly as the built-in card received it
  _items = []; //          the same, prepared for searching
  _touched = new Set(); // items used in this card, candidates for "back on top"
  _saleOnly = false; //    show only what is on sale, checked off or not
  _plain = false; //       true when the built-in card can't be filtered
  _error = "";
  _prices = new Prices(() => this._update());

  connectedCallback() {
    this._update();
  }

  disconnectedCallback() {
    this._prices.stop();
  }

  /* ---------- Home Assistant card interface ---------- */

  static getStubConfig(hass) {
    const lists = Object.keys(hass?.states ?? {}).filter((id) => id.startsWith("todo."));
    return { entity: lists.find((id) => /shop/.test(id)) ?? lists[0] ?? "" };
  }

  /** The settings screen is the built-in card's own, plus the price settings. */
  static async getConfigElement() {
    const helpers = await window.loadCardHelpers();
    helpers.createCardElement({ type: "todo-list", entity: "todo.none" }); // loads it
    await customElements.whenDefined(NATIVE_TAG);
    const editor = document.createElement(`${TYPE}-editor`);
    editor.native = await customElements.get(NATIVE_TAG).getConfigElement();
    return editor;
  }

  setConfig(config) {
    if (!config?.entity?.startsWith?.("todo.")) {
      throw new Error("Choose a to-do list (an entity starting with todo.)");
    }
    if (this._config && this._config.entity !== config.entity) {
      this._touched.clear();
      this._ui.input.value = "";
      this._saleOnly = false;
    }
    this._config = config;
    if (!this._ui) this._build();
    this._update();
  }

  /** Runs on every state change in the house, so it does next to nothing. */
  set hass(hass) {
    const id = this._config?.entity;
    const before = this._hass?.states[id];
    const now = hass.states[id];
    const changed = before !== now;
    const first = !this._hass;
    this._hass = hass;
    if (this._native) this._native.hass = hass;
    // The list's integration was reloaded: an empty value makes the built-in
    // card subscribe again, which it otherwise wouldn't until the page reloads.
    const gone = (state) => !state || state.state === "unavailable";
    if (!first && gone(before) && !gone(now)) this._all = undefined;
    if (first || changed) this._update();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto", min_rows: 3 };
  }

  /* ---------- The built-in card ---------- */

  async _createNative() {
    const helpers = await window.loadCardHelpers();
    const native = helpers.createCardElement(this._nativeConfig());
    native.classList.add("native");
    if (this._hass) native.hass = this._hass;
    // Remember what was used here; also covers unchecking in the edit dialog.
    for (const type of ["click", "keydown"]) {
      native.addEventListener(type, (ev) => this._touch(ev), { capture: true });
    }
    // The built-in rows take the focus when tapped. Give it back, so the phone
    // keyboard stays open between items.
    let typing = false;
    native.addEventListener("pointerdown", () => {
      typing = this.shadowRoot.activeElement === this._ui.input;
    }, { capture: true });
    native.addEventListener("click", () => {
      if (typing) this._ui.input.focus();
    }, { capture: true });
    this._ui.checked.before(native);
    this._native = native;

    await customElements.whenDefined(native.localName);
    await native.updateComplete;
    this._hook(native);
    this._update();
  }

  /**
   * The built-in card keeps its live list in `_items`. Everything it receives
   * passes through here, and it gets back only what matches the search.
   */
  _hook(native) {
    let proto = native;
    let items;
    while (proto && !items) {
      items = Object.getOwnPropertyDescriptor(proto, "_items");
      proto = Object.getPrototypeOf(proto);
    }
    if (!items?.set || !native.shadowRoot) {
      this._plain = true;
      console.warn(`${TYPE}: search is not available with this Home Assistant version`);
      return;
    }
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(NATIVE_STYLE);
    native.shadowRoot.adoptedStyleSheets = [...native.shadowRoot.adoptedStyleSheets, sheet];

    this._show = (list) => {
      if (items.get.call(native) !== list) items.set.call(native, list);
    };
    Object.defineProperty(native, "_items", {
      configurable: true,
      get: () => items.get.call(native),
      set: (list) => this._receive(list),
    });
    this._receive(items.get.call(native));
    new MutationObserver(() => this._decorate()).observe(native.shadowRoot, {
      childList: true,
      subtree: true,
    });
  }

  /** This card's search box doubles as the add box, except with a due filter. */
  get _ownAdd() {
    return !this._plain && !this._config.hide_create && !this._config.due_date_period;
  }

  _nativeConfig() {
    const { title, show_prices, price_shops, price_links, price_days, ...config } = this._config;
    return {
      ...config,
      type: "todo-list",
      hide_create: this._config.hide_create || this._ownAdd,
      // Completed items must be findable even when they are normally hidden.
      hide_completed: Boolean(config.hide_completed) && !this._filtering,
    };
  }

  _touch(ev) {
    const row = ev.composedPath().find((node) => node.matches?.(ROW));
    if (row?.value) this._touched.add(row.value);
  }

  _receive(list) {
    const wasDone = new Set(this._items.filter((i) => i.done).map((i) => i.uid));
    const names = new Map(this._items.map((i) => [i.uid, i.item.summary]));
    this._all = list;
    // Renamed in the edit window here: the price link follows.
    for (const { uid, summary } of list ?? []) {
      const old = names.get(uid);
      if (old !== undefined && fold(old) !== fold(summary) && this._touched.has(uid)) {
        this._prices.rename(old, summary).catch((err) => console.warn(`${TYPE}: prices`, err));
      }
    }
    this._items = (list ?? []).map((item) => ({
      item,
      uid: item.uid,
      name: fold(item.summary),
      words: fold(`${item.summary ?? ""} ${item.description ?? ""}`),
      done: item.status === DONE,
    }));
    for (const { uid, done } of this._items) {
      if (done || !wasDone.has(uid) || !this._touched.delete(uid)) continue;
      this._moveToTop(uid);
      // The next letters typed replace the search, ready for the next item.
      if (this.shadowRoot.activeElement === this._ui.input) this._ui.input.select();
    }
    this._update();
  }

  /* ---------- Changes ---------- */

  _can(feature) {
    const state = this._hass?.states[this._config?.entity];
    return Boolean((state?.attributes.supported_features ?? 0) & feature);
  }

  async _action(action, data) {
    this._error = "";
    try {
      await this._hass.callService("todo", action, data, { entity_id: this._config.entity });
      return true;
    } catch (err) {
      console.error(`${TYPE}:`, err);
      this._error = this._t("failed");
      return false;
    } finally {
      this._update();
    }
  }

  /** Skipped when the list is sorted, where a manual position means nothing. */
  async _moveToTop(uid) {
    const sorted = (this._config.display_order ?? "none") !== "none";
    if (sorted || !this._can(FEATURE.MOVE) || this._items[0]?.uid === uid) return;
    try {
      await this._hass.callWS({ type: "todo/item/move", entity_id: this._config.entity, uid });
    } catch (err) {
      console.warn(`${TYPE}: could not move the item to the top`, err);
    }
  }

  _canAdd() {
    const query = this._query;
    return Boolean(
      query && this._all && this._ownAdd && !this._adding &&
        this._can(FEATURE.CREATE) && !this._items.some((i) => i.name === query)
    );
  }

  async _add() {
    if (!this._canAdd()) return;
    const { input } = this._ui;
    const name = this._query;
    this._adding = true;
    const ok = await this._action("add_item", { item: input.value.trim() });
    this._adding = false;
    if (ok) {
      if (this._query === name) input.value = "";
      const added = this._items.find((i) => i.name === name && !i.done);
      if (added) await this._moveToTop(added.uid);
    }
    this._update();
  }

  /** Enter acts only when there is no doubt about what was meant. */
  _enter() {
    const query = this._query;
    if (!query) return;
    const exact = this._items.filter((i) => i.name === query);
    if (exact.length) {
      if (exact.every((i) => i.done) && this._can(FEATURE.UPDATE)) {
        this._touched.add(exact[0].uid);
        this._action("update_item", { item: exact[0].uid, status: ACTIVE });
      }
    } else if (!this._found().length) {
      this._add();
    }
  }

  /* ---------- Prices ---------- */

  _money(value) {
    return new Intl.NumberFormat(languageOf(this._hass), {
      style: "currency",
      currency: "EUR",
    }).format(value);
  }

  _date(value, options = { day: "numeric", month: "numeric" }) {
    return new Intl.DateTimeFormat(languageOf(this._hass), options).format(new Date(value));
  }

  /** What to write under an item: { sale, label, rest } */
  _priceText(link) {
    const wanted = this._config.price_shops ?? [];
    const rank = ([shop]) => (wanted.includes(shop) ? wanted.indexOf(shop) : wanted.length);
    const shops = link.shops
      .filter(([shop]) => !wanted.length || wanted.includes(shop))
      .sort((a, b) => rank(a) - rank(b) || a[1] - b[1]);
    if (!link.shops.length) return { rest: this._t("waiting") };
    if (!shops.length) return { rest: this._t("noShop") };

    // Lines break between shops, never between a shop and its price.
    const together = (text) => text.replace(/ /g, "\u00a0");
    const price = ([shop, value]) => together(`${SHOPS[shop] ?? shop} ${this._money(value)}`);
    const age = (Date.now() - Date.parse(link.day)) / (24 * HOUR);
    if (!(age <= FRESH_DAYS + 1)) {
      const day = link.day ? ` · ${this._t("asOf", this._date(link.day))}` : "";
      return { rest: shops.slice(0, 3).map(price).join(" · ") + day };
    }
    const marked = shops.filter((shop) => shop[2] === 1);
    if (marked.length) {
      return { sale: true, label: this._t("sale"), rest: marked.slice(0, 3).map(price).join(" · ") };
    }
    const [scheme, percent, start, end] = link.promo ?? [];
    const now = new Date().toLocaleDateString("sv"); // 2026-12-27, local time
    const running = scheme && (!start || start <= now) && (!end || now <= end.slice(0, 10));
    const national = running && {
      sale: scheme === "giortes_gia_olous",
      label: this._t(PROMOS[scheme], percent ? ` −${percent.toLocaleString(languageOf(this._hass))}%` : ""),
      rest: shops.slice(0, 3).map(price).join(" · "),
    };
    if (national?.sale) return national;
    const dropped = shops.filter((shop) => shop[2] === 2);
    if (dropped.length) {
      const text = dropped
        .slice(0, 2)
        .map((shop) => `${price(shop)} ${together(`(${this._t("usual", this._money(shop[3]))})`)}`);
      return { sale: true, label: this._t("drop"), rest: text.join(" · ") };
    }
    return national || { rest: shops.slice(0, 3).map(price).join(" · ") };
  }

  /** "Prices: today 07:35, 12 of 13 items", for the linked items on this list. */
  _checkedText() {
    const times = this._items
      .map((i) => this._prices.get(i.name))
      .filter(Boolean)
      .map((link) => (link.at ?? 0) * 1000);
    const last = times.reduce((a, b) => Math.max(a, b), 0);
    if (!last) return "";
    const midnight = (time) => new Date(time).setHours(0, 0, 0, 0);
    const days = Math.round((midnight(last) - midnight(Date.now())) / (24 * HOUR));
    const day =
      days === 0 || days === -1
        ? new Intl.RelativeTimeFormat(languageOf(this._hass), { numeric: "auto" }).format(days, "day")
        : this._date(last);
    const time = this._date(last, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
    const done = times.filter((at) => at >= this._prices.since).length;
    const count = this._t("count", done).replace("{y}", times.length);
    return this._t("checked", `${day} ${time}${done && times.length > 1 ? `, ${count}` : ""}`);
  }

  /** Adds the price line and the € button to the built-in card's rows. */
  _decorate() {
    const root = this._native?.shadowRoot;
    if (!root || this._plain) return;
    const on = this._prices.enabled && this._config.show_prices !== false;
    if (!on && !root.querySelector(".ssc-euro")) return;
    const byUid = new Map(this._items.map((i) => [i.uid, i]));
    for (const row of root.querySelectorAll(ROW)) {
      const item = byUid.get(row.value);
      let euro = row.querySelector(".ssc-euro");
      let line = row.querySelector(".ssc-line");
      if (!on || !item) {
        euro?.remove();
        line?.remove();
        continue;
      }
      const link = this._prices.get(item.name);
      if (!euro) {
        euro = el("button", { type: "button", className: "ssc-euro", slot: "end", textContent: "€" });
        for (const type of ["click", "keydown"]) {
          euro.addEventListener(type, (ev) => ev.stopPropagation());
        }
        euro.addEventListener("click", () => this._openPicker(row.value));
        row.append(euro);
      }
      euro.toggleAttribute("data-linked", Boolean(link));
      const label = this._t("link", item.item.summary);
      if (euro.getAttribute("aria-label") !== label) euro.setAttribute("aria-label", label);

      if (!link) {
        line?.remove();
        continue;
      }
      if (!line) {
        line = el("span", { className: "ssc-line" });
        (row.querySelector(".column") ?? row).append(line);
      }
      const { sale, label: tag, rest } = this._priceText(link);
      line.toggleAttribute("data-sale", Boolean(sale));
      if (line.textContent !== `${tag ? `${tag}: ` : ""}${rest}`) {
        line.replaceChildren(...(tag ? [el("b", { textContent: `${tag}: ` })] : []), rest);
      }
    }
  }

  _problem({ why, until, detail }) {
    const when = { weekday: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" };
    return `${this._t(why, this._date(until * 1000, when))} (${detail})`;
  }

  _openPicker(uid) {
    const item = this._items.find((i) => i.uid === uid)?.item;
    if (!item) return;
    const name = item.summary;
    const link = this._prices.get(fold(name));
    const input = el("input", { type: "text", value: name, autocomplete: "off" });
    input.setAttribute("aria-label", this._t("find"));
    input.setAttribute("enterkeyhint", "search");
    input.placeholder = this._t("find");
    const go = el("button", { type: "submit", className: "go", textContent: this._t("go") });
    const results = el("div", { className: "results" });
    const unlink = el("button", { type: "button", className: "unlink", textContent: this._t("unlink") });
    unlink.hidden = !link;
    const close = el("button", { type: "button", textContent: this._t("close") });
    const dialog = el(
      "dialog",
      {},
      el("h2", { textContent: this._t("link", name) }),
      el("p", { className: "message", textContent: link?.title ?? "", hidden: !link }),
      el("form", {}, input, go),
      results,
      el("p", { className: "message small", textContent: this._t("source") }),
      el("div", { className: "actions" }, unlink, close)
    );
    const note = (text) =>
      results.replaceChildren(el("p", { className: "message", textContent: text }));
    const save = async (change) => {
      try {
        await change();
        dialog.close();
      } catch (err) {
        console.error(`${TYPE}: prices`, err);
        note(this._t("failed"));
      }
    };
    const search = async () => {
      const text = input.value.trim();
      if (text.length < 2 || go.disabled) return;
      go.disabled = true;
      note(this._t("busy"));
      try {
        const found = await this._prices.search(text);
        if (!found.length) return note(this._t("none"));
        results.replaceChildren(
          ...found.map((product) => {
            const cheapest = Math.min(...product.prices);
            const price = product.prices.length ? this._t("from", this._money(cheapest)) : "";
            const button = el(
              "button",
              { type: "button", className: "product" },
              el("span", { textContent: product.title }),
              el("span", { className: "price", textContent: price })
            );
            button.addEventListener("click", () => save(() => this._prices.link(name, product)));
            return button;
          })
        );
      } catch (err) {
        console.warn(`${TYPE}: prices`, err);
        note(this._prices.pause ? this._problem(this._prices.pause) : this._t("failed"));
      } finally {
        go.disabled = false;
      }
    };
    dialog.querySelector("form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      search();
    });
    dialog.addEventListener("keydown", (ev) => ev.stopPropagation());
    dialog.addEventListener("click", (ev) => {
      if (ev.target === dialog) dialog.close(); // tapped outside
    });
    dialog.addEventListener("close", () => dialog.remove());
    unlink.addEventListener("click", () => save(() => this._prices.unlink(name)));
    close.addEventListener("click", () => dialog.close());
    this.shadowRoot.append(dialog);
    dialog.showModal();
    if (this._prices.pause) note(this._problem(this._prices.pause));
  }

  /* ---------- Search box ---------- */

  get _query() {
    return this._ui ? fold(this._ui.input.value) : "";
  }

  get _filtering() {
    return Boolean(this._query) || this._saleOnly;
  }

  _found() {
    const words = this._query.split(" ");
    return this._items.filter(
      (i) => words.every((word) => i.words.includes(word)) && (!this._saleOnly || this._isOnSale(i))
    );
  }

  _isOnSale(item) {
    const link = this._prices.get(item.name);
    return Boolean(link && this._priceText(link).sale);
  }

  /** With too many matches, prefer names that start with what was typed. */
  _best(found) {
    if (found.length <= MAX_RESULTS) return found;
    const starts = found.filter((i) => i.name.startsWith(this._query));
    const picked = new Set([...starts, ...found].slice(0, MAX_RESULTS));
    return found.filter((i) => picked.has(i));
  }

  _t(key, value) {
    return say(languageOf(this._hass), key, value);
  }

  _build() {
    const input = el("input", { type: "text", autocomplete: "off", spellcheck: false });
    input.setAttribute("enterkeyhint", "done");
    const clear = el("button", { type: "button", className: "clear", textContent: "×" });
    const ui = (this._ui = {
      input,
      title: el("h2"),
      clear,
      search: el("div", { className: "search" }, input, clear),
      error: el("div", { className: "message error" }),
      none: el("div", { className: "message" }),
      add: el("button", { type: "button", className: "add" }),
      sale: el("button", { type: "button", className: "sale" }),
      prices: el("div", { className: "message small" }),
      checked: el("div", { className: "message small checked" }),
      card: el("ha-card"),
    });
    ui.error.setAttribute("role", "alert");

    const reset = () => {
      input.value = "";
      this._update();
    };
    input.addEventListener("input", () => {
      this._error = "";
      this._update();
    });
    input.addEventListener("keydown", (ev) => {
      if (ev.isComposing) return;
      if (ev.key === "Enter") this._enter();
      if (ev.key === "Escape" && input.value) {
        ev.stopPropagation();
        reset();
      }
    });
    clear.addEventListener("click", () => {
      reset();
      input.focus();
    });
    ui.sale.addEventListener("click", () => {
      this._saleOnly = !this._saleOnly;
      this._update();
    });
    ui.add.addEventListener("mousedown", (ev) => ev.preventDefault());
    ui.add.addEventListener("click", () => this._add());

    ui.card.append(
      ui.title,
      ui.search,
      ui.sale,
      ui.error,
      ui.none,
      ui.add,
      ui.prices,
      ui.checked
    );
    this.attachShadow({ mode: "open" }).append(el("style", { textContent: STYLE }), ui.card);
    this._createNative().catch((err) => {
      console.error(`${TYPE}: the built-in to-do list card could not be loaded`, err);
      this._error = String(err?.message ?? err);
      this._update();
    });
  }

  _update() {
    if (!this._config || !this._hass) return;
    const ui = this._ui;
    const query = this._query;
    const pricesOn = this._config.show_prices !== false;
    const sales =
      pricesOn && this._prices.enabled ? this._items.filter((i) => this._isOnSale(i)).length : 0;
    if (!sales) this._saleOnly = false;
    const filtering = this._filtering;
    const found = filtering ? this._found() : [];
    const placeholder = this._t(
      this._ownAdd && this._can(FEATURE.CREATE) ? "searchAdd" : "search"
    );

    ui.title.textContent = this._config.title ?? "";
    ui.title.hidden = !this._config.title;
    ui.input.placeholder = placeholder;
    ui.input.setAttribute("aria-label", placeholder);
    ui.clear.setAttribute("aria-label", this._t("clear"));
    ui.clear.hidden = !ui.input.value;
    ui.search.hidden = this._plain;
    ui.sale.hidden = this._plain || !sales;
    ui.sale.textContent = this._t("onSale", sales);
    ui.sale.setAttribute("aria-pressed", String(this._saleOnly));
    ui.error.textContent = this._error;
    ui.error.hidden = !this._error;
    const many = found.length > MAX_RESULTS;
    ui.none.textContent = many ? this._t("more", MAX_RESULTS) : this._t("none");
    ui.none.hidden = !(filtering && this._all && (many || !found.length));
    ui.add.textContent = `+ ${this._t("add", ui.input.value.trim())}`;
    ui.add.hidden = !this._canAdd();

    if (this.isConnected && pricesOn) this._prices.connect(this._hass);
    const pause = pricesOn && this._prices.any && !query ? this._prices.pause : undefined;
    ui.prices.hidden = !pause || pause.why === "limited"; // a short, normal wait
    ui.prices.textContent = pause ? this._problem(pause) : "";
    ui.checked.textContent = pricesOn && this._prices.enabled ? this._checkedText() : "";
    ui.checked.hidden = !ui.checked.textContent;

    if (!this._native) return;
    this._show?.(filtering && this._all ? this._best(found).map((i) => i.item) : this._all);
    this._native.toggleAttribute("data-searching", filtering);
    const config = this._nativeConfig();
    const key = JSON.stringify(config);
    if (key !== this._nativeKey) {
      this._nativeKey = key;
      this._native.setConfig?.(config);
    }
    this._decorate();
    if (pricesOn && this.isConnected) {
      if (this._config.price_links) {
        this._prices.import(this._config.price_links).catch((err) => console.warn(TYPE, err));
      }
      this._prices.refresh(this._config.entity, this._items.map((i) => i.name));
    }
  }
}

/* ==================================================================== */
/*  Settings: the built-in card's editor with the price settings below  */
/* ==================================================================== */

class ShoppingSearchCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    const { show_prices, price_shops, price_links, price_days, ...rest } = config;
    this.native.setConfig(rest);
    this._update();
  }

  set hass(hass) {
    this._hass = hass;
    this.native.hass = hass;
    this._update();
  }

  set lovelace(lovelace) {
    this.native.lovelace = lovelace;
  }

  connectedCallback() {
    if (this._form) return;
    this._form = document.createElement("ha-form");
    this._form.schema = [
      { name: "show_prices", selector: { boolean: {} } },
      {
        name: "price_shops",
        selector: {
          select: {
            multiple: true,
            reorder: true,
            mode: "dropdown",
            options: Object.entries(SHOPS).map(([value, label]) => ({ value, label })),
          },
        },
      },
    ];
    const labels = { show_prices: "showPrices", price_shops: "priceShops" };
    const text = (key) => say(languageOf(this._hass), key);
    this._form.computeLabel = ({ name }) => text(labels[name]);
    this._form.computeHelper = ({ name }) => (name === "show_prices" ? text("showPricesHelp") : "");
    this._form.style.cssText = "display: block; margin-top: 24px";
    this._form.addEventListener("value-changed", (ev) => {
      ev.stopPropagation();
      this._save({ ...this._config, ...ev.detail.value });
    });
    this.native.addEventListener("config-changed", (ev) => {
      ev.stopPropagation();
      const { show_prices, price_shops } = this._config;
      this._save({ ...ev.detail.config, show_prices, price_shops });
    });
    this.append(this.native, this._form);
    this._update();
  }

  _save(config) {
    delete config.price_links; // from the file-only version
    delete config.price_days;
    if (config.show_prices !== false) delete config.show_prices;
    if (!config.price_shops?.length) delete config.price_shops;
    const event = new Event("config-changed", { bubbles: true, composed: true });
    event.detail = { config };
    this.dispatchEvent(event);
  }

  _update() {
    if (!this._form || !this._config) return;
    const { show_prices = true, price_shops = [] } = this._config;
    this._form.hass = this._hass;
    this._form.data = { show_prices, price_shops };
  }
}

if (!customElements.get(TYPE)) {
  customElements.define(TYPE, ShoppingSearchCard);
  customElements.define(`${TYPE}-editor`, ShoppingSearchCardEditor);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: TYPE,
    name: "Shopping Search Card",
    description: "The built-in to-do list with search, and unchecked items back on top.",
    preview: true,
  });
  console.info(`${TYPE} ${VERSION}`);
} else {
  console.warn(`${TYPE} ${VERSION}: another copy is loaded. Remove it from Settings > Dashboards > Resources.`);
}
