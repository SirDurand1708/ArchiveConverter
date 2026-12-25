/** Panel lateral de historial de sesión construido de forma segura con DOM API. */

import { api } from "./state.js";
import { clearEl, createThemeIcon, el, showToast } from "./dom_utils.js";

let currentFilter = "all";
let currentSearch = "";

function matchesFilter(item, filter) {
  if (filter === "all") return true;
  const hay = `${item.type || ""} ${item.name || ""} ${item.path || ""}`.toLowerCase();
  if (filter === "pdf") return hay.includes("pdf");
  if (filter === "img") {
    return /\b(png|jpg|jpeg|webp|bmp|ico|heic|tiff|imagen|fondo)\b/.test(hay);
  }
  if (filter === "docs") {
    return /\b(docx|doc|xlsx|xls|pptx|ppt|txt|archivo|documento)\b/.test(hay);
  }
  return true;
}

export async function refreshHistoryUI() {
  const bridge = api();
  const listEl = document.getElementById("history-list");
  const badgeEl = document.getElementById("history-badge");
  const countEl = document.getElementById("history-count-label");
  if (!bridge || !listEl) return;

  const items = await bridge.get_history();
  if (badgeEl) {
    badgeEl.textContent = String(items.length);
    badgeEl.style.display = items.length > 0 ? "inline-block" : "none";
  }

  const filtered = items.filter((item) => {
    if (!matchesFilter(item, currentFilter)) return false;
    if (!currentSearch) return true;
    const text = `${item.name || ""} ${item.type || ""} ${item.path || ""}`.toLowerCase();
    return text.includes(currentSearch);
  });

  if (countEl) {
    countEl.textContent = `${filtered.length} de ${items.length} registros en sesión local`;
  }

  clearEl(listEl);
  if (filtered.length === 0) {
    listEl.appendChild(
      el("div", {
        text: items.length === 0 ? "Aún no has procesado ningún archivo en esta sesión." : "No hay coincidencias con el filtro actual.",
        style: "text-align: center; color: var(--text-muted); padding: 30px 10px; font-size: 13px;",
      })
    );
    return;
  }

  const tbody = el("tbody");
  for (const item of filtered) {
    tbody.appendChild(
      el("tr", {}, [
        el("td", { text: item.timestamp || "--", style: "font-family: Consolas, monospace; font-size: 11.5px; color: var(--on-surface-variant); white-space: nowrap;" }),
        el("td", {}, [el("span", { className: "mono-badge", text: item.type || "PROCESO" })]),
        el("td", {}, [
          el("div", { text: item.name || "Archivo", style: "font-weight: 600; color: var(--on-surface);" }),
          el("div", { text: item.path || "", style: "font-size: 11px; color: var(--on-surface-variant); word-break: break-all;" }),
        ]),
        el("td", {}, [
          el("span", { style: "display: inline-flex; align-items: center; gap: 6px; color: var(--success); font-weight: 600; font-size: 11.5px;" }, [
            createThemeIcon("completado", "theme-icon-sm", "Completado"),
            "OK",
          ]),
        ]),
        el("td", {}, [
          el("div", { style: "display: flex; gap: 6px; flex-wrap: nowrap;" }, [
            el("button", {
              type: "button",
              className: "btn-secondary",
              text: "Abrir",
              onclick: async () => {
                const res = await bridge.open_file(item.path);
                if (res && res.status === "error") showToast(res.message, "error");
              },
            }),
            el("button", {
              type: "button",
              className: "btn-secondary",
              text: "Carpeta",
              onclick: async () => {
                const res = await bridge.open_folder(item.path);
                if (res && res.status === "error") showToast(res.message, "error");
              },
            }),
          ]),
        ]),
      ])
    );
  }

  const table = el("table", { className: "history-table" }, [
    el("thead", {}, [
      el("tr", {}, [
        el("th", { text: "FECHA / HORA" }),
        el("th", { text: "OPERACIÓN" }),
        el("th", { text: "RESULTADO / RUTA" }),
        el("th", { text: "ESTADO" }),
        el("th", { text: "ACCIONES" }),
      ]),
    ]),
    tbody,
  ]);
  listEl.appendChild(el("div", { className: "history-table-wrap" }, [table]));
}

export function initHistoryListeners() {
  const searchEl = document.getElementById("history-search-input");
  if (searchEl) {
    searchEl.addEventListener("input", (e) => {
      currentSearch = (e.target.value || "").trim().toLowerCase();
      refreshHistoryUI();
    });
  }
  for (const pill of document.querySelectorAll("#history-filter-pills .filter-pill")) {
    pill.addEventListener("click", () => {
      currentFilter = pill.dataset.filter || "all";
      for (const p of document.querySelectorAll("#history-filter-pills .filter-pill")) {
        p.classList.toggle("active", p === pill);
      }
      refreshHistoryUI();
    });
  }
}

export async function clearHistory() {
  const bridge = api();
  if (!bridge) return;
  await bridge.clear_history();
  await refreshHistoryUI();
  showToast("Historial limpiado.", "info");
}
