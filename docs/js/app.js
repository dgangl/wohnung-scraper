import { heartBurstOn } from "./celebrate.js";
import { $, $$ } from "./dom.js";
import { loadListings } from "./data.js";
import { FilterPanel } from "./filter-panel.js";
import { GalleryViewer } from "./gallery.js";
import { COLLECTION, FilterStore, applyFilters, countByCollection, swipeQueue } from "./filters.js";
import * as format from "./format.js";
import { ListView } from "./list-view.js";
import { MapView } from "./map-view.js";
import { MARK, MarkStore } from "./marks.js";
import { withViewTransition } from "./motion.js";
import { PUSH_STATUS, PushNotifications } from "./push.js";
import { SwipeView } from "./swipe-view.js";
import { GitHubSync } from "./sync.js";
import { SyncDialog } from "./sync-dialog.js";

const VIEW = Object.freeze({ LIST: "list", SWIPE: "swipe", MAP: "map" });
const VIEW_STORAGE_KEY = "wohnung.view.v1";
const PHONE_QUERY = window.matchMedia("(max-width: 899px)");
const RELOAD_AFTER_MS = 10 * 60_000;
const TOAST_MS = 2600;
// A new version that arrives this soon after opening the app is applied right away;
// later it waits for the next start so it never interrupts browsing.
const UPDATE_RELOAD_WINDOW_MS = 10_000;

const LINK_TO_FLAT = "flat=";
const LINK_TO_NEW = "neu";

const PUSH_LABELS = {
  [PUSH_STATUS.NEEDS_INSTALL]: "Benachrichtigungen: erst App installieren",
  [PUSH_STATUS.DENIED]: "Benachrichtigungen blockiert",
  [PUSH_STATUS.OFF]: "Benachrichtigungen einschalten",
  [PUSH_STATUS.BUSY]: "Benachrichtigungen werden eingerichtet",
  [PUSH_STATUS.ON]: "Benachrichtigungen ausschalten",
};

const MARK_MESSAGES = {
  [MARK.FAVOURITE]: "Gemerkt",
  [MARK.LATER]: "Für später geparkt",
  [MARK.NOPE]: "Aussortiert",
};

class App {
  constructor() {
    this.markStore = new MarkStore();
    this.filterStore = new FilterStore();
    this.sync = new GitHubSync(this.markStore, this.filterStore);
    this.push = new PushNotifications(this.sync);
    this.flats = [];
    this.loadedAt = 0;
    this.toastTimer = null;
    this.activeSince = Date.now();
    this.serviceWorker = null;
  }

