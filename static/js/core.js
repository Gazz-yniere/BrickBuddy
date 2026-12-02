/* Couche commune : popin de confirmation, messages, roue de chargement et
   mise à jour des pages sans rechargement. Les fichiers js/* s'appuient sur elle. */

function showInteractionError(message) {
  const container = document.querySelector("#interaction-messages");
  if (!container) {
    return;
  }
  container.replaceChildren();
  const flash = document.createElement("div");
  flash.className = "flash error";
  flash.textContent = message;
  container.append(flash);
  container.hidden = false;
}

// Roue de chargement : le bouton reste en place, rien ne bouge pendant l'attente.
function startLoading(control) {
  if (!(control instanceof HTMLElement) || control.classList.contains("is-loading")) {
    return;
  }
  control.classList.add("is-loading");
  control.setAttribute("aria-busy", "true");
  if (!control.querySelector(".button-spinner")) {
    const spinner = document.createElement("span");
    spinner.className = "button-spinner";
    spinner.setAttribute("aria-hidden", "true");
    control.prepend(spinner);
  }
}

function stopLoading(control) {
  if (!(control instanceof HTMLElement)) {
    return;
  }
  control.classList.remove("is-loading");
  control.removeAttribute("aria-busy");
  control.querySelector(".button-spinner")?.remove();
}

window.addEventListener("pageshow", () => {
  document.querySelectorAll(".is-loading").forEach(stopLoading);
});

// Les panneaux dépliables gardent leur état d'ouverture quand la page est
// remplacée sans rechargement : une ligne ouverte ne se referme pas au clic.
function detailsKey(details) {
  if (details.hasAttribute("data-group-key")) {
    return JSON.stringify(["couleur", details.dataset.groupKey]);
  }
  if (details.hasAttribute("data-minifig-set")) {
    return JSON.stringify(["figurine", details.dataset.minifigSet, details.dataset.minifigFig]);
  }
  return null;
}

function rememberDetails(root) {
  const opened = new Map();
  root.querySelectorAll("details").forEach((details) => {
    const key = detailsKey(details);
    if (key !== null) {
      opened.set(key, details.open);
    }
  });
  return opened;
}

function restoreDetails(root, opened) {
  root.querySelectorAll("details").forEach((details) => {
    const key = detailsKey(details);
    if (key !== null && opened.has(key)) {
      details.open = opened.get(key);
    }
  });
}

// La popin est partagée : chaque formulaire précise son titre et son libellé
// d'action, pour ne jamais proposer « Retirer le set » sur une notice.
document.addEventListener("submit", (event) => {
  const form = event.target;
  if (
    !(form instanceof HTMLFormElement) ||
    !form.matches("[data-confirm]") ||
    form.dataset.confirmed === "true"
  ) {
    return;
  }

  const dialog = document.querySelector("#confirm-dialog");
  if (!(dialog instanceof HTMLDialogElement)) {
    return;
  }

  event.preventDefault();
  const title = dialog.querySelector("[data-confirm-title]");
  if (title) {
    title.textContent = form.dataset.confirmTitle || "Confirmer le retrait";
  }
  const confirmButton = dialog.querySelector("[data-confirm-button]");
  if (confirmButton) {
    confirmButton.textContent = form.dataset.confirmButton || "Retirer le set";
  }
  dialog.querySelector("[data-confirm-message]").textContent =
    form.dataset.confirmMessage || "Confirmer cette action ?";
  dialog.addEventListener(
    "close",
    () => {
      if (dialog.returnValue !== "confirm") {
        return;
      }
      // Le retrait d'une notice se traite sans recharger la page : le carrousel
      // garde la liste complète des livres trouvés.
      document.dispatchEvent(new CustomEvent("action-confirme", { detail: { form } }));
      if (form.matches(".instruction-delete-form")) {
        return;
      }
      form.dataset.confirmed = "true";
      form.requestSubmit();
    },
    { once: true },
  );
  dialog.showModal();
});

