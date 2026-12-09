import { $, html, render } from "./dom.js";
import * as format from "./format.js";
import * as parts from "./listing-parts.js";
import { COLLECTION } from "./filters.js";
import { firstPlanIndex, galleryStrip, trackGalleryPosition } from "./gallery.js";
import { MARK } from "./marks.js";
import { DURATION, animate } from "./motion.js";

// Only the first screenful decodes its photo right away; iOS kills pages that hold too many full-size images.
const EAGER_IMAGE_ROWS = 3;

const EMPTY_STATE_TEXT = {
  [COLLECTION.OPEN]: ["Nichts mehr offen", "Alle passenden Wohnungen sind schon markiert. Für mehr Treffer lockere die Filter, z. B. die Warmmiete oder die Entfernung."],
  [COLLECTION.NEW]: ["Alles gesehen", "Die Portale werden alle 15 Minuten durchsucht (6 bis 23 Uhr). Neue Wohnungen erscheinen hier."],
  [COLLECTION.FAVOURITES]: ["Noch keine Favoriten", "Merke dir Wohnungen mit dem Herz oder wische sie nach rechts."],
  [COLLECTION.LATER]: ["Nichts für später", "„Später“ parkt Wohnungen, über die du noch nachdenken willst."],
  [COLLECTION.DISMISSED]: ["Nichts aussortiert", "Was du nach links wischst oder mit ✕ markierst, kannst du hier zurückholen."],
};

const SWIPE_COMMIT_PX = 96;
const SWIPE_LOCK_PX = 10;
const STAGGERED_ROWS = 8;
const LEAVE_SHIFT_PERCENT = 115;
const LEAVE_TILT_DEG = 4;

