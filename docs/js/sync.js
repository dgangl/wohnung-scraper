import { GitHubFile } from "./github-file.js";
import { mergeMarks } from "./marks.js";

const SYNC_CONFIG_STORAGE_KEY = "wohnung.sync.v1";
const STATE_PATH_IN_REPO = "state/sync.json";
const STATE_VERSION = 2;
const PUSH_DELAY_MS = 1500;

export const SYNC_STATUS = Object.freeze({
  OFF: "off",
  IDLE: "idle",
  BUSY: "busy",
  ERROR: "error",
});

export function guessRepositoryFromLocation(location = window.location) {
  const pagesHost = location.hostname.match(/^([^.]+)\.github\.io$/);
  const repository = location.pathname.split("/").filter(Boolean)[0];
  return pagesHost && repository ? { owner: pagesHost[1], repo: repository } : { owner: "", repo: "" };
}

export class GitHubSync extends EventTarget {
  constructor(markStore, filterStore) {
    super();
    this.markStore = markStore;
    this.filterStore = filterStore;
    this.config = JSON.parse(localStorage.getItem(SYNC_CONFIG_STORAGE_KEY) || "null");
    this.status = this.isConfigured() ? SYNC_STATUS.IDLE : SYNC_STATUS.OFF;
    this.lastError = "";
    this.pushTimer = null;
    for (const store of [markStore, filterStore]) {
      store.addEventListener("change", (event) => {
        if (event.detail.local) this.schedulePush();
      });
    }
  }

  /** A file in the connected repository; other features (push) store their state next to the sync state. */
  file(path = STATE_PATH_IN_REPO) {
    return new GitHubFile(this.config, path);
  }

  isConfigured() {
    return Boolean(this.config?.owner && this.config?.repo && this.config?.token);
  }

  configure({ owner, repo, branch, token }) {
    this.config = { owner: owner.trim(), repo: repo.trim(), branch: (branch || "main").trim(), token: token.trim() };
    localStorage.setItem(SYNC_CONFIG_STORAGE_KEY, JSON.stringify(this.config));
    this.#setStatus(SYNC_STATUS.IDLE);
  }

  disconnect() {
    this.config = null;
    localStorage.removeItem(SYNC_CONFIG_STORAGE_KEY);
    this.#setStatus(SYNC_STATUS.OFF);
  }

  async pull() {
    if (!this.isConfigured()) return;
    await this.#run(async () => {
      const { content } = await this.file().read();
      this.#applyLocally(this.#merge(content));
    });
  }

  schedulePush() {
    if (!this.isConfigured()) return;
    clearTimeout(this.pushTimer);
    this.pushTimer = setTimeout(() => this.push(), PUSH_DELAY_MS);
  }

  async push() {
    if (!this.isConfigured()) return;
    await this.#run(async () => {
      const merged = await this.file().update((remote) => this.#merge(remote), "Markierungen und Filter aktualisiert");
      this.#applyLocally(merged);
    });
  }

  #merge(remote) {
    const local = this.filterStore.syncedCriteria();
    const remoteFilters = remote.filters || {};
    return {
      version: STATE_VERSION,
      marks: mergeMarks(this.markStore.marks, remote.marks),
      seenUntil: [this.markStore.seenUntil, remote.seenUntil || ""].sort().at(-1),
      filters: (remoteFilters.at || "") > (local.at || "") ? remoteFilters : local,
    };
  }

  #applyLocally(state) {
    this.markStore.replaceAll(state.marks);
    this.markStore.applyRemoteSeenUntil(state.seenUntil);
    this.filterStore.applyRemote(state.filters);
  }

  async #run(task) {
    this.#setStatus(SYNC_STATUS.BUSY);
    try {
      await task();
      this.lastError = "";
      this.#setStatus(SYNC_STATUS.IDLE);
    } catch (error) {
      this.lastError = error.message;
      this.#setStatus(SYNC_STATUS.ERROR);
    }
  }

  #setStatus(status) {
    this.status = status;
    this.dispatchEvent(new CustomEvent("status", { detail: { status, error: this.lastError } }));
  }
}
