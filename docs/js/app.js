import { heartBurstOn } from "./celebrate.js";
import { $, $$ } from "./dom.js";
import { loadListings } from "./data.js";
import { FilterPanel } from "./filter-panel.js";
import { GalleryViewer } from "./gallery.js";
import { FilterStore, applyFilters, countByCollection, swipeQueue } from "./filters.js";
import * as format from "./format.js";
import { ListView } from "./list-view.js";
import { MapView } from "./map-view.js";
import { MARK, MarkStore } from "./marks.js";
import { withViewTransition } from "./motion.js";
import { SwipeView } from "./swipe-view.js";
import { GitHubSync } from "./sync.js";
import { SyncDialog } from "./sync-dialog.js";

const VIEW = Object.freeze({ LIST: "list", SWIPE: "swipe", MAP: "map" });
const VIEW_STORAGE_KEY = "wohnung.view.v1";
const PHONE_QUERY = window.matchMedia("(max-width: 899px)");
const RELOAD_AFTER_MS = 10 * 60_000;
const TOAST_MS = 2600;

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
    this.flats = [];
    this.loadedAt = 0;
    this.toastTimer = null;
  }

  async start() {
    this.#bindStaticControls();
    new SyncDialog({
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
    this.filterPanel.render(this.filters, countByCollection(this.flats, this.filters, this.markStore));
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
    navigator.serviceWorker.register("sw.js").catch((error) => this.#toast(`Offline-Modus nicht verfügbar: ${error.message}`));
  }
}

new App().start();
