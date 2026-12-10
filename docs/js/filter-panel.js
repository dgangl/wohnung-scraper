import { areaOptions } from "./area-options.js";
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

const AREA_FIELDS = ["allDistricts", "districts", "allPlaces", "places"];
const FEW_PLACES = 2;
const FEW_AREA_NAMES = 3;

function toggle(name, value, label, checked, count, disabled = false) {
  return html`<label class="toggle"><input type="checkbox" name="${name}" value="${value}" ${checked ? "checked" : ""} ${disabled ? "disabled" : ""}><span>${label}${count == null ? "" : html` <small class="toggle-count">${count}</small>`}</span></label>`;
}

function areaLabel(filters) {
  return `${filters.minAreaM2}–${filters.maxAreaM2} m²`;
}

function placeSummary(filters) {
  const { districts, places } = filters;
  if (!places.length) return districts.length ? "nur ganze Bezirke" : "Alle Orte";
  if (places.length <= FEW_PLACES) return places.join(", ");
  return `${places.length} Orte`;
}

function areaSummary(filters) {
  const { districts, places } = filters;
  const names = [...districts, ...places];
  if (names.length <= FEW_AREA_NAMES) return names.join(", ");
  return `${districts.length} Bezirke + ${places.length} Orte`;
}

const RENT_RANGE = { min: 500, max: 1100, step: 25 };
const DISTANCE_RANGE = { min: 1, max: 40, step: 1 };
const AREA_RANGE = { min: 30, max: 80, step: 1 };

export class FilterPanel {
  constructor({ collectionsElement, formElement, summaryElement, onChange }) {
    this.collectionsElement = collectionsElement;
    this.formElement = formElement;
    this.summaryElement = summaryElement;
    this.onChange = onChange;
    this.areaOptions = [];
    collectionsElement.addEventListener("click", (event) => this.#handleCollectionClick(event));
    formElement.addEventListener("input", (event) => this.#handleFormInput(event));
    formElement.addEventListener("click", (event) => this.#handleReset(event));
  }

  render(filters, counts, flats) {
    this.filters = filters;
    const options = areaOptions(flats);
    const optionsChanged = JSON.stringify(options) !== JSON.stringify(this.areaOptions);
    this.areaOptions = options;
    render(this.collectionsElement, html`${COLLECTION_LABELS.map(([collection, label]) => html`
      <button type="button" data-collection="${collection}" aria-pressed="${filters.collection === collection}">
        ${label}<span class="count">${counts[collection]}</span>
      </button>`)}`);
    if (!this.formElement.childElementCount) this.renderForm(filters);
    else if (optionsChanged) this.#renderArea(filters);
    this.#renderSummary(filters);
  }

  renderForm(filters) {
    render(this.formElement, html`
      <label class="range">
        <span>Warmmiete bis <output name="maxRentOut">${format.euro(filters.maxRent)}</output></span>
        <input type="range" name="maxRent" min="${RENT_RANGE.min}" max="${RENT_RANGE.max}" step="${RENT_RANGE.step}" value="${filters.maxRent}">
      </label>
      <fieldset class="range area-range">
        <legend>Fläche <output name="areaOut">${areaLabel(filters)}</output></legend>
        <label class="area-thumb"><span>ab</span><input type="range" name="minAreaM2" aria-label="Fläche ab" min="${AREA_RANGE.min}" max="${AREA_RANGE.max}" step="${AREA_RANGE.step}" value="${filters.minAreaM2}"></label>
        <label class="area-thumb"><span>bis</span><input type="range" name="maxAreaM2" aria-label="Fläche bis" min="${AREA_RANGE.min}" max="${AREA_RANGE.max}" step="${AREA_RANGE.step}" value="${filters.maxAreaM2}"></label>
      </fieldset>
      <label class="range">
        <span>Entfernung bis <output name="maxDistanceOut">${filters.maxDistanceKm} km</output></span>
        <input type="range" name="maxDistanceKm" min="${DISTANCE_RANGE.min}" max="${DISTANCE_RANGE.max}" step="${DISTANCE_RANGE.step}" value="${filters.maxDistanceKm}">
      </label>
      <fieldset class="toggle-group">
        <legend>Zimmer</legend>
        ${ROOM_OPTIONS.map(([value, label]) => html`<label class="toggle"><input type="checkbox" name="roomOptions" value="${value}" ${filters.roomOptions.includes(value) ? "checked" : ""}><span>${label}</span></label>`)}
      </fieldset>
      <div class="area-filter" data-area></div>
      <fieldset class="toggle-group">
        <legend>Muss haben</legend>
        ${FEATURES.map(({ field, label }) => html`<label class="toggle"><input type="checkbox" name="requiredFeatures" value="${field}" ${filters.requiredFeatures.includes(field) ? "checked" : ""}><span>${label}</span></label>`)}
      </fieldset>
      <label class="select">
        <span>Sortieren</span>
        <select name="sort">${Object.entries(SORTS).map(([value, sort]) => html`<option value="${value}" ${filters.sort === value ? "selected" : ""}>${sort.label}</option>`)}</select>
      </label>
      <button type="button" class="button button-quiet" data-reset>Zurücksetzen</button>`);
    this.#renderArea(filters);
  }

  #renderArea(filters) {
    const container = this.formElement.querySelector("[data-area]");
    const placesOpen = container.querySelector(".place-picker")?.open ?? false;
    render(container, html`
      <fieldset class="toggle-group">
        <legend>Bezirk</legend>
        ${toggle("allDistricts", "all", "Alle", !filters.districts.length)}
        ${this.areaOptions.map((option) => toggle("districts", option.district, option.district, filters.districts.includes(option.district), option.count))}
      </fieldset>
      <details class="place-picker" ${placesOpen ? "open" : ""}>
        <summary>${filters.districts.length ? "Weitere Orte" : "Ort"} <span class="place-picker-value">${placeSummary(filters)}</span></summary>
        <div class="place-picker-body">
          ${toggle("allPlaces", "all", filters.districts.length ? "Keine weiteren" : "Alle Orte", !filters.places.length)}
          ${this.areaOptions.map((option) => {
            const wholeDistrict = filters.districts.includes(option.district);
            return html`
              <fieldset class="toggle-group place-group">
                <legend>${option.district}${wholeDistrict ? html` <span class="place-group-note">ganzer Bezirk gewählt</span>` : ""}</legend>
                ${option.places.map((place) => toggle("places", place.name, place.name, wholeDistrict || filters.places.includes(place.name), place.count, wholeDistrict))}
              </fieldset>`;
          })}
        </div>
      </details>`);
  }

  #renderSummary(filters) {
    const parts = [`≤ ${format.euro(filters.maxRent)}`, `≤ ${filters.maxDistanceKm} km`, areaLabel(filters)];
    if (filters.districts.length || filters.places.length) parts.push(areaSummary(filters));
    if (filters.requiredFeatures.length) parts.push(`${filters.requiredFeatures.length} Muss`);
    this.summaryElement.textContent = parts.join(" · ");
  }

  #handleCollectionClick(event) {
    const button = event.target.closest("[data-collection]");
    if (button) this.onChange({ ...this.filters, collection: button.dataset.collection });
  }