/* Mise à jour sans rechargement : par défaut, toute écriture et tout filtre est
   envoyé en fetch, la page réponse remplace la zone de résultats. Le serveur
   garde sa réponse HTML habituelle, aucun protocole nouveau n'est nécessaire.
   Les formulaires qui s'excluent eux-mêmes portent data-static. */
const RESULTS_HOST = "[data-page-results]";

// Les formulaires qui traitent leur propre réponse JSON ne passent pas par ici.
const NATIVE_FORMS =
  ".set-status-form, .minifig-part-status-form, .stock-take-form, .stock-step-form, " +
  ".stock-add-form, .add-stock-form, .instruction-download-form, .instruction-upload";

async function fetchPage(url, body) {
  const response = await fetch(url, {
    method: body ? "POST" : "GET",
    ...(body ? { body } : {}),
    headers: { "X-Requested-With": "XMLHttpRequest" },
  });
  if (!response.ok) {
    throw new Error("La page n'a pas pu être mise à jour.");
  }
  return response;
}

// La page réponse remplace la zone de résultats : compteurs, filtres, messages
// et navigation suivent, rien ne se recharge.
async function applyPage(response) {
  const host = document.querySelector(RESULTS_HOST);
  if (!host) {
    return false; // page sans zone de résultats (écran de connexion)
  }
  const parsed = new DOMParser().parseFromString(await response.text(), "text/html");
  const fresh = parsed.querySelector(RESULTS_HOST);
  if (!fresh) {
    throw new Error("La page n'a pas pu être mise à jour.");
  }
  const opened = rememberDetails(host);
  host.replaceChildren(...fresh.children);
  restoreDetails(host, opened);
  syncNavigationCounts(parsed);
  syncNavigationActive(parsed);
  syncBreadcrumb(parsed);
  refreshCssIfChanged(parsed);
  document.dispatchEvent(new CustomEvent("page-updated", { detail: { host } }));
  return true;
}

// Une feuille de style qui a changé de contenu change d'empreinte dans la page
// réponse. Le remplacement de la zone de résultats ne touche pas le <head> :
// sans cette relecture, la navigation dynamique garderait l'ancienne feuille.
function refreshCssIfChanged(parsed) {
  document.querySelectorAll("head link[rel='stylesheet']").forEach((link) => {
    const current = link.getAttribute("href");
    const fresh = parsed.querySelector(`head link[rel='stylesheet'][href="${current}"]`);
    if (fresh && fresh.getAttribute("href") !== current) {
      link.setAttribute("href", fresh.getAttribute("href"));
    }
  });
}

async function updatePageFrom(form) {
  const target = new URL(form.action, window.location.href);
  const body = new FormData(form);
  const filtering = form.method.toLowerCase() === "get";
  if (filtering) {
    target.search = new URLSearchParams(body).toString();
  }
  const response = await fetchPage(target.toString(), filtering ? null : body);
  if (!(await applyPage(response))) {
    return false;
  }
  replaceLocation(response.url);
  return true;
}

function replaceLocation(url) {
  try {
    window.history.replaceState(window.history.state, "", url);
  } catch {
    // Contexte de navigation particulier : le libellé de l'URL n'est pas indispensable.
  }
}

function syncNavigationCounts(parsed) {
  document.querySelectorAll("[data-nav-count]").forEach((badge) => {
    const fresh = parsed.querySelector(`[data-nav-count="${badge.dataset.navCount}"]`);
    if (fresh) {
      badge.textContent = fresh.textContent;
    }
  });
}

// Un formulaire qui redirige vers une autre page change aussi l'onglet actif.
function syncNavigationActive(parsed) {
  const fresh = parsed.querySelector(".nav-link.active");
  if (!fresh) {
    return;
  }
  document.querySelectorAll(".nav-link").forEach((link) => {
    link.classList.toggle("active", link.href === fresh.href);
  });
}

