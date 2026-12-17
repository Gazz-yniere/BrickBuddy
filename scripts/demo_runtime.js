/* GitHub Pages only. Injected by build_demo.py, never loaded by the Flask app.
   Real templates + real app scripts; this adapter replaces the unavailable server.
   Only fictional quantities are persisted. API keys and image URLs are never saved. */
(() => {
  "use strict";
  const data = window.BRICKBUDDY_DEMO;
  const script = document.currentScript || [...document.scripts].find((s) => s.src.endsWith("/demo/runtime.js"));
  // La démo générée vit sous /demo/, l'adaptateur sous /assets/ : la base vient
  // du payload pour fonctionner aussi avec un préfixe de projet Pages.
  const base = data.base ? new URL(data.base, script.src) : new URL("../demo/", script.src);
  const storageKey = `brickbuddy-demo-v1:${base.pathname}`;
  const nativeFetch = window.fetch.bind(window);
  const parse = (markup) => new DOMParser().parseFromString(markup, "text/html");
  const all = (root, selector) => [...root.querySelectorAll(selector)];
  const sum = (items, field) => items.reduce((total, item) => total + Number(item[field] || 0), 0);
  const text = (root, selector, value) => { const node = root.querySelector(selector); if (node) node.textContent = value; };
  const fold = (value) => String(value).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const key = (part) => `${part.part_num}:${part.color_id}`;
  const money = (amount) => `${amount.toFixed(2).replace(".", ",")} €`;
  const parts = structuredClone(data.parts);
  const components = structuredClone(data.components);
  const stock = structuredClone(data.stock);
  const gathering = data.sets.filter((item) => item.in_gathering).map((item) => item.id);
  const prices = new Map(data.prices.map((part) => [key(part), part.price_gbp * 1.18]));
  let selection = [];
  let pendingIntro = null;

  function localRoute(input) {
    const url = new URL(input, location.href);
    if (url.origin !== base.origin || !url.pathname.startsWith(base.pathname)) return null;
    return "/" + url.pathname.slice(base.pathname.length).replace(/\/$/, "").replace(/index\.html$/, "").replace(/\/$/, "");
  }
  function readState() {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || "null");
      if (!saved) return;
      for (const [rows, values, field] of [[parts, saved.parts, "missing_quantity"], [components, saved.components, "missing_quantity"], [stock, saved.stock, "quantity"]]) {
        for (const row of rows) {
          const value = values?.[row.id];
          if (Number.isSafeInteger(value) && value >= 0) row[field] = field === "quantity" ? Math.min(value, 99999) : Math.min(value, row.quantity);
        }
      }
      selection = (saved.selection || []).filter((id) => gathering.includes(id));
    } catch { /* Storage can be disabled or contain an obsolete demo version. */ }
  }
  function save() {
    const values = (rows, field) => Object.fromEntries(rows.map((row) => [row.id, row[field]]));
    try {
      localStorage.setItem(storageKey, JSON.stringify({parts: values(parts, "missing_quantity"), components: values(components, "missing_quantity"), stock: values(stock, "quantity"), selection}));
    } catch { /* The demo still works in memory when storage is unavailable. */ }
  }
  function reset() {
    try { localStorage.removeItem(storageKey); } catch { /* No persistent storage. */ }
    location.href = base.href;
  }
  readState();

  function setMissing(part, value) {
    const previous = part.missing_quantity;
    part.missing_quantity = Math.max(0, Math.min(part.quantity, value));
    for (const component of components.filter((row) => row.set_id === part.set_id && row.fig_num === part.part_num)) {
      component.missing_quantity = Math.max(0, Math.min(component.quantity, component.missing_quantity + part.missing_quantity - previous));
    }
  }
  function patchForm(form, missing, quantity) {
    text(form, ".set-missing-count", missing);
    form.querySelector(".set-missing-count")?.setAttribute("aria-label", `${missing} pièce(s) manquante(s)`);
    form.classList.toggle("is-complete", missing === 0);
    form.querySelectorAll("button[name]").forEach((button) => {
      button.disabled = button.name === "mark_complete" || button.value === "-1" ? missing === 0 : missing >= quantity;
    });
    form.closest(".collection-part-card")?.classList.toggle("part-done", missing === 0);
  }
  function inventoryQuantities(part) {
    const matching = parts.filter((row) => key(row) === key(part));
    const collected = matching.filter((row) => data.sets.find((item) => item.id === row.set_id)?.in_collection);
    const reserved = matching.filter((row) => { const item = data.sets.find((entry) => entry.id === row.set_id); return item.in_gathering && !item.in_collection; });
    const found = (rows) => sum(rows, "quantity") - sum(rows, "missing_quantity");
    const quantities = {stock: stock.find((row) => key(row) === key(part))?.quantity || 0, sets: found(collected), reserved: found(reserved)};
    return {...quantities, total: quantities.stock + quantities.sets + quantities.reserved,
      setCount: collected.filter((row) => row.quantity > row.missing_quantity).length,
      reservedCount: reserved.filter((row) => row.quantity > row.missing_quantity).length};
  }
  function allocation(card, className, label, value, visible) {
    let row = card.querySelector(`.${className}`);
    if (!row) {
      row = document.createElement("div");
      row.className = `alloc-row ${className}`;
      const name = document.createElement("span"); name.className = "alloc-label"; name.textContent = label;
      const amount = document.createElement("span"); amount.className = "alloc-value";
      row.append(name, amount);
      card.querySelector(".part-alloc").append(row);
    }
    row.hidden = !visible;
    text(row, ".alloc-value", value);
  }
  function patchQuantities(root) {
    for (const form of all(root, ".set-status-form, .minifig-part-status-form")) {
      const component = form.classList.contains("minifig-part-status-form");
      const id = Number(form.action.match(/\/(\d+)\/(?:missing|status)$/)?.[1]);
      const part = (component ? components : parts).find((row) => row.id === id);
      if (!part) continue;
      patchForm(form, part.missing_quantity, part.quantity);
      if (form.querySelector('[name="return_to"]')?.value === "missing") {
        const item = data.sets.find((row) => row.id === part.set_id);
        text(form, ".set-tag small:not(.set-meta)", `${item.title} · ×${part.missing_quantity} manquante(s)`);
      }
      if (component) {
        text(form.closest(".minifig-part"), ".minifig-part-missing-total strong", part.missing_quantity);
        form.closest(".minifig-part").classList.toggle("is-found", part.missing_quantity === 0);
      }
    }
    for (const card of all(root, ".piece-card:not(.verify-piece)")) {
      const forms = all(card, ".set-status-form");
      const missing = forms.reduce((total, form) => total + Number(form.querySelector(".set-missing-count").textContent), 0);
      text(card, ".part-missing-total strong", missing);
      card.classList.toggle("is-found", missing === 0);
      const total = card.querySelector(".part-missing-total strong");
      if (total) { total.classList.toggle("accent-found", !missing); total.classList.toggle("accent-missing", missing > 0); }
      const hint = card.querySelector(".stock-hint");
      if (hint) {
        const form = hint.querySelector("form");
        const entry = stock.find((row) => row.part_num === form.elements.part_num.value && row.color_id === Number(form.elements.color_id.value));
        const quantity = entry?.quantity || 0;
        hint.dataset.stock = quantity;
        hint.hidden = missing === 0 || quantity === 0;
        hint.classList.toggle("stock-enough", quantity >= missing);
        hint.classList.toggle("stock-partial", quantity < missing);
        text(hint, "[data-stock-status]", `Vrac : ${quantity} · ${quantity >= missing ? "suffisant" : `insuffisant (${missing} requis)`}`);
      }
    }
    for (const card of all(root, ".set-card[data-set-id]")) {
      const rows = parts.filter((part) => part.set_id === Number(card.dataset.setId));
      const quantity = sum(rows, "quantity"), missing = sum(rows, "missing_quantity"), found = quantity - missing;
      const pct = quantity ? Math.floor(100 * found / quantity) : 0;
      text(card, ".set-progress strong", missing);
      text(card, ".candidate-progress-pct", `${pct} %`);
      text(card, ".collection-progress-caption > span:first-child", `${found} / ${quantity} pièces`);
      text(card, ".collection-progress-pct", `${pct} %`);
      const progress = card.querySelector("progress");
      if (progress) { progress.value = found; progress.max = quantity || 1; progress.setAttribute("aria-label", `${found} pièces trouvées sur ${quantity}`); }
      const status = card.querySelector(".collection-status");
      if (status) { status.textContent = missing ? "Incomplet" : "Complet"; status.classList.toggle("is-complete", !missing); status.classList.toggle("is-incomplete", missing > 0); }
      const complete = card.querySelector('form[action$="/complete-parts"] button');
      if (complete) { complete.disabled = !quantity; complete.title = missing ? "Tout trouvé" : "Tout chercher"; }
    }
    for (const card of all(root, ".inventory-part-card")) {
      const part = stock.find((row) => row.part_num === card.dataset.part && row.color_id === Number(card.dataset.color));
      if (!part) continue;
      const values = inventoryQuantities(part);
      Object.assign(card.dataset, values);
      text(card, ".inventory-part-quantity", `×${values.total}`);
      text(card, ".stock-qty", values.stock);
      const minus = card.querySelector('.stock-step-form button[value="-1"]');
      if (minus) minus.disabled = !values.stock;
      allocation(card, "alloc-sets", "sets", `${values.setCount} set(s) · ${values.sets} pièces`, values.sets > 0);
      allocation(card, "alloc-reserved", "réservé", `${values.reserved} · ${values.reservedCount} set(s)`, values.reserved > 0);
      allocation(card, "alloc-price", "prix", `${money(prices.get(key(part)) || 0)} l’unité · ${money((prices.get(key(part)) || 0) * values.total)}`, true);
      if (!values.total) card.remove();
    }
    text(root, '[data-nav-count="missing"]', sum(parts.filter((part) => data.sets.find((item) => item.id === part.set_id).in_collection), "missing_quantity"));
  }

  function filterResults(root, url, route) {
    const params = url.searchParams;
    const search = fold(params.get("q") || "");
    const color = params.get("color") || "";
    const colorSelect = root.querySelector('select[name="color"]');
    if (colorSelect) colorSelect.value = color;
    const colorLabel = colorSelect?.selectedOptions[0]?.textContent || color;
    const sort = params.get("sort") || "color";
    const sortSelect = root.querySelector('select[name="sort"]');
    if (sortSelect) sortSelect.value = sort;
    const searchInput = root.querySelector('input[name="q"]');
    if (searchInput) searchInput.value = params.get("q") || "";
    const origin = params.get("origin") || "all";
    for (const link of all(root, ".candidate-select, .candidate-filter-note a, .results-set-reset")) {
      const target = new URL(link.href);
      for (const name of ["q", "color", "sort"]) {
        if (params.get(name)) target.searchParams.set(name, params.get(name));
        else target.searchParams.delete(name);
      }
      link.href = target.href;
    }
    for (const chip of all(root, ".origin-chips a")) {
      const target = new URL(chip.href);
      chip.classList.toggle("is-active", target.searchParams.get("origin") === origin);
      target.searchParams.set("q", params.get("q") || ""); target.searchParams.set("color", color);
      chip.href = target.href;
    }
    for (const group of all(root, "[data-color-group], .inventory-color")) {
      const groupName = group.querySelector("h3")?.textContent || "";
      if (color && fold(groupName) !== fold(colorLabel)) { group.remove(); continue; }
      for (const card of all(group, ".piece-card, .inventory-part-card")) {
        let haystack = card.textContent + " " + groupName + " " + all(card, "img").map((image) => image.alt).join(" ");
        if (card.matches(".inventory-part-card")) {
          for (const part of parts.filter((row) => row.part_num === card.dataset.part && row.color_id === Number(card.dataset.color))) {
            const item = data.sets.find((entry) => entry.id === part.set_id);
            haystack += ` ${item.set_num} ${item.title}`;
          }
        }
        const quantities = ["stock", "sets", "reserved"].filter((name) => Number(card.dataset[name]) > 0);
        const wrongOrigin = card.matches(".inventory-part-card") && origin !== "all" && (origin === "mixed" ? quantities.length < 2 : !quantities.includes(origin));
        const completedMissing = route === "/manquantes" && Number(card.querySelector(".part-missing-total strong")?.textContent) === 0;
        if ((search && !fold(haystack).includes(search)) || wrongOrigin || completedMissing) card.remove();
      }
      const cards = all(group, ".piece-card, .inventory-part-card");
      if (!cards.length) { group.remove(); continue; }
      text(group, ".color-heading span", `${cards.length} référence(s)`);
      if (group.matches(".inventory-color")) {
        text(group, ".color-totals strong", cards.reduce((total, card) => total + Number(card.dataset.total), 0));
      } else {
        const missing = cards.reduce((total, card) => total + Number(card.querySelector(".part-missing-total strong").textContent), 0);
        const quantity = cards.reduce((total, card) => total + Number(card.querySelector(".part-missing-total").dataset.quantity), 0);
        text(group, "[data-color-missing]", missing); text(group, "[data-color-total]", `/${quantity}`);
        const progress = group.querySelector(".color-progress"); if (progress) { progress.value = quantity - missing; progress.max = quantity || 1; }
        if (route === "/pieces") group.open = missing > 0;
        const score = (card) => sort === "quantity" ? -Number(card.querySelector(".part-missing-total").dataset.quantity) : sort === "missing" ? -Number(card.querySelector(".part-missing-total strong").textContent) : 0;
        cards.sort((a, b) => score(a) - score(b) || (sort === "name" ? a.textContent.localeCompare(b.textContent, "fr") : Number(a.classList.contains("is-found")) - Number(b.classList.contains("is-found"))));
        cards.forEach((card) => card.parentElement.append(card));
      }
    }
    const inventoryCards = all(root, ".inventory-part-card");
    if (route === "/inventaire") {
      const total = (name) => inventoryCards.reduce((result, card) => result + Number(card.dataset[name]), 0);
      const tiles = all(root, ".inv-stats .stat-tile strong");
      ["total", "stock", "sets", "reserved"].forEach((name, index) => { if (tiles[index]) tiles[index].textContent = total(name); });
      if (tiles[4]) tiles[4].textContent = money(inventoryCards.reduce((result, card) => result + Number(card.dataset.total) * (prices.get(`${card.dataset.part}:${card.dataset.color}`) || 0), 0));
      text(root, ".stat-tile-note span", `${inventoryCards.length} référence(s) avec un prix fictif`);
      text(root, "[data-part-count-label]", `${inventoryCards.length} références`);
      text(root, "[data-color-summary]", `${all(root, ".inventory-color").length} couleurs · ${total("total")} pièces`);
    }
    if (route === "/pieces") text(root, "[data-gathering-part-summary]", `${all(root, ".color-groups .piece-card").length} références · ${all(root, "[data-color-group]").length} couleurs`);
    if (route === "/manquantes") {
      const cards = all(root, ".color-groups .piece-card");
      const missing = cards.reduce((total, card) => total + Number(card.querySelector(".part-missing-total strong").textContent), 0);
      text(root, "#missing-parts-total", missing);
      text(root, ".results-heading h2 span", `${cards.length} références`);
      text(root, ".results-heading > span", `${all(root, "[data-color-group]").length} couleurs · ${missing} pièces`);
    }
    if (route === "/sets") {
      for (const card of all(root, ".collection-set-card")) if (search && !fold(card.textContent).includes(search)) card.remove();
      for (const theme of all(root, ".collection-theme")) if (!theme.querySelector(".collection-set-card")) theme.remove();
    }
    if (["/pieces", "/inventaire", "/manquantes", "/sets"].includes(route) && !root.querySelector(".piece-card, .inventory-part-card, .collection-set-card") && !root.querySelector(".empty-state")) {
      const message = document.createElement("section"); message.className = "empty-state"; message.textContent = "Aucun résultat pour ces filtres.";
      root.querySelector("[data-page-results]").append(message);
    }
  }

  function banner(root, route) {
    const host = root.querySelector("[data-page-results]");
    if (!host) return;
    const note = document.createElement("section");
    note.className = "notice-card";
    note.setAttribute("aria-label", "Démonstration");
    note.textContent = "Démo locale · Deux sets réels (76428-1, 75193-1) ; quantités suivies et prix fictifs, gardés uniquement dans ce navigateur. ";
    if (route === "/" || route === "/inventaire/verifier") note.append("Les graphiques et analyses présentent le jeu de départ. ");
    if (route === "/inventaire/verifier") {
      note.append("Essaie : ");
      for (const number of ["75193-1", "31058-1", "31124-1"]) {
        const link = document.createElement("a"); link.href = new URL(`inventaire/verifier/?set_num=${number}`, base).href; link.textContent = number;
        note.append(link, " · ");
      }
    }
    host.prepend(note);
    for (const field of all(root, 'input[name="REBRICKABLE_API_KEY"], input[name="BRICKOWL_API_KEY"]')) {
      field.disabled = true; field.placeholder = "Indisponible dans la démo publique";
    }
    const logout = root.querySelector('form[action$="/logout"] button');
    if (logout) logout.textContent = "Réinitialiser la démo ↺";
  }
  function render(input) {
    const url = new URL(input, location.href), route = localRoute(url);
    let snapshotKey = route;
    if (route === "/pieces") {
      if (url.searchParams.has("set")) {
        selection = [...new Set(url.searchParams.getAll("set").flatMap((value) => value.split(",")).map(Number))].filter((id) => gathering.includes(id)).sort((a, b) => a - b);
        if (selection.length === gathering.length) selection = [];
        save();
      }
      if (selection.length) snapshotKey += "?" + selection.map((id) => `set=${id}`).join("&");
    }
    if (route === "/manquantes") snapshotKey = "/manquantes:all";
    if (route === "/inventaire/verifier" && url.searchParams.get("set_num")) {
      let number = url.searchParams.get("set_num").trim(); if (!number.includes("-")) number += "-1";
      const candidate = `${route}?set_num=${number}`;
      if (data.pages[candidate]) snapshotKey = candidate;
    }
    const markup = data.pages[snapshotKey];
    if (!markup) return null;
    const root = parse(markup);
    patchQuantities(root);
    if (route === "/inventaire/verifier" && url.searchParams.get("set_num") && snapshotKey === route) {
      const error = document.createElement("section"); error.className = "notice-card";
      error.textContent = "Cette référence n’est pas incluse dans la démo. Essaie 75193-1, 31058-1 ou 31124-1.";
      root.querySelector("[data-page-results]").append(error);
      root.querySelector('[name="set_num"]').value = url.searchParams.get("set_num");
    }
    filterResults(root, url, route);
    banner(root, route);
    if (root.querySelector(".topbar-intro")) pendingIntro = root.querySelector(".topbar-intro").innerHTML;
    return root;
  }
  window.fetch = async (input, options = {}) => {
    const url = new URL(input instanceof Request ? input.url : input, location.href);
    const route = localRoute(url);
    if (route === null) throw new Error("Les requêtes externes sont désactivées dans la démo.");
    if ((options.method || (input instanceof Request ? input.method : "GET")).toUpperCase() !== "GET") throw new Error("Cette action nécessite l’application complète.");
    if (route.startsWith("/static/") || route.startsWith("/demo/")) return nativeFetch(input, options);
    const root = render(url);
    if (!root) throw new Error("Cette action nécessite l’application complète.");
    const response = new Response(root.documentElement.outerHTML, {headers: {"Content-Type": "text/html; charset=utf-8"}});
    Object.defineProperty(response, "url", {value: url.href});
    return response;
  };

  async function refresh() {
    const opened = all(document, ".collection-set-card[open]").map((card) => card.dataset.setId);
    await applyPage(await window.fetch(location.href));
    for (const id of opened) {
      const card = document.querySelector(`.collection-set-card[data-set-id="${id}"]`);
      if (card) card.open = true;
    }
  }
  function changeFrom(form, row) {
    return form.get("mark_complete") ? 0 : row.missing_quantity + Number(form.get("change") || 0);
  }
  const unsupported = "Cette action nécessite l’application complète (imports/exports, ajout de références, gestion des sets, notices et paramètres). Aucune requête n’a été envoyée.";
  document.addEventListener("click", (event) => {
    const link = event.target.closest?.("a[href]");
    if (!link || link.target === "_blank") return;
    const route = localRoute(link.href);
    if (route === null || data.pages[route] || route?.startsWith("/static/") || route?.startsWith("/demo/")) return;
    event.preventDefault(); event.stopImmediatePropagation();
    showInteractionError(unsupported);
  }, true);
  document.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || form.method === "dialog" || form.method.toLowerCase() === "get") return;
    event.preventDefault(); event.stopImmediatePropagation();
    const route = localRoute(form.action);
    const fields = new FormData(form);
    if (event.submitter?.name) fields.set(event.submitter.name, event.submitter.value);
    let match;
    try {
      if (route === "/logout") { reset(); return; }
      if ((match = route?.match(/^\/parts\/(\d+)\/missing$/))) {
        const part = parts.find((row) => row.id === Number(match[1])); setMissing(part, changeFrom(fields, part));
      } else if ((match = route?.match(/^\/minifig-parts\/(\d+)\/status$/))) {
        const part = components.find((row) => row.id === Number(match[1]));
        part.missing_quantity = Math.max(0, Math.min(part.quantity, changeFrom(fields, part)));
        const parent = parts.find((row) => row.set_id === part.set_id && row.part_num === part.fig_num);
        parent.missing_quantity = Math.max(...components.filter((row) => row.set_id === part.set_id && row.fig_num === part.fig_num).map((row) => row.missing_quantity));
      } else if ((match = route?.match(/^\/sets\/(\d+)\/complete-parts$/))) {
        const rows = parts.filter((row) => row.set_id === Number(match[1]));
        const complete = sum(rows, "missing_quantity") > 0;
        rows.forEach((row) => setMissing(row, complete ? 0 : row.quantity));
      } else if ((match = route?.match(/^\/stock\/(\d+)\/adjust$/))) {
        const row = stock.find((item) => item.id === Number(match[1]));
        row.quantity = Math.max(0, Math.min(99999, row.quantity + Number(fields.get("change") || 0)));
      } else if (route === "/stock") {
        const row = stock.find((item) => item.part_num === fields.get("part_num")?.trim() && item.color_id === Number(fields.get("color_id")));
        const quantity = Number(fields.get("quantity") || 1);
        if (!row || !Number.isSafeInteger(quantity) || quantity <= 0) throw new Error("Dans la démo, ajoute une référence/couleur déjà présente dans l’inventaire et une quantité entière positive.");
        row.quantity = Math.min(99999, row.quantity + quantity);
      } else if (route === "/pieces/take-stock" || /^\/sets\/\d+\/take-stock$/.test(route)) {
        const setId = Number(route.match(/^\/sets\/(\d+)/)?.[1]);
        const rows = parts.filter((row) => gathering.includes(row.set_id) && (setId ? row.set_id === setId : row.part_num === fields.get("part_num") && row.color_id === Number(fields.get("color_id"))));
        for (const part of rows) {
          const row = stock.find((item) => key(item) === key(part));
          const take = Math.min(row?.quantity || 0, part.missing_quantity);
          if (row) row.quantity -= take;
          setMissing(part, part.missing_quantity - take);
        }
      } else { throw new Error(unsupported); }
      save(); await refresh();
    } catch (error) { showInteractionError(error.message || unsupported); }
  }, true);
  document.addEventListener("page-updated", () => {
    if (pendingIntro) document.querySelector(".topbar-intro").innerHTML = pendingIntro;
    pendingIntro = null;
  });
  // The main app uses lazy fragments, menus, lightboxes, filters and radios as-is.
  const initial = render(location.href);
  if (initial) {
    for (const selector of ["[data-page-results]", ".topbar-intro", ".sidebar-bottom"]) {
      const fresh = initial.querySelector(selector), current = document.querySelector(selector);
      if (fresh && current) current.replaceChildren(...fresh.childNodes);
    }
    text(document, '[data-nav-count="missing"]', initial.querySelector('[data-nav-count="missing"]')?.textContent || "0");
  }
  pendingIntro = null;
  let searchTimer;
  document.addEventListener("input", (event) => {
    const form = event.target.closest?.(".set-search");
    if (form) { clearTimeout(searchTimer); searchTimer = setTimeout(() => { if (form.isConnected) form.requestSubmit(); }, 350); }
  });
})();
