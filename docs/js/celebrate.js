import { prefersReducedMotion } from "./motion.js";

const HEART_COUNT = 7;
const BURST_MS = 720;
const SPREAD_PX = 70;

export function heartBurst(x, y) {
  if (prefersReducedMotion()) return;
  const burst = document.createElement("div");
  burst.className = "heart-burst";
  burst.setAttribute("aria-hidden", "true");
  burst.style.left = `${x}px`;
  burst.style.top = `${y}px`;
  for (let index = 0; index < HEART_COUNT; index += 1) {
    const angle = (index / HEART_COUNT) * Math.PI * 2 - Math.PI / 2;
    const distance = SPREAD_PX * (0.7 + Math.random() * 0.5);
    const heart = document.createElement("span");
    heart.textContent = "♥";
    heart.style.setProperty("--dx", `${Math.cos(angle) * distance}px`);
    heart.style.setProperty("--dy", `${Math.sin(angle) * distance}px`);
    heart.style.setProperty("--scale", String(0.7 + Math.random() * 0.6));
    burst.append(heart);
  }
  document.body.append(burst);
  setTimeout(() => burst.remove(), BURST_MS);
}

export function heartBurstOn(element) {
  const rect = element.getBoundingClientRect();
  heartBurst(rect.left + rect.width / 2, rect.top + rect.height / 2);
}