function syncBreadcrumb(parsed) {
  const fresh = parsed.querySelector("[data-page-title]");
  const current = document.querySelector("[data-page-title]");
  if (fresh && current) {
    current.textContent = fresh.textContent;
  }
}

// Une action traitée en JSON ne renvoie que la carte concernée : les compteurs
// de la page reprennent la valeur réelle en redemandant la page, sans rechargement.
async function refreshCurrentPage() {
  try {
    await applyPage(await fetchPage(window.location.href, null));
  } catch {
    // L'action est bien passée : la page garde ce qu'elle affiche.
  }
}

// Les relèves (prix, taux) tournent en arrière-plan ; la page ne se recharge
// pas d'elle-même. Seule exception : la jauge de la relève des prix, sur
// « Paramètres », lit un petit état JSON tant qu'une course tourne — jamais la
// page, donc la navigation et les filtres ne bougent pas.

let priceProgressTimer = null;

function applyPriceProgress(root, state) {
  const bar = root.querySelector("progress");
  if (bar) {
    if (state.total) {
      bar.max = state.total;
      bar.value = state.done;
    } else {
      bar.max = 1;
      bar.removeAttribute("value");
    }
  }
  const label = root.querySelector("[data-progress-label]");
  if (label) {
    label.textContent = state.total
      ? `${state.done} pièces sur ${state.total}`
      : "Recherche des pièces…";
  }
  root.hidden = !state.running;
  return Boolean(state.running);
}

async function pollPriceProgress(root) {
  try {
    const response = await fetch(root.dataset.progressUrl, { cache: "no-store" });
    if (!response.ok) {
      return false;
    }
    return applyPriceProgress(root, await response.json());
  } catch {
    return false; // réseau coupé : la jauge s'arrête, la page reste utilisable
  }
}

// Une seule jauge à la fois : la zone de résultats peut être remplacée sans
// rechargement, l'ancien minuteur est alors arrêté avant le nouveau.
function startPriceProgress() {
  if (priceProgressTimer !== null) {
    window.clearInterval(priceProgressTimer);
    priceProgressTimer = null;
  }
  const root = document.querySelector("[data-price-progress]");
  if (!root) {
    return;
  }
  let wasRunning = !root.hidden;
  const tick = async () => {
    const running = await pollPriceProgress(root);
    if (running) {
      wasRunning = true;
      return;
    }
    if (priceProgressTimer !== null) {
      window.clearInterval(priceProgressTimer);
      priceProgressTimer = null;
    }
    if (wasRunning) {
      wasRunning = false;
      await refreshCurrentPage();
    }
  };
  tick();
  priceProgressTimer = window.setInterval(tick, 1000);
}

document.addEventListener("page-updated", startPriceProgress);
window.addEventListener("pageshow", startPriceProgress);

// Menu mobile : un bouton ouvre les liens au lieu d'une barre qui défile.
function closeMobileNav() {
  const sidebar = document.querySelector(".sidebar.is-open");
  if (!sidebar) {
    return;
  }
  sidebar.classList.remove("is-open");
  const toggle = sidebar.querySelector(".nav-toggle");
  if (toggle) {
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-label", "Ouvrir le menu");
  }
}

document.addEventListener("click", (event) => {
  if (!(event.target instanceof Element)) {
    return;
  }
  const toggle = event.target.closest(".nav-toggle");
  if (toggle) {
    const sidebar = toggle.closest(".sidebar");
    const open = sidebar.classList.toggle("is-open");
    toggle.setAttribute("aria-expanded", String(open));
    toggle.setAttribute("aria-label", open ? "Fermer le menu" : "Ouvrir le menu");
    return;
  }
  if (event.target.closest(".sidebar.is-open a")) {
    closeMobileNav();
  }
});
document.addEventListener("page-updated", closeMobileNav);

