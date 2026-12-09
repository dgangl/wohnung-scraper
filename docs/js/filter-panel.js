import { html, render } from "./dom.js";
import { COLLECTION, DEFAULT_FILTERS, FEATURES, SORTS } from "./filters.js";
import * as format from "./format.js";

const COLLECTION_LABELS = [
  [COLLECTION.OPEN, "Offen"],
  [COLLECTION.NEW, "Neu"],
  [COLLECTION.FAVOURITES, "Merkliste"],
  [COLLECTION.LATER, "Später"],
  [COLLECTION.DISMISSED, "Aussortiert"],
];

const ROOM_OPTIONS = [
  ["2", "2"],
  ["2.5", "2½"],
  ["3", "3"],
  ["unknown", "?"],
];

const RENT_RANGE = { min: 500, max: 900, step: 25 };
const DISTANCE_RANGE = { min: 1, max: 30, step: 1 };

export class FilterPanel {
  constructor({ collectionsElement, formElement, summaryElement, onChange }) {
    this.collectionsElement = collectionsElement;
    this.formElement = formElement;
    this.summaryElement = summaryElement;
    this.onChange = onChange;
    collectionsElement.addEventListener("click", (event) => this.#handleCollectionClick(event));
    formElement.addEventListener("input", () => this.#handleFormInput());
    formElement.addEventListener("click", (event) => this.#handleReset(event));
  }

  render(filters, counts) {
    this.filters = filters;
    render(this.collectionsElement, html`${COLLECTION_LABELS.map(([collection, label]) => html`
      <button type="button" data-collection="${collection}" aria-pressed="${filters.collection === collection}">
        ${label}<span class="count">${counts[collection]}</span>
      </button>`)}`);
    if (!this.formElement.childElementCount) this.#renderForm(filters);
    this.#renderSummary(filters);
  }

  #renderForm(filters) {
    render(this.formElement, html`
      <label class="range">
        <span>Warmmiete bis <output name="maxRentOut">${format.euro(filters.maxRent)}</output></span>
        <input type="range" name="maxRent" min="${RENT_RANGE.min}" max="${RENT_RANGE.max}" step="${RENT_RANGE.step}" value="${filters.maxRent}">
      </label>
      <label class="range">
        <span>Entfernung bis <output name="maxDistanceOut">${filters.maxDistanceKm} km</output></span>
        <input type="range" name="maxDistanceKm" min="${DISTANCE_RANGE.min}" max="${DISTANCE_RANGE.max}" step="${DISTANCE_RANGE.step}" value="${filters.maxDistanceKm}">
      </label>
      <fieldset class="toggle-group">
        <legend>Zimmer</legend>
        ${ROOM_OPTIONS.map(([value, label]) => html`<label class="toggle"><input type="checkbox" name="roomOptions" value="${value}" ${filters.roomOptions.includes(value) ? "checked" : ""}><span>${label}</span></label>`)}
      </fieldset>
      <fieldset class="toggle-group">
        <legend>Muss haben</legend>
        ${FEATURES.map(({ field, label }) => html`<label class="toggle"><input type="checkbox" name="requiredFeatures" value="${field}" ${filters.requiredFeatures.includes(field) ? "checked" : ""}><span>${label}</span></label>`)}
      </fieldset>
      <label class="select">
        <span>Sortieren</span>
        <select name="sort">${Object.entries(SORTS).map(([value, sort]) => html`<option value="${value}" ${filters.sort === value ? "selected" : ""}>${sort.label}</option>`)}</select>
      </label>
      <button type="button" class="button button-quiet" data-reset>Zurücksetzen</button>`);
  }

  #renderSummary(filters) {
    const parts = [`≤ ${format.euro(filters.maxRent)}`, `≤ ${filters.maxDistanceKm} km`];
    if (filters.requiredFeatures.length) parts.push(`${filters.requiredFeatures.length} Muss`);
    this.summaryElement.textContent = parts.join(" · ");
  }

  #handleCollectionClick(event) {
    const button = event.target.closest("[data-collection]");
    if (button) this.onChange({ ...this.filters, collection: button.dataset.collection });
  }

  #handleFormInput() {
    const form = new FormData(this.formElement);
    const filters = {
      ...this.filters,
      maxRent: Number(form.get("maxRent")),
      maxDistanceKm: Number(form.get("maxDistanceKm")),
      roomOptions: form.getAll("roomOptions"),
      requiredFeatures: form.getAll("requiredFeatures"),
      sort: form.get("sort"),
    };
    this.formElement.elements.maxRentOut.value = format.euro(filters.maxRent);
    this.formElement.elements.maxDistanceOut.value = `${filters.maxDistanceKm} km`;
    this.onChange(filters);
  }

  #handleReset(event) {
    if (!event.target.closest("[data-reset]")) return;
    const filters = { ...DEFAULT_FILTERS, collection: this.filters.collection };
    this.#renderForm(filters);
    this.onChange(filters);
  }
}
