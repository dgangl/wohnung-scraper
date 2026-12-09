import { escapeHtml } from "./dom.js";
import * as format from "./format.js";
import { MARK } from "./marks.js";

const TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const TILE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
const INITIAL_ZOOM = 12;
const FIT_PADDING_PX = 40;
const APPROXIMATE_RADIUS_M = 250;
const CLUSTER_RADIUS_PX = 44;
const CLUSTER_OFF_AT_ZOOM = 16;
const OFFICE_BELOW_LISTINGS = -1000;

export class MapView {
  constructor(element, { office, markStore, onSelect, coveredLeftPx }) {
    this.markStore = markStore;
    this.onSelect = onSelect;
    this.coveredLeftPx = coveredLeftPx;
    this.markers = new Map();
    this.approximateAreas = new Map();
    this.hasFitted = false;
    this.map = L.map(element, { zoomControl: false, attributionControl: true }).setView(
      [office.lat, office.lon],
      INITIAL_ZOOM,
    );
    L.control.zoom({ position: "topright" }).addTo(this.map);
    new ResizeObserver(() => this.invalidateSize()).observe(element);
    L.tileLayer(TILE_URL, { maxZoom: 19, attribution: TILE_ATTRIBUTION }).addTo(this.map);
    this.cluster = L.markerClusterGroup({
      maxClusterRadius: CLUSTER_RADIUS_PX,
      disableClusteringAtZoom: CLUSTER_OFF_AT_ZOOM,
      showCoverageOnHover: false,
      spiderfyOnMaxZoom: true,
      iconCreateFunction: (cluster) => this.#clusterIcon(cluster),
    }).addTo(this.map);
    L.marker([office.lat, office.lon], {
      icon: L.divIcon({ className: "pin-office", html: "<span>Büro</span>", iconSize: null }),
      keyboard: false,
      title: office.name,
      zIndexOffset: OFFICE_BELOW_LISTINGS,
    }).addTo(this.map);
  }

  update(flats) {
    this.cluster.clearLayers();
    this.newIds = new Set();
    for (const area of this.approximateAreas.values()) area.remove();
    this.markers.clear();
    this.approximateAreas.clear();
    this.located = flats.filter((flat) => flat.primary.lat != null && flat.primary.lon != null);
    for (const flat of this.located) this.#addMarker(flat);
    this.#fitOnce();
  }

  #fitOnce() {
    const isVisible = this.map.getContainer().clientWidth > 0;
    if (this.hasFitted || !isVisible || !this.located?.length) return;
    const bounds = L.latLngBounds(this.located.map((flat) => [flat.primary.lat, flat.primary.lon]));
    this.map.fitBounds(bounds, {
      paddingTopLeft: [this.coveredLeftPx() + FIT_PADDING_PX, FIT_PADDING_PX],
      paddingBottomRight: [FIT_PADDING_PX, FIT_PADDING_PX],
      maxZoom: 14,
    });
    this.hasFitted = true;
  }

  select(flatId) {
    this.selectedId = flatId;
    for (const [id, marker] of this.markers) {
      marker.getElement()?.classList.toggle("is-selected", id === flatId);
      marker.setZIndexOffset(id === flatId ? 1000 : 0);
    }
    const selected = this.markers.get(flatId);
    if (!selected) return;
    this.cluster.zoomToShowLayer(selected, () => {
      selected.getElement()?.classList.add("is-selected");
      this.#panIntoVisibleArea(selected.getLatLng());
    });
  }

  #panIntoVisibleArea(latLng) {
    const size = this.map.getSize();
    const coveredLeft = this.coveredLeftPx();
    const visibleCenterX = coveredLeft + (size.x - coveredLeft) / 2;
    const point = this.map.latLngToContainerPoint(latLng);
    this.map.panBy([point.x - visibleCenterX, point.y - size.y / 2], { animate: true });
  }

  invalidateSize() {
    this.map.invalidateSize();
    this.#fitOnce();
  }

  #clusterIcon(cluster) {
    const flatIds = cluster.getAllChildMarkers().map((marker) => marker.options.flatId);
    const hasNew = flatIds.some((id) => this.newIds.has(id));
    return L.divIcon({
      className: `pin-cluster${hasNew ? " is-new" : ""}`,
      html: `<span>${cluster.getChildCount()}</span>`,
      iconSize: null,
    });
  }

  #addMarker(flat) {
    const listing = flat.primary;
    const state = this.markStore.stateOf(flat);
    const classes = ["pin-price"];
    if (this.markStore.isNew(flat)) {
      classes.push("is-new");
      this.newIds.add(flat.id);
    }
    if (state === MARK.FAVOURITE) classes.push("is-fav");
    const label = `${state === MARK.FAVOURITE ? "♥ " : ""}${format.warmRent(listing)}`;
    const marker = L.marker([listing.lat, listing.lon], {
      icon: L.divIcon({ className: classes.join(" "), html: `<span>${escapeHtml(label)}</span>`, iconSize: null }),
      title: `${format.rooms(listing.rooms)}, ${format.area(listing.area_m2)}, ${format.place(listing)}`,
      riseOnHover: true,
      flatId: flat.id,
    });
    marker.on("click", () => this.onSelect(flat.id));
    marker.on("add", () => marker.getElement()?.classList.toggle("is-selected", this.selectedId === flat.id));
    this.cluster.addLayer(marker);
    this.markers.set(flat.id, marker);
    if (!listing.coords_exact) {
      const area = L.circle([listing.lat, listing.lon], {
        radius: APPROXIMATE_RADIUS_M,
        className: "approximate-area",
        interactive: false,
      }).addTo(this.map);
      this.approximateAreas.set(flat.id, area);
    }
  }
}
