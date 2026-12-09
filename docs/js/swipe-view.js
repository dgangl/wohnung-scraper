import { heartBurstOn } from "./celebrate.js";
import { $, html, render, safeUrl } from "./dom.js";
import * as format from "./format.js";
import * as parts from "./listing-parts.js";
import { firstPlanIndex, galleryImages } from "./gallery.js";
import { MARK } from "./marks.js";
import { DURATION, EASE_OUT, animate, prefersReducedMotion } from "./motion.js";

const SWIPE_DISTANCE_PX = 110;
const MAX_ROTATION_DEG = 8;
const FLY_OUT_MS = 220;
const STAMP_FADE_DISTANCE_PX = 90;
const NEXT_CARD_REST_SCALE = 0.94;
const NEXT_CARD_REST_OFFSET_PX = 14;
const ARMED_BUTTON_GROWTH = 0.2;
const TAP_TOLERANCE_PX = 6;
const TAP_EDGE_SHARE = 0.33;

const DIRECTION_FOR_MARK = {
  [MARK.FAVOURITE]: { x: 1, y: 0 },
  [MARK.NOPE]: { x: -1, y: 0 },
  [MARK.LATER]: { x: 0, y: -1 },
};

export class SwipeView {
  constructor(element, { markStore, onMark, onUndo, openGallery }) {
    this.element = element;
    this.openGallery = openGallery;
    this.photoIndex = 0;
    this.markStore = markStore;
    this.onMark = onMark;
    this.onUndo = onUndo;
    this.queue = [];
    this.history = [];
    this.drag = null;
    this.isAnimating = false;
    element.addEventListener("click", (event) => this.#handleClick(event));
    element.addEventListener("pointerdown", (event) => this.#startDrag(event));
    element.addEventListener("pointermove", (event) => this.#moveDrag(event));
    element.addEventListener("pointerup", (event) => this.#endDrag(event));
    element.addEventListener("pointercancel", () => this.#cancelDrag());
  }

  update(queue, filters) {
    this.queue = queue;
    this.filters = filters;
    if (!this.isAnimating) this.#render();
  }

  handleKey(key) {
    const markForKey = { ArrowRight: MARK.FAVOURITE, ArrowLeft: MARK.NOPE, ArrowUp: MARK.LATER };
    if (markForKey[key]) this.decide(markForKey[key]);
    if (key === "Backspace" || key === "z") this.#undo();
  }

  decide(state) {
    const flat = this.queue[0];
    const card = $(".swipe-card.is-top", this.element);
    if (!flat || !card || this.isAnimating) return;
    this.history.push({ flat, state });
    this.isAnimating = true;
    if (state === MARK.FAVOURITE) heartBurstOn($(".swipe-photo-wrap", card));
    this.#pressButton(state);
    this.#raiseNextCard(1);
    this.#flyOut(card, DIRECTION_FOR_MARK[state]).then(() => {
      this.isAnimating = false;
      this.onMark(flat, state);
    });
  }

  #render() {
    const [current, next] = this.queue;
    if (!current) {
      render(this.element, html`<div class="swipe-empty">
        <p class="empty-title">Alles durchgesehen</p>
        <p>Der nächste Suchlauf ist um 7, 13 oder 19 Uhr. Favoriten findest du in der Merkliste.</p>
        ${this.history.length ? html`<button type="button" class="button" data-undo>Letzte Entscheidung zurücknehmen</button>` : ""}
      </div>`);
      return;
    }
    if (current.id !== this.photoFlatId) {
      this.photoFlatId = current.id;
      this.photoIndex = 0;
    }
    render(this.element, html`
      <div class="swipe-ambient" aria-hidden="true"></div>
      <p class="swipe-progress"><strong>${this.queue.length}</strong> offen <span class="swipe-hint">← nein · ↑ später · merken →</span></p>
      <div class="swipe-stack">
        ${next ? this.#card(next, "is-next") : ""}
        ${this.#card(current, "is-top")}
      </div>
      <div class="swipe-actions">
        <button type="button" class="swipe-undo" data-undo ${this.history.length ? "" : "disabled"} aria-label="Rückgängig">${parts.ICON.undo}</button>
        ${parts.markButtons(current, null, "large")}
      </div>`);
    this.#paintAmbient(current.primary.image);
    this.#showPhoto(this.photoIndex);
    this.#playReturn();
  }

  #playReturn() {
    const direction = this.returnFrom;
    this.returnFrom = null;
    const card = $(".swipe-card.is-top", this.element);
    if (!direction || !card) return;
    const from = `translate(${direction.x * window.innerWidth * 0.6}px, ${direction.y * window.innerHeight * 0.6}px) rotate(${direction.x * MAX_ROTATION_DEG * 2}deg)`;
    animate(card, [{ transform: from, opacity: 0 }, { transform: "none", opacity: 1 }], DURATION.RETURN).then(() =>
      card.getAnimations().forEach((animation) => animation.cancel()),
    );
  }

  #raiseNextCard(progress) {
    const next = $(".swipe-card.is-next", this.element);
    if (!next || prefersReducedMotion()) return;
    const scale = NEXT_CARD_REST_SCALE + (1 - NEXT_CARD_REST_SCALE) * progress;
    next.style.transform = `translateY(${NEXT_CARD_REST_OFFSET_PX * (1 - progress)}px) scale(${scale})`;
    next.style.filter = `brightness(${0.92 + 0.08 * progress})`;
  }

