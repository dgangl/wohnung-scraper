import { html, safeUrl } from "./dom.js";
import { FEATURES } from "./filters.js";
import * as format from "./format.js";
import { MARK } from "./marks.js";

const ICON = {
  heart: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/></svg>`,
  clock: html`<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/></svg>`,
  cross: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7l10 10M17 7L7 17"/></svg>`,
  undo: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 7L5 11l4 4"/><path d="M5 11h9a5 5 0 0 1 0 10h-2"/></svg>`,
  external: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 5h5v5M19 5l-8 8"/><path d="M18 14v5H5V6h5"/></svg>`,
  check: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`,
  pin: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-6-5.3-6-10.5a6 6 0 0 1 12 0C18 15.7 12 21 12 21z"/><circle cx="12" cy="10.5" r="2"/></svg>`,
  flame: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21a6 6 0 0 0 6-6c0-4-3-6-4-10-2 2-3 4-3 6-1-1-2-2-2-3-2 2-3 4-3 7a6 6 0 0 0 6 6z"/></svg>`,
  key: html`<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="8" cy="15" r="4"/><path d="M11 12l8-8M16 7l2 2M14 9l2 2"/></svg>`,
  plan: html`<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="1.5"/><path d="M4 12h7v8M11 4v4M15 12h5M15 12v3"/></svg>`,
  close: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>`,
  left: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>`,
  right: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>`,
  chevron: html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>`,
};

export { ICON };

const MARK_ACTIONS = [
  { state: MARK.NOPE, label: "Kein Interesse", icon: ICON.cross },
  { state: MARK.LATER, label: "Später", icon: ICON.clock },
  { state: MARK.FAVOURITE, label: "Merken", icon: ICON.heart },
];

export function featureChips(listing) {
  return html`<ul class="chips" aria-label="Ausstattung">${FEATURES.map(({ field, label }) => {
    const value = listing[field];
    if (value === true) return html`<li class="chip chip-yes">${ICON.check}${label}</li>`;
    if (value === false) return html`<li class="chip chip-no"><s>${label}</s><span class="sr-only"> nicht vorhanden</span></li>`;
    return html`<li class="chip chip-unknown">${label}<span aria-hidden="true"> ?</span><span class="sr-only"> unbekannt</span></li>`;
  })}</ul>`;
}

export function featureHighlights(listing) {
  const present = FEATURES.filter(({ field }) => listing[field] === true);
  if (!present.length) return "";
  return html`<ul class="highlights" aria-label="Ausstattung">${present.map(({ label }) => html`<li>${ICON.check}${label}</li>`)}</ul>`;
}

export function hwbBadge(listing) {
  if (listing.hwb == null && !listing.hwb_class) return html`<span class="muted">HWB –</span>`;
  const value = listing.hwb != null ? `${format.decimal(listing.hwb)}` : "";
  return html`<span class="hwb"><span class="hwb-class ${format.hwbClassName(listing.hwb_class)}">${listing.hwb_class || "?"}</span>HWB ${value}</span>`;
}

export function factsLine(listing) {
  return html`<span class="facts">
    <span class="fact">${ICON.flame}${listing.heating_type || "Heizung ?"}</span>
    ${hwbBadge(listing)}
    <span class="fact">${ICON.key}${format.upfrontCost(listing)}</span>
  </span>`;
}

export function distanceLine(listing) {
  return html`<span class="fact distance">${ICON.pin}${format.distance(listing)}${listing.coords_exact ? "" : " (ungefähr)"}</span>`;
}

export function rentBlock(listing, maxRent) {
  const withinTarget = listing.warm_rent != null && listing.warm_rent <= maxRent;
  return html`<span class="rent">
    <span class="rent-warm ${withinTarget ? "is-good" : ""}">${format.warmRent(listing)}<span class="rent-unit"> warm</span></span>
    <span class="rent-sqm">${format.euroPerSquareMeter(listing.price_per_m2)}</span>
  </span>`;
}

export function sourceLinks(flat) {
  return html`<span class="sources">${[flat.primary, ...flat.duplicates].map(
    (listing) => html`<a href="${safeUrl(listing.url)}" target="_blank" rel="noopener noreferrer">${format.SOURCE_NAMES[listing.source] || listing.source}${ICON.external}</a>`,
  )}</span>`;
}

export function markButtons(flat, currentState, variant = "compact") {
  return html`<div class="mark-actions mark-actions-${variant}" role="group" aria-label="Bewerten">
    ${MARK_ACTIONS.map(({ state, label, icon }) => {
      const pressed = currentState === state;
      return html`<button type="button" class="mark mark-${state}" data-mark="${state}" data-flat="${flat.id}"
        aria-pressed="${pressed}" title="${label}">${icon}<span class="${variant === "compact" ? "sr-only" : ""}">${label}</span></button>`;
    })}
  </div>`;
}

export function costBreakdown(listing) {
  const rows = [
    ["Miete inkl. BK", format.euro(listing.rent_without_heating)],
    [listing.warm_rent_estimated ? "Heizkosten (geschätzt)" : "Heizkosten", format.euro(listing.heating_cost)],
    ["Warmmiete", format.warmRent(listing)],
    ["Kaution", format.euro(listing.deposit)],
    ["Provision", listing.commission != null ? format.euro(listing.commission) : listing.commission_text || "unbekannt"],
    ["HWB / fGEE", format.energy(listing)],
    ["Verfügbar", listing.available || "–"],
  ];
  return html`<dl class="cost-table">${rows.map(([label, value]) => html`<div><dt>${label}</dt><dd>${value}</dd></div>`)}</dl>`;
}

export function photo(listing, className) {
  if (!listing.image) return html`<div class="${className} photo-missing" aria-hidden="true"></div>`;
  return html`<img class="${className}" src="${safeUrl(listing.image)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">`;
}

export function tags(listing) {
  if (!listing.tags?.length) return "";
  return html`<p class="tags">${listing.tags.map((tag) => html`<span class="tag">${tag}</span>`)}</p>`;
}