// Menu « ⋯ » d'un set : ouvert au clic, un seul à la fois, fermé par Échap,
// par un clic ailleurs ou par le remplacement de la page. Le bouton est dans
// le <summary> de la carte : preventDefault évite de déplier la carte.
function closeSetMenus(except) {
  document.querySelectorAll("[data-set-menu]:not([hidden])").forEach((panel) => {
    if (panel === except) {
      return;
    }
    panel.hidden = true;
    document
      .querySelector(`[data-set-menu-toggle][aria-controls="${panel.id}"]`)
      ?.setAttribute("aria-expanded", "false");
  });
}

document.addEventListener("click", (event) => {
  if (!(event.target instanceof Element)) {
    return;
  }
  const toggle = event.target.closest("[data-set-menu-toggle]");
  if (toggle) {
    event.preventDefault();
    const panel = document.getElementById(toggle.getAttribute("aria-controls"));
    if (!panel) {
      return;
    }
    closeSetMenus(panel);
    panel.hidden = !panel.hidden;
    toggle.setAttribute("aria-expanded", String(!panel.hidden));
    if (!panel.hidden) {
      panel.querySelector("a, button:not(:disabled)")?.focus();
    }
    return;
  }
  const panel = event.target.closest("[data-set-menu]");
  if (panel) {
    // Un clic dans le menu ne doit jamais déplier la carte qui le contient.
    if (!event.target.closest("a, button")) {
      event.preventDefault();
    }
    return;
  }
  closeSetMenus();
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") {
    return;
  }
  const panel = document.querySelector("[data-set-menu]:not([hidden])");
  if (panel) {
    closeSetMenus();
    document.querySelector(`[data-set-menu-toggle][aria-controls="${panel.id}"]`)?.focus();
  }
});
document.addEventListener("page-updated", () => closeSetMenus());

// « Mes sets » n'envoie plus les pièces de tous les sets dans la page : elles
// arrivent quand on déplie une carte. Les gestionnaires de formulaires sont
// délégués sur le document, les cartes insérées fonctionnent donc sans réglage.
let galleryDialogImages = [];
let galleryDialogIndex = 0;

function openGalleryDialog(thumb) {
  const dialog = document.querySelector("[data-gallery-dialog]");
  if (!dialog) {
    return;
  }
  galleryDialogImages = [
    ...thumb.closest("[data-gallery]").querySelectorAll(".set-gallery-image"),
  ];
  galleryDialogIndex = Number(thumb.dataset.index || 0);
  showGalleryImage();
  // Une popin déjà ouverte doit être fermée avant d'en afficher une autre :
  // `showModal()` sur un dialog ouvert lève une exception et gèle les clics.
  if (dialog.open) {
    dialog.close();
  }
  dialog.showModal();
}

function showGalleryImage() {
  const full = document.querySelector("[data-gallery-dialog] [data-gallery-full]");
  if (full && galleryDialogImages.length) {
    full.src = galleryDialogImages[galleryDialogIndex].src;
  }
}

// Clic sur une vignette : la photo s'ouvre en grand dans l'unique popin.
document.addEventListener("click", (event) => {
  if (!(event.target instanceof Element)) {
    return;
  }
  const thumb = event.target.closest("[data-gallery-open]");
  if (thumb) {
    openGalleryDialog(thumb);
    return;
  }
  const dialog = document.querySelector("[data-gallery-dialog]");
  if (event.target.closest("[data-gallery-close]")) {
    dialog?.close();
    return;
  }
  const arrow = event.target.closest("[data-gallery-dialog-prev], [data-gallery-dialog-next]");
  if (arrow && dialog && galleryDialogImages.length) {
    const step = arrow.hasAttribute("data-gallery-dialog-prev") ? -1 : 1;
    galleryDialogIndex =
      (galleryDialogIndex + step + galleryDialogImages.length) % galleryDialogImages.length;
    showGalleryImage();
  }
});

// Un remplacement de page referme la popin pour ne pas laisser de modal orphelin.
document.addEventListener("page-updated", () => {
  const dialog = document.querySelector("[data-gallery-dialog]");
  if (dialog?.open) {
    dialog.close();
  }
});

