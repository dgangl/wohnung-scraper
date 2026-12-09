export const MARK = Object.freeze({ FAVOURITE: "fav", LATER: "later", NOPE: "nope" });

const MARKS_STORAGE_KEY = "wohnung.marks.v1";
const SEEN_UNTIL_STORAGE_KEY = "wohnung.seenUntil.v1";

function readJson(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}

export function mergeMarks(local, remote) {
  const merged = { ...local };
  for (const [key, remoteMark] of Object.entries(remote || {})) {
    const localMark = merged[key];
    if (!localMark || remoteMark.at > localMark.at) merged[key] = remoteMark;
  }
  return merged;
}

export class MarkStore extends EventTarget {
  constructor() {
    super();
    this.marks = readJson(MARKS_STORAGE_KEY, {});
    this.seenUntil = localStorage.getItem(SEEN_UNTIL_STORAGE_KEY) || "";
  }

  stateOf(flat) {
    const newest = flat.keys
      .map((key) => this.marks[key])
      .filter(Boolean)
      .sort((first, second) => second.at.localeCompare(first.at))[0];
    return newest?.state ?? null;
  }

  isNew(flat) {
    return flat.active && flat.firstSeen > this.seenUntil && this.stateOf(flat) === null;
  }

  mark(flat, state) {
    const at = new Date().toISOString();
    for (const key of flat.keys) this.marks[key] = { state, at };
    this.#persist();
    this.dispatchEvent(new CustomEvent("change", { detail: { flat, state, local: true } }));
  }

  replaceAll(marks) {
    if (JSON.stringify(marks) === JSON.stringify(this.marks)) return;
    this.marks = marks;
    this.#persist();
    this.dispatchEvent(new CustomEvent("change", { detail: { local: false } }));
  }

  markAllSeen(untilIsoDate) {
    this.#storeSeenUntil(untilIsoDate);
    this.dispatchEvent(new CustomEvent("change", { detail: { local: true } }));
  }

  applyRemoteSeenUntil(untilIsoDate) {
    if (!untilIsoDate || untilIsoDate <= this.seenUntil) return;
    this.#storeSeenUntil(untilIsoDate);
    this.dispatchEvent(new CustomEvent("change", { detail: { local: false } }));
  }

  #storeSeenUntil(untilIsoDate) {
    this.seenUntil = untilIsoDate;
    localStorage.setItem(SEEN_UNTIL_STORAGE_KEY, untilIsoDate);
  }

  #persist() {
    localStorage.setItem(MARKS_STORAGE_KEY, JSON.stringify(this.marks));
  }
}