  #armButtons(dx, dy) {
    const pulls = {
      [MARK.FAVOURITE]: Math.max(0, dx),
      [MARK.NOPE]: Math.max(0, -dx),
      [MARK.LATER]: Math.abs(dx) < -dy ? -dy : 0,
    };
    for (const [state, distance] of Object.entries(pulls)) {
      const button = $(`.mark-actions-large [data-mark="${state}"]`, this.element);
      if (!button) continue;
      const progress = Math.min(1, distance / SWIPE_DISTANCE_PX);
      button.style.transform = progress ? `scale(${1 + ARMED_BUTTON_GROWTH * progress})` : "";
      button.classList.toggle("is-armed", progress >= 1);
    }
  }

  #pressButton(state) {
    const button = $(`.mark-actions-large [data-mark="${state}"]`, this.element);
    if (!button) return;
    button.style.transform = "";
    animate(button, [{ transform: "scale(1)" }, { transform: "scale(0.82)" }, { transform: "scale(1)" }], DURATION.LEAVE);
  }

  #paintAmbient(imageUrl) {
    const ambient = $(".swipe-ambient", this.element);
    const url = imageUrl ? safeUrl(imageUrl) : "";
    ambient.style.backgroundImage = url && url !== "#" ? `url(${JSON.stringify(url)})` : "";
  }

  #card(flat, position) {
    const listing = flat.primary;
    const isNew = this.markStore.isNew(flat);
    return html`<article class="swipe-card ${position}" data-flat="${flat.id}" aria-label="${format.rooms(listing.rooms)}, ${format.area(listing.area_m2)}, ${format.warmRent(listing)} warm">
      <div class="swipe-photo-wrap">
        ${parts.photo(listing, "swipe-photo")}
        ${this.#segments(listing)}
        <span class="swipe-stamp stamp-fav" aria-hidden="true">Merken</span>
        <span class="swipe-stamp stamp-nope" aria-hidden="true">Nein</span>
        <span class="swipe-stamp stamp-later" aria-hidden="true">Später</span>
        <span class="swipe-top">
          ${isNew ? html`<span class="badge-new">Neu</span>` : ""}
          <span class="glass-chip">${format.relativeTime(flat.firstSeen)} gefunden</span>
          ${firstPlanIndex(listing) >= 0 ? html`<button type="button" class="glass-chip chip-button" data-photo-plan>${parts.ICON.plan}Grundriss</button>` : ""}
        </span>
      </div>
      <div class="swipe-sheet">
        <button type="button" class="sheet-grabber" data-expand aria-expanded="false" aria-label="Details ein- und ausklappen"></button>
        <div class="swipe-sheet-head">
          ${parts.rentBlock(listing, this.filters.maxRent)}
          <a href="${safeUrl(listing.url)}" target="_blank" rel="noopener noreferrer" class="swipe-open" aria-label="Inserat öffnen">${parts.ICON.external}</a>
        </div>
        <p class="swipe-title">${format.rooms(listing.rooms)} · ${format.area(listing.area_m2)} · ${format.place(listing)}</p>
        <p class="sheet-summary">${parts.ICON.pin}${this.#summary(listing)}</p>
        <div class="sheet-more">
          <div class="sheet-more-inner">
            ${parts.distanceLine(listing)}
            ${parts.factsLine(listing)}
            ${parts.featureHighlights(listing)}
            <p class="details-title">${listing.title}</p>
            ${parts.featureChips(listing)}
            ${parts.tags(listing)}
            ${parts.costBreakdown(listing)}
            ${listing.description ? html`<p class="description">${listing.description}</p>` : ""}
            <p class="details-foot">${parts.sourceLinks(flat)}</p>
          </div>
        </div>
        <button type="button" class="swipe-more" data-expand aria-expanded="false"><span>Details</span>${parts.ICON.chevron}</button>
      </div>
    </article>`;
  }

  #segments(listing) {
    const count = galleryImages(listing).length;
    if (count < 2) return "";
    return html`<span class="swipe-segments" aria-hidden="true">${Array.from({ length: count }, () => html`<span></span>`)}</span>`;
  }

  #showPhoto(index) {
    const listing = this.queue[0]?.primary;
    const card = $(".swipe-card.is-top", this.element);
    const images = listing ? galleryImages(listing) : [];
    if (!card || !images.length) return;
    this.photoIndex = Math.max(0, Math.min(images.length - 1, index));
    const photo = $(".swipe-photo", card);
    if (photo) photo.src = safeUrl(images[this.photoIndex].url);
    card.classList.toggle("shows-plan", Boolean(images[this.photoIndex].plan));
    card.querySelectorAll(".swipe-segments span").forEach((segment, position) => {
      segment.classList.toggle("is-seen", position < this.photoIndex);
      segment.classList.toggle("is-active", position === this.photoIndex);
    });
    const upcoming = images[this.photoIndex + 1];
    if (upcoming) new Image().src = safeUrl(upcoming.url);
  }

  #tapPhoto(card, clientX) {
    const bounds = card.getBoundingClientRect();
    const share = (clientX - bounds.left) / bounds.width;
    if (share < TAP_EDGE_SHARE) this.#showPhoto(this.photoIndex - 1);
    else if (share > 1 - TAP_EDGE_SHARE) this.#showPhoto(this.photoIndex + 1);
    else this.openGallery(this.queue[0].primary, this.photoIndex);
  }

  #summary(listing) {
    const distance = listing.distance_km == null ? "Lage unbekannt" : `${format.decimal(listing.distance_km)} km zum Büro`;
    return `${distance} · ${format.upfrontCost(listing)}`;
  }

  #toggleDetails(button) {
    const card = button.closest(".swipe-card");
    const expanded = card.classList.toggle("is-expanded");
    for (const toggle of card.querySelectorAll("[data-expand]")) toggle.setAttribute("aria-expanded", String(expanded));
    $(".swipe-more span", card).textContent = expanded ? "Weniger" : "Details";
    if (!expanded) $(".swipe-sheet", card).scrollTop = 0;
  }

  #handleClick(event) {
    if (event.target.closest("[data-photo-plan]")) {
      this.#showPhoto(firstPlanIndex(this.queue[0].primary));
      return;
    }
    const expandButton = event.target.closest("[data-expand]");
    if (expandButton) {
      this.#toggleDetails(expandButton);
      return;
    }
    if (event.target.closest("[data-undo]")) {
      this.#undo();
      return;
    }
    const button = event.target.closest("[data-mark]");
    if (button && button.dataset.mark) {
      event.stopPropagation();
      this.decide(button.dataset.mark);
    }
  }

  #undo() {
    const entry = this.history.pop();
    if (!entry) return;
    this.returnFrom = DIRECTION_FOR_MARK[entry.state];
    this.onUndo(entry.flat);
  }

  #startDrag(event) {
    const card = event.target.closest(".swipe-card.is-top");
    const insideOpenDetails = event.target.closest(".is-expanded .swipe-sheet");
    if (!card || insideOpenDetails || event.target.closest("a, button") || this.isAnimating) return;
    card.setPointerCapture(event.pointerId);
    const onSheet = Boolean(event.target.closest(".swipe-sheet"));
    this.drag = { card, startX: event.clientX, startY: event.clientY, dx: 0, dy: 0, onSheet };
    card.classList.add("is-dragging");
  }

  #moveDrag(event) {
    if (!this.drag) return;
    const dx = event.clientX - this.drag.startX;
    const dy = Math.min(0, event.clientY - this.drag.startY);
    this.drag.dx = dx;
    this.drag.dy = dy;
    const rotation = prefersReducedMotion() ? 0 : Math.max(-1, Math.min(1, dx / 300)) * MAX_ROTATION_DEG;
    this.drag.card.style.transform = `translate(${dx}px, ${dy}px) rotate(${rotation}deg)`;
    this.#showStamp(this.drag.card, dx, dy);
    this.#raiseNextCard(Math.min(1, Math.max(Math.abs(dx), -dy) / SWIPE_DISTANCE_PX));
    this.#armButtons(dx, dy);
  }

  #endDrag() {
    if (!this.drag) return;
    const { card, dx, dy, startX, onSheet } = this.drag;
    this.drag = null;
    card.classList.remove("is-dragging");
    if (Math.abs(dx) < TAP_TOLERANCE_PX && Math.abs(dy) < TAP_TOLERANCE_PX) {
      this.#settle(card);
      if (!onSheet) this.#tapPhoto(card, startX);
      return;
    }
    const decision = this.#decisionFor(dx, dy);
    if (decision) {
      this.decide(decision);
      return;
    }
    this.#settle(card);
  }

  #settle(card) {
    card.style.transform = "";
    this.#showStamp(card, 0, 0);
    this.#raiseNextCard(0);
    this.#armButtons(0, 0);
  }

  #cancelDrag() {
    if (!this.drag) return;
    this.drag.card.classList.remove("is-dragging");
    this.#settle(this.drag.card);
    this.drag = null;
  }

  #decisionFor(dx, dy) {
    if (-dy > SWIPE_DISTANCE_PX && -dy > Math.abs(dx)) return MARK.LATER;
    if (dx > SWIPE_DISTANCE_PX) return MARK.FAVOURITE;
    if (dx < -SWIPE_DISTANCE_PX) return MARK.NOPE;
    return null;
  }

  #showStamp(card, dx, dy) {
    const opacity = (distance) => Math.max(0, Math.min(1, distance / STAMP_FADE_DISTANCE_PX));
    $(".stamp-fav", card).style.opacity = opacity(dx);
    $(".stamp-nope", card).style.opacity = opacity(-dx);
    $(".stamp-later", card).style.opacity = Math.abs(dx) < -dy ? opacity(-dy) : 0;
  }

  #flyOut(card, direction) {
    if (prefersReducedMotion()) {
      card.style.transition = `opacity ${FLY_OUT_MS}ms linear`;
      card.style.opacity = "0";
    } else {
      const distanceX = direction.x * window.innerWidth;
      const distanceY = direction.y * window.innerHeight;
      card.style.transition = `transform ${FLY_OUT_MS}ms ${EASE_OUT}, opacity ${FLY_OUT_MS}ms linear`;
      card.style.transform = `translate(${distanceX}px, ${distanceY}px) rotate(${direction.x * MAX_ROTATION_DEG * 2}deg)`;
      card.style.opacity = "0";
    }
    return new Promise((resolve) => setTimeout(resolve, FLY_OUT_MS));
  }
}