// Carrousel des photos d'un set : les pièces arrivent dans un fragment, donc
// les flèches sont écoutées sur le document.
document.addEventListener("click", (event) => {
  if (!(event.target instanceof Element)) {
    return;
  }
  const arrow = event.target.closest("[data-gallery-prev], [data-gallery-next]");
  if (!arrow) {
    return;
  }
  const track = arrow.closest("[data-gallery]")?.querySelector("[data-gallery-track]");
  const image = track?.querySelector(".set-gallery-image");
  if (!track || !image) {
    return;
  }
  const step = image.getBoundingClientRect().width + 8;
  track.scrollBy({
    left: arrow.hasAttribute("data-gallery-prev") ? -step : step,
    behavior: "smooth",
  });
});

// Les flèches ne servent que si la bande déborde du cadre : des photos qui
// tiennent toutes restent simplement cliquables pour l'agrandissement.
function updateGalleryArrows(gallery) {
  const track = gallery.querySelector("[data-gallery-track]");
  if (!track) {
    return;
  }
  const scrollable = track.scrollWidth > track.clientWidth + 1;
  gallery.querySelectorAll("[data-gallery-prev], [data-gallery-next]").forEach((arrow) => {
    arrow.hidden = !scrollable;
  });
}

function updateAllGalleryArrows() {
  document.querySelectorAll("[data-gallery]").forEach(updateGalleryArrows);
}

// Les photos sont chargées à la demande : leur largeur n'existe qu'à la fin du
// chargement. Sans ce recalcul, une bande encore vide paraît tenir dans le
// cadre et les flèches restent masquées une fois les photos arrivées.
document.addEventListener(
  "load",
  (event) => {
    if (!(event.target instanceof HTMLImageElement)) {
      return;
    }
    const gallery = event.target.closest("[data-gallery]");
    if (gallery) {
      updateGalleryArrows(gallery);
    }
  },
  true,
);

window.addEventListener("resize", updateAllGalleryArrows);
document.addEventListener("page-updated", updateAllGalleryArrows);

async function loadSetParts(card) {
  const host = card.querySelector("[data-set-parts]");
  if (!host || host.dataset.loadState) {
    return;
  }
  host.dataset.loadState = "loading";
  try {
    const response = await fetch(host.dataset.setPartsUrl);
    if (!response.ok) {
      throw new Error("Les pièces du set n'ont pas pu être chargées.");
    }
    const parsed = new DOMParser().parseFromString(await response.text(), "text/html");
    host.replaceChildren(...parsed.body.children);
    updateAllGalleryArrows();
    if (host.querySelector("[data-gallery]")) {
      host.dataset.loadState = "loaded";
    } else {
      // Aucune photo pour l'instant : la fiche LEGO est retentée à la prochaine
      // ouverture de la carte au lieu de garder une carte vide pour la session.
      delete host.dataset.loadState;
    }
  } catch (error) {
    delete host.dataset.loadState;
    showInteractionError(
      error instanceof Error ? error.message : "Les pièces du set n'ont pas pu être chargées.",
    );
  }
}

// L'événement `toggle` ne remonte pas : il faut l'écouter en phase capture.
document.addEventListener(
  "toggle",
  (event) => {
    if (event.target instanceof HTMLDetailsElement && event.target.matches(".set-card") && event.target.open) {
      loadSetParts(event.target);
    }
  },
  true,
);

