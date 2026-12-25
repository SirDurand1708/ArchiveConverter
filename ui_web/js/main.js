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
import { initPdfTools, clearCurrentPdfTool, handleDroppedPdfPaths, showPdfHub } from "./pdf_tools.js";
import { initSettingsListeners, loadSettingsView } from "./settings.js";
import { clearHistory, initHistoryListeners, refreshHistoryUI } from "./history.js";
import { showToast } from "./dom_utils.js";

const TOPBAR_COPY = {
  "converter-files": {
    title: "Convertir Archivos",
    badge: "ARCHIVOS",
    subtitle: "Convierte PDF, Word, Excel y PowerPoint localmente",
  },
  "converter-images": {
    title: "Convertir IMG",
    badge: "MÓDULO DE IMAGEN",
    subtitle: "Convierte imágenes, optimiza peso o quita el fondo localmente",
  },
  "pdf-tools": {
    title: "Herramientas PDF",
    badge: "MÓDULO PDF LOCAL",
    subtitle: "9 utilidades locales para manipular y proteger documentos PDF",
  },
  history: {
    title: "Historial",
    badge: "REGISTRO LOCAL",
    subtitle: "Archivos procesados en esta sesión",
  },
  settings: {
    title: "Ajustes",
    badge: "CONFIGURACIÓN",
    subtitle: "Configuración de rutas, apariencia y diagnóstico",
  },
  about: {
    title: "Acerca de",
    badge: "INFORMACIÓN DEL SISTEMA",
    subtitle: "Información de versión y arquitectura local",
  },
};

let lastErrorRetry = null;

export function openErrorModal({ code = "ERR_LOCAL_PROCESS", file = "--", engine = "DocForge Local Engine", path = "--", trace = "" } = {}, onRetry = null) {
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
  set("err-modal-time", new Date().toLocaleString());
  set("err-modal-trace", trace || "Sin traza adicional.");
  const retryBtn = document.getElementById("err-retry-btn");
  if (retryBtn) retryBtn.style.display = onRetry ? "inline-flex" : "none";
  modal.style.display = "flex";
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
    const subEl = document.getElementById("topbar-subtitle");
    const badgeEl = document.getElementById("topbar-badge");
    if (titleEl) titleEl.textContent = copy.title;
    if (subEl) subEl.textContent = copy.subtitle;
    if (badgeEl) badgeEl.textContent = copy.badge;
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
  } else if (navName === "pdf-tools") {
    showPdfHub();
  } else if (navName === "history") {
    refreshHistoryUI();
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
  initHistoryListeners();

  for (const btn of document.querySelectorAll(".nav-item[data-nav]")) {
    btn.addEventListener("click", () => switchNav(btn.dataset.nav));
  }
  document.getElementById("history-clear-btn")?.addEventListener("click", clearHistory);

  document.getElementById("conv-dest-chip")?.addEventListener("click", () => switchNav("settings"));

  const mitModal = document.getElementById("mit-modal");
  const openMitModal = () => {
    if (mitModal) mitModal.style.display = "flex";
  };
  const closeMitModal = () => {
    if (mitModal) mitModal.style.display = "none";
  };
  document.getElementById("about-mit-btn")?.addEventListener("click", openMitModal);
  document.getElementById("about-diag-btn")?.addEventListener("click", () => {
    document.getElementById("settings-export-diag-btn")?.click();
  });
  document.getElementById("mit-copy-btn")?.addEventListener("click", async () => {
    const txt = document.getElementById("mit-license-text")?.textContent || "";
    if (!txt) return;
    try {
      await navigator.clipboard.writeText(txt);
      showToast("Texto de licencia MIT copiado.", "success");
    } catch {
      showToast("No se pudo copiar al portapapeles.", "warning");
    }
  });
  document.getElementById("mit-close-x")?.addEventListener("click", closeMitModal);
  document.getElementById("mit-close-btn")?.addEventListener("click", closeMitModal);
  mitModal?.addEventListener("click", (e) => {
    if (e.target === mitModal) closeMitModal();
  });

  const errModal = document.getElementById("error-modal");
  const closeErrModal = () => {
    if (errModal) errModal.style.display = "none";
  };
  document.getElementById("err-close-x")?.addEventListener("click", closeErrModal);
  document.getElementById("err-close-btn")?.addEventListener("click", closeErrModal);
  errModal?.addEventListener("click", (e) => {
    if (e.target === errModal) closeErrModal();
  });
  document.getElementById("err-copy-btn")?.addEventListener("click", async () => {
    const txt = document.getElementById("err-modal-trace")?.textContent || "";
    try {
      await navigator.clipboard.writeText(txt);
      showToast("Diagnóstico de error copiado.", "success");
    } catch {
      showToast("No se pudo copiar.", "warning");
    }
  });
  document.getElementById("err-retry-btn")?.addEventListener("click", () => {
    closeErrModal();
    if (typeof lastErrorRetry === "function") lastErrorRetry();
  });

  const updModal = document.getElementById("update-modal");
  const closeUpdModal = () => {
    if (updModal) updModal.style.display = "none";
  };
  document.getElementById("upd-close-x")?.addEventListener("click", closeUpdModal);
  document.getElementById("upd-later-btn")?.addEventListener("click", closeUpdModal);
  updModal?.addEventListener("click", (e) => {
    if (e.target === updModal) closeUpdModal();
  });

  window.addEventListener("docforge:show-error", (e) => {
    openErrorModal(e.detail || {}, e.detail?.onRetry || null);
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
      for (const id of ["mit-modal", "error-modal", "update-modal"]) {
        const modal = document.getElementById(id);
        if (modal && modal.style.display === "flex") {
          modal.style.display = "none";
          return;
        }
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
