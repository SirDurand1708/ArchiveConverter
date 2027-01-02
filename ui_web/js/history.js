/** Vista de historial de sesión (tabla limpia Grafito Mate con iconos SVG por formato). */

import { api } from "./state.js";
import { clearEl, createFormatIcon, createUiIcon, el, showToast } from "./dom_utils.js";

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

function guessExtension(item) {
  const name = String(item.name || item.path || "");
  const dot = name.lastIndexOf(".");
  if (dot >= 0 && dot < name.length - 1) {
    return name.slice(dot + 1).toLowerCase();
  }
  return "txt";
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
    badgeEl.style.display = items.length > 0 ? "inline" : "none";
  }

  const filtered = items.filter((item) => {
    if (!matchesFilter(item, currentFilter)) return false;
    if (!currentSearch) return true;
    const text = `${item.name || ""} ${item.type || ""} ${item.path || ""}`.toLowerCase();
    return text.includes(currentSearch);
  });

  if (countEl) {
    countEl.textContent = `${filtered.length} de ${items.length} registros`;
  }

  clearEl(listEl);
  if (filtered.length === 0) {
    listEl.appendChild(
      el("div", {
        className: "history-empty",
        text: items.length === 0
          ? "Aún no has procesado ningún archivo en esta sesión."
          : "No hay coincidencias con el filtro actual.",
      })
    );
    return;
  }

  const tbody = el("tbody");
  for (const item of filtered) {
    const ext = guessExtension(item);
    tbody.appendChild(
      el("tr", {}, [
        el("td", {
          text: item.timestamp || "--",
          className: "mono-text",
          style: "color: var(--ink-muted); white-space: nowrap;",
        }),
        el("td", {}, [el("span", { className: "mono-badge", text: item.type || "PROCESO" })]),
        el("td", {}, [
          el("div", { className: "inline-row", style: "gap: 10px;" }, [
            createFormatIcon(ext, "fmt-svg-sm", ext.toUpperCase()),
            el("div", { style: "min-width: 0;" }, [
              el("div", { text: item.name || "Archivo", style: "font-weight: 600; color: var(--ink);" }),
              el("div", {
                text: item.path || "",
                className: "mono-text",
                style: "font-size: 11px; color: var(--ink-muted); word-break: break-all;",
              }),
            ]),
          ]),
        ]),
        el("td", {}, [
          el(
            "span",
            { style: "display: inline-flex; align-items: center; gap: 5px; color: var(--success); font-weight: 500; font-size: 12px;" },
            [createUiIcon("success", "ui-svg-sm"), "OK"]
          ),
        ]),
        el("td", {}, [
          el("div", { className: "inline-row", style: "gap: 6px; flex-wrap: nowrap;" }, [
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
        el("th", { text: "ARCHIVO / RUTA" }),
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
