import { guessRepositoryFromLocation, SYNC_STATUS } from "./sync.js";

// Fine-grained tokens are "github_pat_" plus 82 characters, classic ones "ghp_" plus 36.
const TOKEN_PATTERN = /^(github_pat_[A-Za-z0-9_]{82}|ghp_[A-Za-z0-9]{36})$/;
const FINE_GRAINED_TOKEN_LENGTH = 93;

function tokenProblem(token) {
  if (TOKEN_PATTERN.test(token)) return "";
  if (!token.startsWith("github_pat_") && !token.startsWith("ghp_")) {
    return "Das ist kein GitHub-Token: er beginnt mit „github_pat_“. Bitte den Token von GitHub erneut kopieren.";
  }
  return `Der Token ist unvollständig (${token.length} statt ${FINE_GRAINED_TOKEN_LENGTH} Zeichen). Bitte erneut kopieren und einfügen.`;
}

// Matches CACHE_NAME in sw.js ("wohnung-shell-v14"), whose suffix is the app version.
const APP_CACHE_PREFIX = "wohnung-shell-";

const STATUS_LABELS = {
  [SYNC_STATUS.OFF]: "Sync aus",
  [SYNC_STATUS.IDLE]: "Synchronisiert",
  [SYNC_STATUS.BUSY]: "Synchronisiert …",
  [SYNC_STATUS.ERROR]: "Sync-Fehler",
};

export class SyncDialog {
  constructor({ sync, dialog, openButton, statusLabel, statusDot, errorElement }) {
    this.sync = sync;
    this.dialog = dialog;
    this.form = dialog.querySelector("form");
    this.statusLabel = statusLabel;
    this.statusDot = statusDot;
    this.errorElement = errorElement;
    this.isConnecting = false;
    openButton.addEventListener("click", () => this.open());
    this.form.addEventListener("submit", (event) => this.#connect(event));
    dialog.querySelector("#sync-cancel").addEventListener("click", () => dialog.close());
    dialog.querySelector("#sync-disconnect").addEventListener("click", () => this.#disconnect());
    sync.addEventListener("status", () => this.#showStatus());
    this.#showStatus();
  }

  open() {
    const fields = this.form.elements;
    const guess = guessRepositoryFromLocation();
    fields.owner.value = this.sync.config?.owner || guess.owner;
    fields.repo.value = this.sync.config?.repo || guess.repo;
    fields.branch.value = this.sync.config?.branch || "main";
    fields.token.value = "";
    fields.token.required = !this.sync.isConfigured();
    this.errorElement.textContent = this.sync.lastError;
    const repositoryDetails = this.dialog.querySelector("#sync-repository");
    repositoryDetails.open = !fields.owner.value || !fields.repo.value;
    this.dialog.querySelector("#sync-repository-summary").textContent = `${fields.owner.value}/${fields.repo.value}`;
    this.#showVersion();
    this.dialog.showModal();
  }

  async #connect(event) {
    event.preventDefault();
    if (this.isConnecting) return;
    const fields = this.form.elements;
    const enteredToken = fields.token.value.trim();
    const token = enteredToken || this.sync.config?.token || "";
    const problem = this.#formProblem(fields, enteredToken, token);
    if (problem) {
      this.#showError(problem);
      return;
    }
    this.#setConnecting(true);
    try {
      this.sync.configure({ owner: fields.owner.value, repo: fields.repo.value, branch: fields.branch.value, token });
      await this.sync.pull();
      if (this.sync.status !== SYNC_STATUS.ERROR) await this.sync.push();
      if (this.sync.status === SYNC_STATUS.ERROR) {
        this.#showError(this.sync.lastError);
        return;
      }
      this.dialog.close();
    } catch (error) {
      this.#showError(`Verbinden fehlgeschlagen: ${error.message}`);
    } finally {
      this.#setConnecting(false);
    }
  }

  #formProblem(fields, enteredToken, token) {
    if (!fields.owner.value.trim() || !fields.repo.value.trim()) {
      this.dialog.querySelector("#sync-repository").open = true;
      return "Bitte Besitzer und Repo angeben.";
    }
    if (!token) return "Bitte den Token einfügen.";
    return enteredToken ? tokenProblem(enteredToken) : "";
  }

  #showError(message) {
    this.errorElement.textContent = message;
    this.errorElement.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  #setConnecting(isConnecting) {
    this.isConnecting = isConnecting;
    const submit = this.dialog.querySelector("#sync-submit");
    submit.disabled = isConnecting;
    submit.textContent = isConnecting ? "Verbinde …" : "Verbinden";
  }

  async #showVersion() {
    const versionElement = this.dialog.querySelector("#sync-version");
    if (!("caches" in window)) return;
    const [cacheName] = (await caches.keys()).filter((name) => name.startsWith(APP_CACHE_PREFIX));
    versionElement.textContent = cacheName ? `App-Version ${cacheName.slice(APP_CACHE_PREFIX.length)}` : "";
  }

  #disconnect() {
    this.sync.disconnect();
    this.dialog.close();
  }

  #showStatus() {
    this.statusLabel.textContent = STATUS_LABELS[this.sync.status];
    this.statusDot.dataset.status = this.sync.status;
    this.statusLabel.parentElement.title = this.sync.lastError || STATUS_LABELS[this.sync.status];
  }
}
