import { guessRepositoryFromLocation, SYNC_STATUS } from "./sync.js";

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
    this.dialog.showModal();
  }

  async #connect(event) {
    event.preventDefault();
    const fields = this.form.elements;
    this.sync.configure({
      owner: fields.owner.value,
      repo: fields.repo.value,
      branch: fields.branch.value,
      token: fields.token.value || this.sync.config?.token || "",
    });
    await this.sync.pull();
    if (this.sync.status === SYNC_STATUS.ERROR) {
      this.errorElement.textContent = `${this.sync.lastError} Prüfe Besitzer, Repo und Token-Berechtigung.`;
      return;
    }
    await this.sync.push();
    this.dialog.close();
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
