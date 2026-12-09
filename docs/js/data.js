const DATA_URL = "data/listings.json";
const SOURCE_PRIORITY = ["willhaben", "immoscout24", "immowelt", "weekend", "dibeo", "lawog", "immmo"];
const COMPLETENESS_FIELDS = ["heating_cost", "deposit", "hwb", "heating_type", "rooms", "area_m2", "image"];

export async function loadListings() {
  const response = await fetch(DATA_URL, { cache: "no-cache" });
  if (!response.ok) throw new Error(`Daten konnten nicht geladen werden (HTTP ${response.status}).`);
  const document = await response.json();
  return {
    updatedAt: document.updated_at,
    office: document.office,
    criteria: document.criteria,
    sources: document.sources || {},
    flats: groupDuplicates(document.listings || []),
  };
}

function completeness(listing) {
  const knownFields = COMPLETENESS_FIELDS.filter((field) => listing[field] != null).length;
  const exactPrice = listing.warm_rent_estimated ? 0 : 2;
  return knownFields + exactPrice;
}

function compareForPrimary(first, second) {
  if (first.active !== second.active) return first.active ? -1 : 1;
  const completenessDifference = completeness(second) - completeness(first);
  if (completenessDifference !== 0) return completenessDifference;
  return SOURCE_PRIORITY.indexOf(first.source) - SOURCE_PRIORITY.indexOf(second.source);
}

function toFlat(listings) {
  const sorted = [...listings].sort(compareForPrimary);
  const [primary, ...duplicates] = sorted;
  const firstSeen = listings.map((listing) => listing.first_seen).sort()[0];
  return {
    id: primary.key,
    keys: listings.map((listing) => listing.key),
    primary,
    duplicates,
    firstSeen,
    active: listings.some((listing) => listing.active),
  };
}

function groupDuplicates(listings) {
  const groups = new Map();
  for (const listing of listings) {
    const group = groups.get(listing.dedup_key) || [];
    group.push(listing);
    groups.set(listing.dedup_key, group);
  }
  return [...groups.values()].map(toFlat);
}