export class ListView {
  constructor(element, { markStore, onSelect, onSwipe, openGallery }) {
    this.element = element;
    this.openGallery = openGallery;
    this.markStore = markStore;
    this.onSelect = onSelect;
    this.onSwipe = onSwipe;
    this.expandedId = null;
    this.selectedId = null;
    this.renderedKey = null;
    this.drag = null;
    this.suppressClick = false;
    element.addEventListener("click", (event) => this.#handleClick(event), true);
    element.addEventListener("pointerdown", (event) => this.#startDrag(event));
    element.addEventListener("pointermove", (event) => this.#moveDrag(event));
    element.addEventListener("pointerup", () => this.#endDrag());
    element.addEventListener("pointercancel", () => this.#resetDrag());
    trackGalleryPosition(element);
  }

  update(flats, filters) {
    this.flats = flats;
    this.filters = filters;
    const key = `${filters.collection}|${filters.sort}`;
    const entering = key !== this.renderedKey;
    this.renderedKey = key;
    if (!flats.length) {
      const [title, body] = EMPTY_STATE_TEXT[filters.collection];
      render(this.element, html`<div class="empty"><p class="empty-title">${title}</p><p>${body}</p></div>`);
      return;
    }
    render(this.element, html`<ol class="rows ${entering ? "is-entering" : ""}">${flats.map((flat, index) => this.#row(flat, index))}</ol>`);
  }

  select(flatId, { scroll } = { scroll: true }) {
    this.selectedId = flatId;
    for (const row of this.element.querySelectorAll(".row")) {
      row.classList.toggle("is-selected", row.dataset.flat === flatId);
    }
    const row = this.element.querySelector(`.row[data-flat="${CSS.escape(flatId)}"]`);
    if (row && scroll) row.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  async leave(flatId, state) {
    const slot = this.element.querySelector(`.row-slot[data-flat="${CSS.escape(flatId)}"]`);
    if (!slot) return;
    const row = $(".row", slot);
    const direction = state === MARK.FAVOURITE ? 1 : state === MARK.NOPE ? -1 : 0;
    const exit = direction
      ? `translateX(${direction * LEAVE_SHIFT_PERCENT}%) rotate(${direction * LEAVE_TILT_DEG}deg)`
      : "translateY(-8px) scale(0.92)";
    slot.classList.add("is-leaving");
    await animate(row, [{ transform: row.style.transform || "none", opacity: 1 }, { transform: exit, opacity: 0 }], DURATION.LEAVE);
    slot.style.overflow = "hidden";
    await animate(slot, [{ height: `${slot.offsetHeight}px` }, { height: "0px", paddingBottom: "0px" }], DURATION.COLLAPSE);
  }

  #row(flat, index) {
    const listing = flat.primary;
    const state = this.markStore.stateOf(flat);
    const isNew = this.markStore.isNew(flat);
    const expanded = this.expandedId === flat.id;
    return html`<li class="row-slot" data-flat="${flat.id}" style="--i: ${Math.min(index, STAGGERED_ROWS)}">
      <div class="row-reveal" aria-hidden="true">
        <span class="reveal-fav">${parts.ICON.heart}Merken</span>
        <span class="reveal-nope">Kein Interesse${parts.ICON.cross}</span>
      </div>
      <div class="row ${this.selectedId === flat.id ? "is-selected" : ""} ${flat.active ? "" : "is-offline"} ${expanded ? "is-expanded" : ""}" data-flat="${flat.id}">
        <div class="row-media">
          ${galleryStrip(listing, flat.id, { eager: index < EAGER_IMAGE_ROWS })}
          <span class="row-badges">
            ${isNew ? html`<span class="badge-new">Neu</span>` : ""}
            ${flat.active ? "" : html`<span class="badge-offline">offline</span>`}
          </span>
          <span class="price-pill">${parts.rentBlock(listing, this.filters.maxRent)}</span>
        </div>
        <button type="button" class="row-main" data-toggle="${flat.id}" aria-expanded="${expanded}">
          <span class="row-body">
            <span class="row-title">${format.rooms(listing.rooms)} · ${format.area(listing.area_m2)} · ${format.place(listing)}</span>
            ${parts.distanceLine(listing)}
            ${parts.factsLine(listing)}
            ${parts.featureHighlights(listing)}
            <span class="row-more">${expanded ? "Weniger" : "Details"}${parts.ICON.chevron}</span>
          </span>
        </button>
        <div class="row-side">
          ${parts.markButtons(flat, state)}
        </div>
        ${expanded ? this.#details(flat) : ""}
      </div>
    </li>`;
  }

  #details(flat) {
    const listing = flat.primary;
    return html`<div class="row-details">
      <p class="details-title">${listing.title}</p>
      ${parts.featureChips(listing)}
      ${parts.tags(listing)}
      ${parts.costBreakdown(listing)}
      ${listing.description ? html`<p class="description">${listing.description}</p>` : ""}
      <p class="details-foot">Gefunden ${format.relativeTime(flat.firstSeen)} · ${parts.sourceLinks(flat)}</p>
    </div>`;
  }

  #handleClick(event) {
    if (this.suppressClick) {
      this.suppressClick = false;
      event.stopPropagation();
      event.preventDefault();
      return;
    }
    if (this.#handleGalleryClick(event)) return;
    const toggle = event.target.closest("[data-toggle]");
    if (!toggle) return;
    const flatId = toggle.dataset.toggle;
    this.expandedId = this.expandedId === flatId ? null : flatId;
    this.selectedId = flatId;
    this.update(this.flats, this.filters);
    this.onSelect(flatId);
    $(`.row[data-flat="${CSS.escape(flatId)}"]`, this.element)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  #handleGalleryClick(event) {
    const planButton = event.target.closest("[data-open-plan]");
    const image = event.target.closest("[data-open-gallery]");
    const flatId = planButton?.dataset.openPlan ?? image?.dataset.openGallery;
    const flat = flatId && this.flats.find((candidate) => candidate.id === flatId);
    if (!flat) return false;
    const index = planButton ? firstPlanIndex(flat.primary) : Number(image.dataset.index);
    this.openGallery(flat.primary, index);
    this.onSelect(flat.id);
    return true;
  }

  #startDrag(event) {
    const row = event.target.closest(".row");
    if (!row || event.target.closest(".row-side, .row-details, .gallery, a") || event.button > 0) return;
    this.drag = { row, slot: row.parentElement, startX: event.clientX, startY: event.clientY, dx: 0, horizontal: false, pointerId: event.pointerId };
  }

  #moveDrag(event) {
    const drag = this.drag;
    if (!drag || event.pointerId !== drag.pointerId) return;
    const dx = event.clientX - drag.startX;
    const dy = event.clientY - drag.startY;
    if (!drag.horizontal) {
      if (Math.abs(dy) > SWIPE_LOCK_PX) {
        this.drag = null;
        return;
      }
      if (Math.abs(dx) < SWIPE_LOCK_PX) return;
      drag.horizontal = true;
      drag.row.setPointerCapture(event.pointerId);
      drag.slot.classList.add("is-swiping");
    }
    drag.dx = dx;
    drag.row.style.transform = `translateX(${dx}px) rotate(${dx / 80}deg)`;
    drag.slot.dataset.swipe = dx > 0 ? MARK.FAVOURITE : MARK.NOPE;
    drag.slot.classList.toggle("is-armed", Math.abs(dx) > SWIPE_COMMIT_PX);
  }

  #endDrag() {
    const drag = this.drag;
    this.drag = null;
    if (!drag?.horizontal) return;
    this.suppressClick = true;
    setTimeout(() => {
      this.suppressClick = false;
    });
    if (Math.abs(drag.dx) > SWIPE_COMMIT_PX) {
      this.onSwipe(drag.row.dataset.flat, drag.dx > 0 ? MARK.FAVOURITE : MARK.NOPE, drag.row);
      return;
    }
    this.#springBack(drag);
  }

  #resetDrag() {
    if (this.drag?.horizontal) this.#springBack(this.drag);
    this.drag = null;
  }

  #springBack({ row, slot }) {
    slot.classList.remove("is-armed");
    animate(row, [{ transform: row.style.transform }, { transform: "none" }], DURATION.RETURN).then(() => {
      row.getAnimations().forEach((animation) => animation.cancel());
      row.style.transform = "";
      slot.classList.remove("is-swiping");
    });
  }
}