  #handleFormInput(event) {
    const form = new FormData(this.formElement);
    const changed = event.target.name;
    const districts = changed === "allDistricts" ? [] : form.getAll("districts");
    const places = changed === "allPlaces" ? [] : [...form.getAll("places"), ...this.#placesCoveredByDistrict()];
    const filters = {
      ...this.filters,
      maxRent: Number(form.get("maxRent")),
      maxDistanceKm: Number(form.get("maxDistanceKm")),
      ...this.#areaBounds(form, changed),
      roomOptions: form.getAll("roomOptions"),
      requiredFeatures: form.getAll("requiredFeatures"),
      districts,
      places,
      sort: form.get("sort"),
    };
    if (AREA_FIELDS.includes(changed)) {
      this.#renderArea(filters);
      this.formElement.querySelector(`[name="${changed}"][value="${CSS.escape(event.target.value)}"]`)?.focus();
    }
    this.formElement.elements.maxRentOut.value = format.euro(filters.maxRent);
    this.formElement.elements.maxDistanceOut.value = `${filters.maxDistanceKm} km`;
    this.formElement.elements.areaOut.value = areaLabel(filters);
    this.onChange(filters);
  }

  // The two area sliders push each other instead of crossing.
  #areaBounds(form, changed) {
    const min = Number(form.get("minAreaM2"));
    const max = Number(form.get("maxAreaM2"));
    if (min <= max) return { minAreaM2: min, maxAreaM2: max };
    const bounds = changed === "minAreaM2" ? { minAreaM2: min, maxAreaM2: min } : { minAreaM2: max, maxAreaM2: max };
    this.formElement.elements.minAreaM2.value = bounds.minAreaM2;
    this.formElement.elements.maxAreaM2.value = bounds.maxAreaM2;
    return bounds;
  }

  // Places inside a chosen district are shown disabled, so the form leaves them out; they stay chosen.
  #placesCoveredByDistrict() {
    return this.filters.places.filter(
      (place) => this.formElement.querySelector(`[name="places"][value="${CSS.escape(place)}"]`)?.disabled,
    );
  }

  #handleReset(event) {
    if (!event.target.closest("[data-reset]")) return;
    const filters = { ...DEFAULT_FILTERS, collection: this.filters.collection };
    this.renderForm(filters);
    this.onChange(filters);
  }
}
