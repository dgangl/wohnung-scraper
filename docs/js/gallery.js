import { $, html, render, safeUrl } from "./dom.js";
import { ICON } from "./listing-parts.js";

export function galleryImages(listing) {
  if (listing.images?.length) return listing.images;
  return listing.image ? [{ url: listing.image, plan: false }] : [];
}

export function firstPlanIndex(listing) {
  return galleryImages(listing).findIndex((image) => image.plan);
}

export function galleryStrip(listing, flatId, { eager = false } = {}) {
  const images = galleryImages(listing);
  if (!images.length) return html`<div class="gallery photo-missing" aria-hidden="true"></div>`;
  const hasPlan = images.some((image) => image.plan);
  return html`<div class="gallery" data-gallery="${flatId}">
    <div class="gallery-track">
      ${images.map((image, index) => html`<img class="gallery-img ${image.plan ? "is-plan" : ""}" src="${safeUrl(image.url)}" alt="${image.plan ? "Grundriss" : `Foto ${index + 1}`}"
        data-open-gallery="${flatId}" data-index="${index}" loading="${eager && index === 0 ? "eager" : "lazy"}" decoding="async" referrerpolicy="no-referrer" draggable="false">`)}
    </div>
    ${images.length > 1 ? html`<span class="gallery-count"><span data-gallery-position>1</span> / ${images.length}</span>` : ""}
    ${hasPlan ? html`<button type="button" class="gallery-plan" data-open-plan="${flatId}">${ICON.plan}Grundriss</button>` : ""}
  </div>`;
}

export function trackGalleryPosition(container) {
  container.addEventListener(
    "scroll",
    (event) => {
      const track = event.target;
      if (!track.classList?.contains("gallery-track")) return;
      const position = Math.round(track.scrollLeft / track.clientWidth) + 1;
      const label = $("[data-gallery-position]", track.parentElement);
      if (label) label.textContent = String(position);
    },
    true,
  );
}

export class GalleryViewer {
  constructor(dialog) {
    this.dialog = dialog;
    this.track = $(".viewer-track", dialog);
    this.count = $(".viewer-count", dialog);
    this.planButton = $("[data-viewer-plan]", dialog);
    dialog.addEventListener("click", (event) => this.#handleClick(event));
    dialog.addEventListener("keydown", (event) => this.#handleKey(event));
    this.track.addEventListener("scroll", () => this.#updateCount(), { passive: true });
  }

  open(listing, startIndex = 0) {
    this.images = galleryImages(listing);
    if (!this.images.length) return;
    this.planIndex = this.images.findIndex((image) => image.plan);
    render(this.track, html`${this.images.map((image, index) => html`<figure class="viewer-slide ${image.plan ? "is-plan" : ""}">
      <img src="${safeUrl(image.url)}" alt="${image.plan ? "Grundriss" : `Foto ${index + 1}`}" loading="${Math.abs(index - startIndex) < 2 ? "eager" : "lazy"}" decoding="async" referrerpolicy="no-referrer">
    </figure>`)}`);
    this.planButton.hidden = this.planIndex < 0;
    this.dialog.showModal();
    this.#goTo(startIndex, "instant");
  }

  #goTo(index, behavior = "smooth") {
    const bounded = Math.max(0, Math.min(this.images.length - 1, index));
    this.track.scrollTo({ left: bounded * this.track.clientWidth, behavior });
    this.#updateCount(bounded);
  }

  #currentIndex() {
    return Math.round(this.track.scrollLeft / this.track.clientWidth);
  }

  #updateCount(index = this.#currentIndex()) {
    const image = this.images?.[index];
    this.count.textContent = `${index + 1} / ${this.images?.length ?? 0}${image?.plan ? " · Grundriss" : ""}`;
  }

  #handleClick(event) {
    if (event.target.closest("[data-viewer-close]")) this.dialog.close();
    else if (event.target.closest("[data-viewer-plan]")) this.#goTo(this.planIndex);
    else if (event.target.closest("[data-viewer-prev]")) this.#goTo(this.#currentIndex() - 1);
    else if (event.target.closest("[data-viewer-next]")) this.#goTo(this.#currentIndex() + 1);
  }

  #handleKey(event) {
    if (event.key === "ArrowRight") this.#goTo(this.#currentIndex() + 1);
    if (event.key === "ArrowLeft") this.#goTo(this.#currentIndex() - 1);
  }
}