document.addEventListener("submit", async (event) => {
  const form = event.target;
  if (
    !(form instanceof HTMLFormElement) ||
    form.matches(NATIVE_FORMS) ||
    form.matches("[data-static]") ||
    // Le formulaire de la popin close le <dialog> lui-même : ce n'est pas une
    // action sur la page, et son action par défaut est la page courante.
    form.matches("[method=\"dialog\"]") ||
    form.enctype === "multipart/form-data" ||
    (form.matches("[data-confirm]") && form.dataset.confirmed !== "true") ||
    form.dataset.pending
  ) {
    return; // upload, popin, déconnexion et formulaires JSON : leur propre comportement
  }
  if (!document.querySelector(RESULTS_HOST)) {
    return; // écran de connexion : navigation normale
  }
  // Un filtre comme une écriture : la réponse remplace la page, jamais un rechargement.
  event.preventDefault();
  const trigger =
    event.submitter instanceof HTMLElement ? event.submitter : form.querySelector("button");
  form.dataset.pending = "true";
  startLoading(trigger);
  try {
    await updatePageFrom(form);
  } catch (error) {
    showInteractionError(
      error instanceof Error ? error.message : "La page n'a pas pu être mise à jour.",
    );
  } finally {
    delete form.dataset.pending;
    stopLoading(trigger);
  }
});

// Les filtres s'appliquent dès le changement : ni bouton « Appliquer », ni
// « Effacer ». Le formulaire passe par la couche commune comme les autres.
let filterSearchTimer = null;

document.addEventListener("change", (event) => {
  const field = event.target;
  if (field instanceof HTMLInputElement && field.matches(".verify-mode input.verify-mode-radio")) {
    // Le serveur a envoyé les deux variantes : la bascule est locale, sans
    // requête ni rechargement, et l'inventaire du set n'est pas relu.
    const mode = field.value;
    // Les deux variantes portent le même mode : les radios n'ont pas de `name`
    // pour pouvoir être cochées dans les deux panneaux à la fois, sinon la
    // variante masquée garderait la sélection et le bouton visible perdrait sa teinte.
    document.querySelectorAll(".verify-mode input.verify-mode-radio").forEach((input) => {
      input.checked = input.value === mode;
    });
    document.querySelectorAll(".verify-page[data-verify-mode]").forEach((variant) => {
      variant.hidden = variant.dataset.verifyMode !== mode;
    });
    const searchMode = document.querySelector('.verify-form input[name="sets"]');
    if (searchMode) {
      searchMode.value = mode;
    }
    const active = document.querySelector(".verify-page:not([hidden])");
    const setsFilter = document.getElementById("vf-sets");
    if (setsFilter) {
      setsFilter.disabled = !active?.querySelector('label[for="vf-sets"]');
      if (setsFilter.disabled && setsFilter.checked) {
        document.getElementById("vf-all").checked = true;
      }
    }
    const url = new URL(window.location.href);
    url.searchParams.set("sets", mode);
    replaceLocation(url.toString());
    document.dispatchEvent(new CustomEvent("verify-mode-changed", { detail: { mode } }));
    return;
  }
  if (!(field instanceof HTMLSelectElement)) {
    return;
  }
  const form = field.closest(".filter-form");
  if (form && form.isConnected) {
    form.requestSubmit();
  }
});

document.addEventListener("input", (event) => {
  const field = event.target;
  if (!(field instanceof HTMLInputElement) || !field.closest(".search-box")) {
    return;
  }
  const form = field.closest(".filter-form");
  if (!form) {
    return;
  }
  window.clearTimeout(filterSearchTimer);
  filterSearchTimer = window.setTimeout(() => {
    if (form.isConnected) {
      form.requestSubmit();
    }
  }, 350);
});

// Les chips et les liens de filtre sont des liens : ils sont envoyés de la
// même façon, sans recharger la page.
document.addEventListener("click", async (event) => {
  if (!(event.target instanceof Element)) {
    return;
  }
  const link = event.target.closest("a[data-dynamic]");
  if (!(link instanceof HTMLAnchorElement) || !document.querySelector(RESULTS_HOST)) {
    return;
  }
  event.preventDefault();
  if (link.classList.contains("is-loading")) {
    return;
  }
  startLoading(link);
  try {
    const response = await fetchPage(link.href, null);
    await applyPage(response);
    replaceLocation(response.url);
  } catch (error) {
    showInteractionError(
      error instanceof Error ? error.message : "La page n'a pas pu être mise à jour.",
    );
  } finally {
    stopLoading(link);
  }
});
