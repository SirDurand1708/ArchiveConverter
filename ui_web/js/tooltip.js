/** Controlador global de tooltips: 400ms inicial, 0-50ms en grupo caliente y soporte :focus-visible. */

const INITIAL_DELAY_MS = 400;
const WARM_DELAY_MS = 40;
const WARM_GRACE_MS = 300;

let tooltipEl = null;
let showTimer = null;
let warmUntil = 0;
let activeTarget = null;

function ensureTooltipEl() {
  if (!tooltipEl) {
    tooltipEl = document.createElement("div");
    tooltipEl.id = "df-tooltip";
    tooltipEl.className = "df-tooltip";
    tooltipEl.setAttribute("role", "tooltip");
    document.body.appendChild(tooltipEl);
  }
  return tooltipEl;
}

function positionTooltip(target) {
  const tip = ensureTooltipEl();
  const rect = target.getBoundingClientRect();
  const tipRect = tip.getBoundingClientRect();
  let top = rect.top - tipRect.height - 8;
  if (top < 8) {
    top = rect.bottom + 8;
  }
  let left = rect.left + rect.width / 2 - tipRect.width / 2;
  left = Math.max(8, Math.min(left, window.innerWidth - tipRect.width - 8));
  tip.style.top = `${Math.round(top)}px`;
  tip.style.left = `${Math.round(left)}px`;
}

export function hideTooltip() {
  clearTimeout(showTimer);
  showTimer = null;
  if (tooltipEl) {
    tooltipEl.classList.remove("visible");
  }
  if (activeTarget) {
    warmUntil = Date.now() + WARM_GRACE_MS;
    activeTarget = null;
  }
}

function scheduleTooltip(target, immediate = false) {
  const text = target.dataset.tooltip || target.getAttribute("aria-label");
  if (!text) return;

  clearTimeout(showTimer);
  activeTarget = target;
  const isWarm = immediate || Date.now() < warmUntil;
  const delay = isWarm ? WARM_DELAY_MS : INITIAL_DELAY_MS;

  showTimer = setTimeout(() => {
    const tip = ensureTooltipEl();
    tip.textContent = text;
    tip.classList.add("visible");
    positionTooltip(target);
  }, delay);
}

export function initTooltips() {
  document.addEventListener("mouseover", (e) => {
    const target = e.target.closest("[data-tooltip]");
    if (!target || target === activeTarget) return;
    scheduleTooltip(target, false);
  });

  document.addEventListener("mouseout", (e) => {
    const target = e.target.closest("[data-tooltip]");
    if (target && !target.contains(e.relatedTarget)) {
      hideTooltip();
    }
  });

  document.addEventListener("focusin", (e) => {
    const target = e.target.closest("[data-tooltip]");
    if (target && target.matches(":focus-visible")) {
      scheduleTooltip(target, true);
    }
  });

  document.addEventListener("focusout", () => hideTooltip());
  document.addEventListener("mousedown", () => hideTooltip());
  document.addEventListener("scroll", hideTooltip, { capture: true, passive: true });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") hideTooltip();
  });
}
