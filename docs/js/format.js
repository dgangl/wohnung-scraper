const euroFormatter = new Intl.NumberFormat("de-AT", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});
const euroCentFormatter = new Intl.NumberFormat("de-AT", {
  style: "currency",
  currency: "EUR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const decimalFormatter = new Intl.NumberFormat("de-AT", { maximumFractionDigits: 1 });
const relativeFormatter = new Intl.RelativeTimeFormat("de-AT", { numeric: "auto" });

const MINUTE_MS = 60_000;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;

export const SOURCE_NAMES = {
  willhaben: "willhaben",
  immoscout24: "ImmoScout24",
  immowelt: "immowelt",
  weekend: "weekend.at",
  dibeo: "dibeo.at",
  lawog: "LAWOG",
  immmo: "immmo",
};

export function euro(value) {
  return value == null ? "–" : euroFormatter.format(value);
}

export function euroPerSquareMeter(value) {
  return value == null ? "–" : `${euroCentFormatter.format(value)}/m²`;
}

export function decimal(value) {
  return value == null ? "?" : decimalFormatter.format(value);
}

export function rooms(value) {
  return value == null ? "? Zi" : `${decimalFormatter.format(value)} Zi`;
}

export function area(value) {
  return value == null ? "? m²" : `${decimalFormatter.format(value)} m²`;
}

export function warmRent(listing) {
  if (listing.warm_rent == null) return "Preis ?";
  return `${listing.warm_rent_estimated ? "~" : ""}${euro(listing.warm_rent)}`;
}

export function energy(listing) {
  if (listing.hwb == null && listing.fgee == null) return "–";
  const hwb = listing.hwb != null ? `${decimal(listing.hwb)} kWh/m²a` : "HWB –";
  return listing.fgee != null ? `${hwb} · fGEE ${decimal(listing.fgee)}` : hwb;
}

export function distance(listing) {
  if (listing.distance_km == null) return "Lage unbekannt";
  const parts = [`${decimal(listing.distance_km)} km zum Büro`];
  if (listing.bike_min != null) parts.push(`${listing.bike_min} min Rad`);
  if (listing.car_min != null) parts.push(`${listing.car_min} min Auto`);
  return parts.join(" · ");
}

export function place(listing) {
  return [listing.address, listing.city].filter(Boolean).join(", ") || listing.zip_code || "Ort unbekannt";
}

export function relativeTime(isoDate, now = Date.now()) {
  const elapsed = new Date(isoDate).getTime() - now;
  const absolute = Math.abs(elapsed);
  if (absolute < HOUR_MS) return relativeFormatter.format(Math.round(elapsed / MINUTE_MS), "minute");
  if (absolute < DAY_MS) return relativeFormatter.format(Math.round(elapsed / HOUR_MS), "hour");
  return relativeFormatter.format(Math.round(elapsed / DAY_MS), "day");
}

export function upfrontCost(listing) {
  if (listing.upfront_cost == null) return "Erstkosten ?";
  const commissionUnknown = listing.commission == null;
  return `Erstkosten ${euro(listing.upfront_cost)}${commissionUnknown ? " + Prov.?" : ""}`;
}

export function hwbClassName(hwbClass) {
  const normalized = (hwbClass || "").replace(/\+/g, "p").toLowerCase();
  return normalized ? `hwb-${normalized}` : "hwb-unknown";
}
