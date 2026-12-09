const GITHUB_API = "https://api.github.com";
const MAX_WRITE_ATTEMPTS = 3;
const HTTP_UNAUTHORIZED = 401;
const HTTP_FORBIDDEN = 403;
const HTTP_NOT_FOUND = 404;
const HTTP_CONFLICT = 409;
const HTTP_UNPROCESSABLE = 422;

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

/** A JSON file in the user's GitHub repository, read and written via the Contents API. */
export class GitHubFile {
  constructor({ owner, repo, branch, token }, path) {
    this.repository = { owner, repo, branch, token };
    this.path = path;
  }

  async read() {
    const response = await fetch(this.#url({ withRef: true }), { headers: this.#headers(), cache: "no-store" });
    if (response.status === HTTP_NOT_FOUND) return { content: {}, sha: undefined };
    if (response.status === HTTP_UNAUTHORIZED) {
      throw new Error("GitHub lehnt den Token ab: ungültig, gelöscht oder nicht vollständig eingefügt.");
    }
    if (!response.ok) throw new Error(`GitHub: ${this.path} lesen fehlgeschlagen (HTTP ${response.status}).`);
    const file = await response.json();
    return { content: JSON.parse(decodeBase64Utf8(file.content) || "{}"), sha: file.sha };
  }

  /** Applies change() to the current content and writes it back, retrying when someone else wrote in between. */
  async update(change, message) {
    for (let attempt = 1; attempt <= MAX_WRITE_ATTEMPTS; attempt += 1) {
      const { content, sha } = await this.read();
      const next = change(content);
      const response = await this.#write(next, sha, message);
      if (response.ok) return next;
      const isConflict = response.status === HTTP_CONFLICT || response.status === HTTP_UNPROCESSABLE;
      if (response.status === HTTP_FORBIDDEN) {
        throw new Error("Der Token darf nicht schreiben. Er braucht für dieses Repo die Berechtigung „Contents: Read and write“.");
      }
      if (!isConflict || attempt === MAX_WRITE_ATTEMPTS) {
        throw new Error(`Speichern auf GitHub fehlgeschlagen (HTTP ${response.status}).`);
      }
    }
    throw new Error("Speichern auf GitHub fehlgeschlagen.");
  }

  #write(content, sha, message) {
    const body = {
      message,
      content: encodeBase64Utf8(JSON.stringify(content, null, 1)),
      branch: this.repository.branch,
      sha,
    };
    return fetch(this.#url({ withRef: false }), { method: "PUT", headers: this.#headers(), body: JSON.stringify(body) });
  }

  #url({ withRef }) {
    const { owner, repo, branch } = this.repository;
    const repositoryPath = [owner, repo].map(encodeURIComponent).join("/");
    const filePath = this.path.split("/").map(encodeURIComponent).join("/");
    const url = new URL(`${GITHUB_API}/repos/${repositoryPath}/contents/${filePath}`);
    if (withRef) url.searchParams.set("ref", branch);
    return url;
  }

  #headers() {
    return {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${this.repository.token}`,
      "X-GitHub-Api-Version": "2022-11-28",
    };
  }
}
