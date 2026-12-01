/** Punto de entrada único del frontend DocForge (ES Module). */

import { api, state } from "./state.js";
import { initTooltips, hideTooltip } from "./tooltip.js";
import {
  clearConverterSelection,
  handleDroppedConverterPaths,
  initConverter,
  registerNavSwitcher,
  routeDetailsToConverter,
  setConverterMode,
} from "./converter.js";
import { initPdfTools, clearCurrentPdfTool, handleDroppedPdfPaths } from "./pdf_tools.js";
import { applyTheme, initSettingsListeners, loadSettingsView } from "./settings.js";
import { clearHistory, toggleHistoryDrawer } from "./history.js";

let bootstrapped = false;

export function switchNav(navName) {
  state.activeNav = navName;
  for (const btn of document.querySelectorAll(".nav-item[data-nav]")) {
    btn.classList.toggle("active", btn.dataset.nav === navName);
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
  } else if (navName === "settings") {
    loadSettingsView();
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

  registerNavSwitcher(switchNav);
  initTooltips();
  initConverter();
  initPdfTools();
  initSettingsListeners();

  for (const btn of document.querySelectorAll(".nav-item[data-nav]")) {
    btn.addEventListener("click", () => switchNav(btn.dataset.nav));
  }
  document.getElementById("nav-history-btn").addEventListener("click", () => toggleHistoryDrawer(true));
  document.getElementById("history-close-btn").addEventListener("click", () => toggleHistoryDrawer(false));
  document.getElementById("history-overlay").addEventListener("click", () => toggleHistoryDrawer(false));
  document.getElementById("history-clear-btn").addEventListener("click", clearHistory);

  document.getElementById("sidebar-theme-btn").addEventListener("click", async () => {
    const next = state.settings.theme === "light" ? "dark" : "light";
    applyTheme(next);
    const bridge = api();
    if (bridge) {
      state.settings = await bridge.save_settings({ theme: next });
    }
  });

  // Captura de FileDrop nativo despachado por PyWebView DOMEventHandler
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
    if (dz) dz.classList.remove("drag-over");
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
      const drawer = document.getElementById("history-drawer");
      if (drawer && drawer.classList.contains("active")) {
        toggleHistoryDrawer(false);
        return;
      }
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
  if (api()) bootstrap();
});

window.onExternalFilesReceived = async () => {
  const bridge = api();
  if (!bridge) return;
  const files = await bridge.consume_pending_files();
  if (files && files.length > 0) {
    await handleDroppedConverterPaths(files);
  }
};