  async start() {
    this.#bindStaticControls();
    this.syncDialog = new SyncDialog({
      sync: this.sync,
      dialog: $("#sync-dialog"),
      openButton: $("#open-sync"),
      statusLabel: $("#sync-label"),
      statusDot: $("#sync-dot"),
      errorElement: $("#sync-error"),
    });
    this.markStore.addEventListener("change", (event) => this.#handleMarkChange(event));
    this.filterStore.addEventListener("change", (event) => {
      if (event.detail.local || !this.filterPanel) return;
      this.filterPanel.renderForm(this.filters);
      this.#refresh();
    });
    try {
      await this.#reload();
    } catch (error) {
      $("#updated").textContent = error.message;
      return;
    }
    this.#setView(this.#initialView());
    this.sync.pull();
    this.#registerServiceWorker();
    this.#bindPush();
    this.#openLink();
    window.addEventListener("hashchange", () => this.#openLink());
  }

  #bindPush() {
    const button = $("#toggle-push");
    this.push.addEventListener("status", ({ detail }) => {
      button.hidden = detail.status === PUSH_STATUS.UNSUPPORTED;
      button.disabled = detail.status === PUSH_STATUS.BUSY;
      button.dataset.status = detail.status;
      button.setAttribute("aria-pressed", String(detail.status === PUSH_STATUS.ON));
      button.title = PUSH_LABELS[detail.status] ?? "";
      $("#push-label").textContent = button.title;
    });
    button.addEventListener("click", () => this.#togglePush());
    this.push.refresh().catch((error) => this.#toast(`Benachrichtigungen: ${error.message}`));
  }

  async #togglePush() {
    switch (this.push.status) {
      case PUSH_STATUS.NEEDS_INSTALL:
        this.#toast("Erst über Teilen → „Zum Home-Bildschirm“ installieren, dann dort einschalten.");
        return;
      case PUSH_STATUS.DENIED:
        this.#toast("Benachrichtigungen sind in den iPhone-Einstellungen für diese App ausgeschaltet.");
        return;
      case PUSH_STATUS.ON:
        await this.#runPushAction(() => this.push.disable(), "Benachrichtigungen aus");
        return;
      default:
        if (!this.sync.isConfigured()) {
          this.#toast("Benachrichtigungen brauchen den GitHub-Sync. Bitte zuerst verbinden.");
          this.syncDialog.open();
          return;
        }
        await this.#runPushAction(() => this.push.enable(), "Benachrichtigungen an");
    }
  }

  async #runPushAction(action, successMessage) {
    try {
      const done = await action();
      if (done !== false) this.#toast(successMessage);
    } catch (error) {
      this.#toast(`Benachrichtigungen: ${error.message}`);
    }
  }

  /** Links from notifications: #flat=<listing key> opens that flat, #neu the new ones. */
  #openLink() {
    const target = decodeURIComponent(window.location.hash.slice(1));
    if (!target || !this.flats.length) return;
    history.replaceState(null, "", window.location.pathname + window.location.search);
    if (target === LINK_TO_NEW) {
      this.#setView(VIEW.LIST);
      this.#changeFilters({ ...this.filters, collection: COLLECTION.NEW });
      return;
    }
    if (!target.startsWith(LINK_TO_FLAT)) return;
    const key = target.slice(LINK_TO_FLAT.length);
    const flat = this.flats.find((candidate) => candidate.keys.includes(key));
    if (!flat) {
      this.#toast("Diese Wohnung ist nicht mehr online.");
      return;
    }
    this.#setView(VIEW.LIST);
    const collection = flat.active && this.markStore.stateOf(flat) === null ? COLLECTION.OPEN : this.filters.collection;
    this.#changeFilters({ ...this.filters, collection });
    if (!applyFilters(this.flats, this.filters, this.markStore).includes(flat)) {
      this.#toast("Diese Wohnung liegt außerhalb deiner Filter.");
      return;
    }
    requestAnimationFrame(() => this.#select(flat.id));
  }

  async #reload() {
    const data = await loadListings();
    this.loadedAt = Date.now();
    if (data.updatedAt === this.data?.updatedAt) {
      this.#showUpdated();
      return;
    }
    this.data = data;
    this.flats = data.flats;
    this.#ensureViews();
    this.#showUpdated();
    this.#refresh();
  }

