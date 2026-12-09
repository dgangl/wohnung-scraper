const VAPID_PUBLIC_KEY = "BNxc6CdzWYBlKjz21DaESdtPR7UPuZoOFic2pnILciMVfMUayA9aFPN7IleonmN67QuYyOPZD7zmrQI7Sh5ku7I";
// The repository is public, so a device's subscription is stored encrypted for the scraper,
// which holds the matching private key as a GitHub secret (see scraper/notify.py).
const SUBSCRIPTION_PUBLIC_KEY =
  "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA4ZYVb4i8U+rtLbXvulf6Uo4y0uQ7J6ZKp7bV/MVml23os3Prgbz+2323iTwXIz+0oAIEnOSYWodSOhvx2MgGTPAHSHOl2odDtGBkipmikSESmR8Eg5bPjsH/67fvptOX5vCn/P1SlufVgyTTwY9Ejwy3rfAxxlZOANK/xoQNHBGISLpkm5gHhvmyVUmElufP5haRzma73PzTHPRnIwK97BjG8SW2Rzi7tMyENckujAtoR73/2Tyuut1bA3vOFKQy1Oc2vCpG1HuIkWZ9gAYWft7qRFVmuFxrMBYpD+t+5bWNjnb2FD1CG5r3/yK9YC9XywlUhvtePwc+alTR8Eoq9QIDAQAB";
const PUSH_STATE_PATH = "state/push.json";
const PUSH_STATE_VERSION = 1;
const DEVICE_STORAGE_KEY = "wohnung.push-device.v1";
const CONTENT_KEY_BITS = 256;
const IV_BYTES = 12;

export const PUSH_STATUS = Object.freeze({
  UNSUPPORTED: "unsupported",
  NEEDS_INSTALL: "needs-install",
  DENIED: "denied",
  OFF: "off",
  BUSY: "busy",
  ON: "on",
});

function bytesToBase64(buffer) {
  let binary = "";
  for (const byte of new Uint8Array(buffer)) binary += String.fromCharCode(byte);
  return btoa(binary);
}

function base64ToBytes(base64) {
  const normalized = base64.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, "=");
  return Uint8Array.from(atob(padded), (character) => character.charCodeAt(0));
}

/** Encrypts text with a fresh AES-GCM key, which is itself encrypted with RSA-OAEP for the scraper. */
export async function seal(text) {
  const contentKey = await crypto.subtle.generateKey({ name: "AES-GCM", length: CONTENT_KEY_BITS }, true, ["encrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(IV_BYTES));
  const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, contentKey, new TextEncoder().encode(text));
  const scraperKey = await crypto.subtle.importKey(
    "spki",
    base64ToBytes(SUBSCRIPTION_PUBLIC_KEY),
    { name: "RSA-OAEP", hash: "SHA-256" },
    false,
    ["encrypt"],
  );
  const sealedKey = await crypto.subtle.encrypt({ name: "RSA-OAEP" }, scraperKey, await crypto.subtle.exportKey("raw", contentKey));
  return { key: bytesToBase64(sealedKey), iv: bytesToBase64(iv), data: bytesToBase64(data) };
}

function isPushSupported() {
  return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

function isAppleMobile() {
  return /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
}

/** Push notifications for new flats: subscribes this device and registers it in the repository. */
export class PushNotifications extends EventTarget {
  constructor(sync) {
    super();
    this.sync = sync;
    this.deviceId = localStorage.getItem(DEVICE_STORAGE_KEY);
    this.status = PUSH_STATUS.UNSUPPORTED;
  }

  async refresh() {
    if (!isPushSupported()) {
      this.#setStatus(isAppleMobile() ? PUSH_STATUS.NEEDS_INSTALL : PUSH_STATUS.UNSUPPORTED);
      return;
    }
    if (Notification.permission === "denied") {
      this.#setStatus(PUSH_STATUS.DENIED);
      return;
    }
    const registration = await navigator.serviceWorker.ready;
    const subscription = await registration.pushManager.getSubscription();
    this.#setStatus(subscription && this.deviceId ? PUSH_STATUS.ON : PUSH_STATUS.OFF);
  }

  async enable() {
    // iOS only shows the permission prompt while the tap is still being handled, so ask first.
    const permission = await Notification.requestPermission();
    if (permission !== "granted") {
      this.#setStatus(permission === "denied" ? PUSH_STATUS.DENIED : PUSH_STATUS.OFF);
      return false;
    }
    this.#setStatus(PUSH_STATUS.BUSY);
    try {
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: base64ToBytes(VAPID_PUBLIC_KEY),
      });
      const deviceId = this.deviceId || crypto.randomUUID();
      const sealed = await seal(JSON.stringify(subscription.toJSON()));
      await this.#file().update(
        (state) => ({
          version: PUSH_STATE_VERSION,
          devices: { ...(state.devices || {}), [deviceId]: { at: new Date().toISOString(), sealed } },
        }),
        "Benachrichtigungen für ein Gerät eingeschaltet",
      );
      this.deviceId = deviceId;
      localStorage.setItem(DEVICE_STORAGE_KEY, deviceId);
      await registration.showNotification("Benachrichtigungen sind an", {
        body: "Du bekommst eine Nachricht, sobald eine neue passende Wohnung auftaucht.",
        icon: "icons/icon-192.png",
        tag: "push-enabled",
      });
      this.#setStatus(PUSH_STATUS.ON);
      return true;
    } catch (error) {
      await this.refresh();
      throw error;
    }
  }

  async disable() {
    this.#setStatus(PUSH_STATUS.BUSY);
    try {
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.getSubscription();
      if (subscription) await subscription.unsubscribe();
      const deviceId = this.deviceId;
      if (deviceId) {
        await this.#file().update((state) => {
          const devices = { ...(state.devices || {}) };
          delete devices[deviceId];
          return { version: PUSH_STATE_VERSION, devices };
        }, "Benachrichtigungen für ein Gerät ausgeschaltet");
      }
      this.deviceId = null;
      localStorage.removeItem(DEVICE_STORAGE_KEY);
    } finally {
      await this.refresh();
    }
  }

  #file() {
    return this.sync.file(PUSH_STATE_PATH);
  }

  #setStatus(status) {
    this.status = status;
    this.dispatchEvent(new CustomEvent("status", { detail: { status } }));
  }
}
