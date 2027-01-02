/** Punto de entrada del frontend DocForge — Grafito Mate de Oficina (ES Module). */

import { api, state } from "./state.js";
import { BRAND_SVGS } from "./svg_catalog.js";
import { clearEl, createFormatIcon, createPdfToolIcon, createSvgFromStatic, createUiIcon, showToast } from "./dom_utils.js";
import { initTooltips, hideTooltip } from "./tooltip.js";
import {
  clearConverterSelection,
  handleDroppedConverterPaths,
  initConverter,
  registerNavSwitcher,
  routeDetailsToConverter,
  setConverterMode,
  syncFooterButtons,
} from "./converter.js";
import { initPdfTools, clearCurrentPdfTool, handleDroppedPdfPaths, showPdfHub } from "./pdf_tools.js";
import { applyTheme, initSettingsListeners, loadSettingsView, refreshOutputPreview } from "./settings.js";
import { clearHistory, initHistoryListeners, refreshHistoryUI } from "./history.js";

const TOPBAR_COPY = {
  "converter-files": { title: "Convertir archivos", badge: "" },
  "converter-images": { title: "Convertir imágenes", badge: "" },
  "pdf-tools": { title: "Herramientas PDF", badge: "" },
  history: { title: "Historial", badge: "" },
  settings: { title: "Ajustes", badge: "" },
  about: { title: "Acerca de", badge: "" },
};

let lastErrorRetry = null;

function hydrateStaticIcons() {
  for (const el of document.querySelectorAll("[data-ui-icon]")) {
    const key = el.dataset.uiIcon;
    if (!key) continue;
    clearEl(el);
    el.appendChild(createUiIcon(key, el.classList.contains("is-spinning") ? "ui-svg" : "ui-svg"));
  }
  for (const el of document.querySelectorAll("[data-fmt-icon]")) {
    const key = el.dataset.fmtIcon;
    if (!key) continue;
    clearEl(el);
    el.appendChild(createFormatIcon(key, "fmt-svg-lg"));
  }
  for (const el of document.querySelectorAll("[data-pdf-icon]")) {
    const key = el.dataset.pdfIcon;
    if (!key) continue;
    clearEl(el);
    el.appendChild(createPdfToolIcon(key, "pdf-tool-svg"));
  }
  const appIconSlot = document.getElementById("about-app-icon");
  if (appIconSlot) {
    clearEl(appIconSlot);
    appIconSlot.appendChild(createSvgFromStatic(BRAND_SVGS.app_icon));
  }
}

function attachDialogBackdropFallback(dialog) {
  if (!dialog) return;
  // Respaldo para motores Chromium/WebView2 sin soporte nativo de closedby="any"
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    dialog.addEventListener("click", (e) => {
      if (e.target === dialog && dialog.open) {
        const rect = dialog.getBoundingClientRect();
        const inside =
          rect.top <= e.clientY &&
          e.clientY <= rect.top + rect.height &&
          rect.left <= e.clientX &&
          e.clientX <= rect.left + rect.width;
        if (!inside) dialog.close();
      }
    });
  }
}

function openDialog(dialog) {
  if (!dialog) return;
  if (typeof dialog.showModal === "function" && !dialog.open) {
    dialog.showModal();
  }
}

function closeDialog(dialog) {
  if (!dialog) return;
  if (typeof dialog.close === "function" && dialog.open) {
    dialog.close();
  }
}

export function openErrorModal(
  { code = "ERR_LOCAL_PROCESS", file = "--", engine = "DocForge Local Engine", path = "--", trace = "" } = {},
  onRetry = null
) {
  const modal = document.getElementById("error-modal");
  if (!modal) return;
  lastErrorRetry = onRetry;
  const set = (id, val) => {
    const node = document.getElementById(id);
    if (node) node.textContent = val;
  };
  set("err-modal-code", code);
  set("err-modal-file", file);
  set("err-modal-engine", engine);
  set("err-modal-path", path);
  set("err-modal-time", new Date().toLocaleString("es-ES"));
  set("err-modal-trace", trace || "Sin traza adicional.");
  const retryBtn = document.getElementById("err-retry-btn");
  if (retryBtn) retryBtn.style.display = onRetry ? "inline-flex" : "none";
  openDialog(modal);
}

let bootstrapped = false;

export function switchNav(navName) {
  state.activeNav = navName;
  for (const btn of document.querySelectorAll(".nav-item[data-nav]")) {
    btn.classList.toggle("active", btn.dataset.nav === navName);
  }

  const copy = TOPBAR_COPY[navName];
  if (copy) {
    const titleEl = document.getElementById("topbar-title");
    const badgeEl = document.getElementById("topbar-badge");
    if (titleEl) titleEl.textContent = copy.title;
    if (badgeEl) {
      badgeEl.textContent = copy.badge;
      badgeEl.style.display = copy.badge ? "inline-flex" : "none";
    }
  }

  const clearHistBtn = document.getElementById("history-clear-btn");
  if (clearHistBtn) {
    clearHistBtn.style.display = navName === "history" ? "inline-flex" : "none";
  }

  const isConv = navName === "converter-files" || navName === "converter-images";
  for (const tab of document.querySelectorAll(".tab-content")) {
    const active = isConv ? tab.id === "tab-converter" : tab.id === `tab-${navName}`;
    tab.classList.toggle("active", active);
  }

  if (navName === "converter-files") {
    setConverterMode("files");
  } else if (navName === "converter-images") {
    setConverterMode("images");
  } else {
    syncFooterButtons("hidden");
    if (navName === "pdf-tools") {
      showPdfHub();
    } else if (navName === "history") {
      refreshHistoryUI();
    } else if (navName === "settings") {
      loadSettingsView();
    }
  }
}