  #ensureViews() {
    if (this.listView) return;
    const select = (flatId) => this.#select(flatId);
    const viewer = new GalleryViewer($("#viewer"));
    const openGallery = (listing, index) => viewer.open(listing, index);
    this.listView = new ListView($("#list"), {
      markStore: this.markStore,
      onSelect: select,
      onSwipe: (flatId, state, origin) => this.#applyMark(flatId, state, origin),
      openGallery,
    });
    this.mapView = new MapView($("#map"), {
      office: this.data.office,
      markStore: this.markStore,
      onSelect: select,
      coveredLeftPx: () => (PHONE_QUERY.matches ? 0 : $("#panel").getBoundingClientRect().right),
    });
    this.swipeView = new SwipeView($("#swipe"), {
      markStore: this.markStore,
      onMark: (flat, state) => this.markStore.mark(flat, state),
      onUndo: (flat) => this.markStore.mark(flat, null),
      openGallery,
    });
    this.filterPanel = new FilterPanel({
      collectionsElement: $("#collections"),
      formElement: $("#filter-form"),
      summaryElement: $("#filter-summary"),
      onChange: (filters) => this.#changeFilters(filters),
    });
  }

  #refresh() {
    const visible = applyFilters(this.flats, this.filters, this.markStore);
    this.filterPanel.render(this.filters, countByCollection(this.flats, this.filters, this.markStore), this.flats);
    this.listView.update(visible, this.filters);
    this.mapView.update(visible);
    this.swipeView.update(swipeQueue(this.flats, this.filters, this.markStore), this.filters);
  }

  get filters() {
    return this.filterStore.filters;
  }

  #changeFilters(filters) {
    this.filterStore.set(filters);
    this.#refresh();
  }

  #select(flatId) {
    this.listView.select(flatId);
    this.mapView.select(flatId);
  }

  #handleMarkChange(event) {
    this.#refresh();
    const { state, local } = event.detail;
    if (local && state) this.#toast(MARK_MESSAGES[state]);
  }

  #bindStaticControls() {
    for (const button of $$("[data-view]")) {
      if (button.tagName === "BUTTON") button.addEventListener("click", () => this.#setView(button.dataset.view));
    }
    $("#list").addEventListener("click", (event) => this.#handleMarkButton(event));
    $("#mark-all-seen").addEventListener("click", () => {
      this.markStore.markAllSeen(this.data.updatedAt);
      this.#toast("Alle als gesehen markiert");
    });
    document.addEventListener("keydown", (event) => this.#handleKey(event));
    document.addEventListener("visibilitychange", () => this.#reloadWhenStale());
    PHONE_QUERY.addEventListener("change", () => this.#setView(this.view));
  }

  #handleMarkButton(event) {
    const button = event.target.closest("[data-mark]");
    if (!button) return;
    const flat = this.#flatById(button.dataset.flat);
    if (!flat) return;
    const requested = button.dataset.mark || null;
    const next = requested === this.markStore.stateOf(flat) ? null : requested;
    this.#applyMark(flat.id, next, button);
  }

  async #applyMark(flatId, state, origin) {
    const flat = this.#flatById(flatId);
    if (!flat || this.markStore.stateOf(flat) === state) return;
    if (state === MARK.FAVOURITE) heartBurstOn(origin);
    await this.listView.leave(flat.id, state);
    this.markStore.mark(flat, state);
  }

  #flatById(flatId) {
    return this.flats.find((candidate) => candidate.id === flatId);
  }

  #handleKey(event) {
    const typing = event.target.closest("input, select, textarea, dialog");
    if (typing || this.view !== VIEW.SWIPE) return;
    this.swipeView.handleKey(event.key);
  }

  #initialView() {
    const stored = localStorage.getItem(VIEW_STORAGE_KEY);
    if (stored && (stored !== VIEW.MAP || PHONE_QUERY.matches)) return stored;
    return PHONE_QUERY.matches ? VIEW.SWIPE : VIEW.LIST;
  }

  #setView(view) {
    const effectiveView = view === VIEW.MAP && !PHONE_QUERY.matches ? VIEW.LIST : view;
    const changed = this.view !== effectiveView;
    this.view = effectiveView;
    if (changed) withViewTransition(() => (document.body.dataset.view = effectiveView));
    localStorage.setItem(VIEW_STORAGE_KEY, effectiveView);
    for (const button of $$("button[data-view]")) {
      const active = button.dataset.view === effectiveView;
      button.setAttribute(button.getAttribute("role") === "tab" ? "aria-selected" : "aria-current", String(active));
    }
    requestAnimationFrame(() => this.mapView?.invalidateSize());
  }

  #showUpdated() {
    const sources = Object.entries(this.data.sources)
      .map(([name, status]) => `${format.SOURCE_NAMES[name] || name} ${status.ok ? status.count : "✕"}`)
      .join(" · ");
    $("#updated").textContent = `Stand ${format.relativeTime(this.data.updatedAt)} · ${sources}`;
  }

  async #reloadWhenStale() {
    if (document.visibilityState !== "visible") return;
    this.activeSince = Date.now();
    this.serviceWorker?.update().catch((error) => this.#toast(`Update-Prüfung fehlgeschlagen: ${error.message}`));
    this.sync.pull();
    if (Date.now() - this.loadedAt < RELOAD_AFTER_MS) return;
    try {
      await this.#reload();
    } catch (error) {
      this.#toast(error.message);
    }
  }

  #toast(message) {
    const toast = $("#toast");
    toast.textContent = message;
    toast.classList.add("is-visible");
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => toast.classList.remove("is-visible"), TOAST_MS);
  }

  #registerServiceWorker() {
    if (!("serviceWorker" in navigator)) return;
    const hadController = Boolean(navigator.serviceWorker.controller);
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (hadController && Date.now() - this.activeSince < UPDATE_RELOAD_WINDOW_MS) window.location.reload();
    });
    navigator.serviceWorker
      .register("sw.js", { updateViaCache: "none" })
      .then((registration) => {
        this.serviceWorker = registration;
        return registration.update();
      })
      .catch((error) => this.#toast(`Offline-Modus nicht verfügbar: ${error.message}`));
  }
}

new App().start();
