/** Panel lateral de historial de sesión construido de forma segura con DOM API. */

import { api } from "./state.js";
import { clearEl, el, showToast } from "./dom_utils.js";

export function toggleHistoryDrawer(open) {
  const overlay = document.getElementById("history-overlay");
  const drawer = document.getElementById("history-drawer");
  if (!overlay || !drawer) return;

  if (open) {
    overlay.classList.add("active");
    drawer.classList.add("active");
    refreshHistoryUI();
  } else {
    overlay.classList.remove("active");
    drawer.classList.remove("active");
  }
}

export async function refreshHistoryUI() {
  const bridge = api();
  const listEl = document.getElementById("history-list");
  const badgeEl = document.getElementById("history-badge");
  if (!bridge || !listEl) return;

  const items = await bridge.get_history();
  if (badgeEl) {
    badgeEl.textContent = String(items.length);
    badgeEl.style.display = items.length > 0 ? "inline-block" : "none";
  }

  clearEl(listEl);
  if (items.length === 0) {
    listEl.appendChild(
      el("div", {
        text: "Aún no has procesado ningún archivo en esta sesión.",
        style: "text-align: center; color: var(--text-muted); padding: 30px 10px; font-size: 13px;",
      })
    );
    return;
  }

  for (const item of items) {
    const card = el("div", { className: "history-card" }, [
      el("div", { style: "display: flex; justify-content: space-between; align-items: center; gap: 8px;" }, [
        el("span", { text: item.name || "Archivo", style: "font-weight: 700; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" }),
        el("span", { text: item.timestamp || "", style: "font-size: 11px; color: var(--text-muted);" }),
      ]),
      el("div", { text: `${item.type || ""} • ${item.path || ""}`, style: "font-size: 11.5px; color: var(--text-muted); word-break: break-all;" }),
      el("div", { style: "display: flex; gap: 8px; margin-top: 4px;" }, [
        el("button", {
          type: "button",
          className: "btn-secondary",
          text: "Abrir archivo",
          onclick: async () => {
            const res = await bridge.open_file(item.path);
            if (res && res.status === "error") showToast(res.message, "error");
          },
        }),
        el("button", {
          type: "button",
          className: "btn-secondary",
          text: "Ver carpeta",
          onclick: async () => {
            const res = await bridge.open_folder(item.path);
            if (res && res.status === "error") showToast(res.message, "error");
          },
        }),
      ]),
    ]);
    listEl.appendChild(card);
  }
}

export async function clearHistory() {
  const bridge = api();
  if (!bridge) return;
  await bridge.clear_history();
  await refreshHistoryUI();
  showToast("Historial limpiado.", "info");
}
