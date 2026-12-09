export const EASE_OUT = "cubic-bezier(0.16, 1, 0.3, 1)";
export const DURATION = Object.freeze({ PRESS: 180, LEAVE: 240, COLLAPSE: 200, RETURN: 300 });

export const prefersReducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function animate(element, keyframes, duration) {
  if (prefersReducedMotion()) return Promise.resolve();
  return element.animate(keyframes, { duration, easing: EASE_OUT, fill: "forwards" }).finished;
}

export function withViewTransition(update) {
  if (!document.startViewTransition || prefersReducedMotion() || document.visibilityState !== "visible") {
    update();
    return;
  }
  // A skipped transition still applies the update; only the cross-fade is dropped.
  document.startViewTransition(update).ready.catch(() => undefined);
}