async function checkInitialFileOnce() {
  const bridge = api();
  if (!bridge) return;
  const initial = await bridge.get_initial_file();
  if (initial) {
    await routeDetailsToConverter([initial]);
  }
}

async function bootstrap() {
  if (bootstrapped) return;
  bootstrapped = true;

  hydrateStaticIcons();
  applyTheme(state.settings.theme || "dark");

  registerNavSwitcher(switchNav);
  initTooltips();
  initConverter();
  initPdfTools();
  initSettingsListeners();
  initHistoryListeners();

  for (const btn of document.querySelectorAll(".nav-item[data-nav]")) {
    btn.addEventListener("click", () => switchNav(btn.dataset.nav));
  }
  document.getElementById("history-clear-btn")?.addEventListener("click", clearHistory);

  document.getElementById("footer-change-dir-btn")?.addEventListener("click", async () => {
    const bridge = api();
    if (!bridge) {
      switchNav("settings");
      return;
    }
    const res = await bridge.choose_default_output_dir();
    if (res && res.status === "ok") {
      state.settings = res.settings;
      await refreshOutputPreview();
      showToast("Carpeta de destino actualizada.", "success");
    }
  });

  const mitModal = document.getElementById("mit-modal");
  attachDialogBackdropFallback(mitModal);
  document.getElementById("about-mit-btn")?.addEventListener("click", () => openDialog(mitModal));
  document.getElementById("about-diag-btn")?.addEventListener("click", () => {
    document.getElementById("settings-export-diag-btn")?.click();
  });
  document.getElementById("mit-copy-btn")?.addEventListener("click", async () => {
    const txt = document.getElementById("mit-license-text")?.textContent || "";
    if (!txt) return;
    try {
      await navigator.clipboard.writeText(txt);
      showToast("Licencia MIT copiada.", "success");
    } catch {
      showToast("No se pudo copiar al portapapeles.", "warning");
    }
  });
  document.getElementById("mit-close-x")?.addEventListener("click", () => closeDialog(mitModal));
  document.getElementById("mit-close-btn")?.addEventListener("click", () => closeDialog(mitModal));

  const errModal = document.getElementById("error-modal");
  attachDialogBackdropFallback(errModal);
  document.getElementById("err-close-x")?.addEventListener("click", () => closeDialog(errModal));
  document.getElementById("err-close-btn")?.addEventListener("click", () => closeDialog(errModal));
  document.getElementById("err-copy-btn")?.addEventListener("click", async () => {
    const txt = document.getElementById("err-modal-trace")?.textContent || "";
    try {
      await navigator.clipboard.writeText(txt);
      showToast("Diagnóstico copiado.", "success");
    } catch {
      showToast("No se pudo copiar.", "warning");
    }
  });
  document.getElementById("err-retry-btn")?.addEventListener("click", () => {
    closeDialog(errModal);
    if (typeof lastErrorRetry === "function") lastErrorRetry();
  });

  const updModal = document.getElementById("update-modal");
  attachDialogBackdropFallback(updModal);
  document.getElementById("upd-close-x")?.addEventListener("click", () => closeDialog(updModal));
  document.getElementById("upd-later-btn")?.addEventListener("click", () => closeDialog(updModal));

  window.addEventListener("docforge:show-error", (e) => {
    openErrorModal(e.detail || {}, e.detail?.onRetry || null);
  });

  window.addEventListener("docforge:files-dropped", async (e) => {
    const paths = (e.detail && e.detail.paths) || [];
    if (state.activeNav === "pdf-tools") {
      const allPdf = paths.length > 0 && paths.every((p) => p.toLowerCase().endsWith(".pdf"));
      if (allPdf) {
        await handleDroppedPdfPaths(paths);
        return;
      }
    }
    await handleDroppedConverterPaths(paths);
  });

  document.addEventListener("dragover", (e) => {
    e.preventDefault();
    const dz = e.target.closest(".dropzone");
    if (dz) dz.classList.add("drag-over");
  });
  document.addEventListener("dragleave", (e) => {
    const dz = e.target.closest(".dropzone");
    if (dz && (!e.relatedTarget || !dz.contains(e.relatedTarget))) {
      dz.classList.remove("drag-over");
    }
  });
  document.addEventListener("drop", (e) => {
    e.preventDefault();
    for (const dz of document.querySelectorAll(".dropzone.drag-over")) {
      dz.classList.remove("drag-over");
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      hideTooltip();
      const anyOpenDialog = document.querySelector("dialog.df-dialog[open]");
      if (anyOpenDialog) return;
      if (state.activeNav === "converter-files" || state.activeNav === "converter-images") {
        clearConverterSelection();
      } else if (state.activeNav === "pdf-tools") {
        clearCurrentPdfTool();
      }
    }
  });

  if (api()) {
    await loadSettingsView();
    await checkInitialFileOnce();
  }
}

window.addEventListener("pywebviewready", bootstrap);
window.addEventListener("DOMContentLoaded", () => {
  bootstrap();
});

window.onExternalFilesReceived = async () => {
  const bridge = api();
  if (!bridge) return;
  const files = await bridge.consume_pending_files();
  if (files && files.length > 0) {
    await handleDroppedConverterPaths(files);
  }
};
