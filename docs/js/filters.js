import { OTHER_DISTRICT } from "./area-options.js";
import { MARK } from "./marks.js";

const FILTER_STORAGE_KEY = "wohnung.filters.v1";
const FILTER_UPDATED_STORAGE_KEY = "wohnung.filtersUpdatedAt.v1";
const SYNCED_FILTER_FIELDS = ["maxRent", "maxDistanceKm", "minAreaM2", "maxAreaM2", "roomOptions", "requiredFeatures", "districts", "places", "sort"];

export const COLLECTION = Object.freeze({
  OPEN: "open",
  NEW: "new",
  FAVOURITES: "fav",
  LATER: "later",
  DISMISSED: "nope",
});

export const FEATURES = [
  { field: "has_kitchen", label: "Einbauküche" },
  { field: "has_storage", label: "Abstellraum" },
  { field: "has_parking", label: "Parkplatz" },
  { field: "has_ev_charging", label: "E-Laden" },
  { field: "has_outdoor", label: "Balkon/Garten" },
];

export const SORTS = {
  newest: { label: "Neueste zuerst", compare: (a, b) => b.firstSeen.localeCompare(a.firstSeen) },
  rent: { label: "Warmmiete", compare: byNumber((flat) => flat.primary.warm_rent) },
  pricePerSquareMeter: { label: "€/m²", compare: byNumber((flat) => flat.primary.price_per_m2) },
  distance: { label: "Entfernung zum Büro", compare: byNumber((flat) => flat.primary.distance_km) },
  upfront: { label: "Erstkosten", compare: byNumber((flat) => flat.primary.upfront_cost) },
};

export const DEFAULT_FILTERS = Object.freeze({
  collection: COLLECTION.OPEN,
  maxRent: 800,
  maxDistanceKm: 25,
  minAreaM2: 30,
  maxAreaM2: 65,
  roomOptions: ["2", "2.5", "3", "unknown"],
  requiredFeatures: [],
  // Empty means every district and every place.
  districts: [],
  places: [],
  sort: "newest",
});

function byNumber(select) {
  return (first, second) => (select(first) ?? Infinity) - (select(second) ?? Infinity);
}

export function loadFilters() {
  try {
    return { ...DEFAULT_FILTERS, ...JSON.parse(localStorage.getItem(FILTER_STORAGE_KEY) || "{}") };
  } catch {
    return { ...DEFAULT_FILTERS };
  }
}

export function saveFilters(filters) {
  localStorage.setItem(FILTER_STORAGE_KEY, JSON.stringify(filters));
}

function pickSyncedCriteria(filters) {
  return Object.fromEntries(SYNCED_FILTER_FIELDS.filter((field) => field in filters).map((field) => [field, filters[field]]));
}

export class FilterStore extends EventTarget {
  constructor() {
    super();
    this.filters = loadFilters();
    this.updatedAt = localStorage.getItem(FILTER_UPDATED_STORAGE_KEY) || "";
  }

  set(filters) {
    const criteriaChanged = JSON.stringify(pickSyncedCriteria(filters)) !== JSON.stringify(pickSyncedCriteria(this.filters));
    this.filters = filters;
    saveFilters(filters);
    if (!criteriaChanged) return;
    this.#touch(new Date().toISOString());
    this.dispatchEvent(new CustomEvent("change", { detail: { local: true } }));
  }

  syncedCriteria() {
    return { values: pickSyncedCriteria(this.filters), at: this.updatedAt };
  }

  applyRemote(remote) {
    if (!remote?.at || remote.at <= this.updatedAt) return;
    this.filters = { ...this.filters, ...pickSyncedCriteria(remote.values || {}) };
    saveFilters(this.filters);
    this.#touch(remote.at);
    this.dispatchEvent(new CustomEvent("change", { detail: { local: false } }));
  }

  #touch(at) {
    this.updatedAt = at;
    localStorage.setItem(FILTER_UPDATED_STORAGE_KEY, at);
  }
}

function roomOptionOf(rooms) {
  if (rooms == null) return "unknown";
  return String(rooms);
}

function inCollection(flat, collection, markStore) {
  const state = markStore.stateOf(flat);
  switch (collection) {
    case COLLECTION.NEW:
      return markStore.isNew(flat);
    case COLLECTION.FAVOURITES:
      return state === MARK.FAVOURITE;
    case COLLECTION.LATER:
      return state === MARK.LATER;
    case COLLECTION.DISMISSED:
      return state === MARK.NOPE;
    default:
      return flat.active && state === null;
  }
}

// Chosen districts and single places add up; nothing chosen means everywhere.
function inChosenArea(listing, filters) {
  if (!filters.districts.length && !filters.places.length) return true;
  return filters.districts.includes(listing.district || OTHER_DISTRICT) || filters.places.includes(listing.place);
}

function matchesCriteria(flat, filters) {
  const listing = flat.primary;
  if (listing.warm_rent != null && listing.warm_rent > filters.maxRent) return false;
  if (listing.distance_km != null && listing.distance_km > filters.maxDistanceKm) return false;
  if (listing.area_m2 != null && (listing.area_m2 < filters.minAreaM2 || listing.area_m2 > filters.maxAreaM2)) return false;
  if (!filters.roomOptions.includes(roomOptionOf(listing.rooms))) return false;
  if (!inChosenArea(listing, filters)) return false;
  return filters.requiredFeatures.every((field) => listing[field] === true);
}

export function applyFilters(flats, filters, markStore) {
  const keepsMarkedRegardless = filters.collection !== COLLECTION.OPEN && filters.collection !== COLLECTION.NEW;
  return flats
    .filter((flat) => inCollection(flat, filters.collection, markStore))
    .filter((flat) => keepsMarkedRegardless || matchesCriteria(flat, filters))
    .sort(SORTS[filters.sort]?.compare ?? SORTS.newest.compare);
}

export function swipeQueue(flats, filters, markStore) {
  return flats
    .filter((flat) => flat.active && markStore.stateOf(flat) === null)
    .filter((flat) => matchesCriteria(flat, filters))
    .sort(SORTS.newest.compare);
}

export function countByCollection(flats, filters, markStore) {
  const counts = {};
  for (const collection of Object.values(COLLECTION)) {
    counts[collection] = applyFilters(flats, { ...filters, collection }, markStore).length;
  }
  return counts;
}
