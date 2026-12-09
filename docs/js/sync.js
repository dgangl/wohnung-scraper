import { mergeMarks } from "./marks.js";

const SYNC_CONFIG_STORAGE_KEY = "wohnung.sync.v1";
const STATE_PATH_IN_REPO = "state/sync.json";
const STATE_VERSION = 2;
const GITHUB_API = "https://api.github.com";
const PUSH_DELAY_MS = 1500;
const MAX_PUSH_ATTEMPTS = 3;
const HTTP_NOT_FOUND = 404;
const HTTP_CONFLICT = 409;
const HTTP_UNPROCESSABLE = 422;

export const SYNC_STATUS = Object.freeze({
  OFF: "off",
  IDLE: "idle",
  BUSY: "busy",
  ERROR: "error",
});

function encodeBase64Utf8(text) {
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

function decodeBase64Utf8(base64) {
  const binary = atob(base64.replace(/\n/g, ""));
  const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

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
      const { state } = await this.#readRemote();
      this.#applyLocally(this.#merge(state));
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
      for (let attempt = 1; attempt <= MAX_PUSH_ATTEMPTS; attempt += 1) {
        const { state, sha } = await this.#readRemote();
        const merged = this.#merge(state);
        const response = await this.#writeRemote(merged, sha);
        if (response.ok) {
          this.#applyLocally(merged);
          return;
        }
        const isConflict = response.status === HTTP_CONFLICT || response.status === HTTP_UNPROCESSABLE;
        if (!isConflict || attempt === MAX_PUSH_ATTEMPTS) {
          throw new Error(`Speichern auf GitHub fehlgeschlagen (HTTP ${response.status}).`);
        }
      }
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

  #contentsUrl() {
    const { owner, repo, branch } = this.config;
    const repositoryPath = [owner, repo].map(encodeURIComponent).join("/");
    const url = new URL(`${GITHUB_API}/repos/${repositoryPath}/contents/${STATE_PATH_IN_REPO}`);
    url.searchParams.set("ref", branch);
    return url;
  }

  #headers() {
    return {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${this.config.token}`,
      "X-GitHub-Api-Version": "2022-11-28",
    };
  }

  async #readRemote() {
    const response = await fetch(this.#contentsUrl(), { headers: this.#headers(), cache: "no-store" });
    if (response.status === HTTP_NOT_FOUND) return { state: {}, sha: undefined };
    if (!response.ok) throw new Error(`GitHub-Sync: Lesen fehlgeschlagen (HTTP ${response.status}).`);
    const file = await response.json();
    return { state: JSON.parse(decodeBase64Utf8(file.content) || "{}"), sha: file.sha };
  }

  #writeRemote(state, sha) {
    const url = this.#contentsUrl();
    url.search = "";
    const body = {
      message: "Markierungen und Filter aktualisiert",
      content: encodeBase64Utf8(JSON.stringify(state, null, 1)),
      branch: this.config.branch,
      sha,
    };
    return fetch(url, { method: "PUT", headers: this.#headers(), body: JSON.stringify(body) });
  }

  #setStatus(status) {
    this.status = status;
    this.dispatchEvent(new CustomEvent("status", { detail: { status, error: this.lastError } }));
  }
}
