/** Vista de Ajustes: ruta destino predeterminada, subcarpetas por formato, tema y diagnóstico. */

import { api, state } from "./state.js";
import { showToast } from "./dom_utils.js";

export function applyTheme(theme) {
  const normalized = theme === "light" ? "light" : "dark";
  state.settings.theme = normalized;
  document.documentElement.dataset.theme = normalized;

  const sideLabel = document.getElementById("theme-label");
  if (sideLabel) {
    sideLabel.textContent = normalized === "light" ? "☀️ Modo Claro" : "🌙 Modo Oscuro";
  }
  const settingsBtn = document.getElementById("settings-theme-btn");
  if (settingsBtn) {
    settingsBtn.textContent = normalized === "light" ? "☀️ Claro (Cambiar a Oscuro)" : "🌙 Oscuro (Cambiar a Claro)";
  }
}

export async function refreshOutputPreview() {
  const bridge = api();
  if (!bridge) return;
  const preview = await bridge.get_resolved_output_preview();
  const baseEl = document.getElementById("settings-output-dir-display");
  const pdfEl = document.getElementById("preview-path-pdf");
  const pngEl = document.getElementById("preview-path-png");
  const toolsEl = document.getElementById("preview-path-pdftools");

  if (baseEl) baseEl.textContent = preview.base_dir;
  if (pdfEl) pdfEl.textContent = `Conversiones PDF: ${preview.sample_pdf}`;
  if (pngEl) pngEl.textContent = `Conversiones PNG: ${preview.sample_png}`;
  if (toolsEl) toolsEl.textContent = `Herramientas PDF: ${preview.pdf_tools}`;
}

export async function loadSettingsView() {
  const bridge = api();
  if (!bridge) return;
  const loaded = await bridge.get_settings();
  state.settings = { ...state.settings, ...loaded };
  applyTheme(state.settings.theme);

  const orgCheck = document.getElementById("settings-organize-check");
  if (orgCheck) orgCheck.checked = Boolean(state.settings.organize_by_format);

  await refreshOutputPreview();
}

export function initSettingsListeners() {
  const chooseBtn = document.getElementById("settings-choose-dir-btn");
  const resetBtn = document.getElementById("settings-reset-dir-btn");
  const orgCheck = document.getElementById("settings-organize-check");
  const themeBtn = document.getElementById("settings-theme-btn");
  const diagBtn = document.getElementById("settings-export-diag-btn");
  const updateBtn = document.getElementById("settings-check-update-btn");

  if (chooseBtn) {
    chooseBtn.addEventListener("click", async () => {
      const bridge = api();
      if (!bridge) return;
      const res = await bridge.choose_default_output_dir();
      if (res && res.status === "ok") {
        state.settings = res.settings;
        await refreshOutputPreview();
        showToast("Carpeta de destino actualizada.", "success");
      }
    });
  }

  if (resetBtn) {
    resetBtn.addEventListener("click", async () => {
      const bridge = api();
      if (!bridge) return;
      state.settings = await bridge.save_settings({ default_output_dir: null });
      await refreshOutputPreview();
      showToast("Restaurado a Documentos\\DocForge.", "info");
    });
  }

  if (orgCheck) {
    orgCheck.addEventListener("change", async () => {
      const bridge = api();
      if (!bridge) return;
      state.settings = await bridge.save_settings({ organize_by_format: orgCheck.checked });
      await refreshOutputPreview();
      showToast("Preferencia de organización guardada.", "success");
    });
  }

  if (themeBtn) {
    themeBtn.addEventListener("click", async () => {
      const next = state.settings.theme === "light" ? "dark" : "light";
      applyTheme(next);
      const bridge = api();
      if (bridge) {
        state.settings = await bridge.save_settings({ theme: next });
      }
    });
  }

  if (diagBtn) {
    diagBtn.addEventListener("click", async () => {
      const bridge = api();
      if (!bridge) return;
      const res = await bridge.export_diagnostic_report();
      if (res && res.status === "ok") {
        showToast(`Diagnóstico guardado en ${res.output_path}`, "success", 5000);
      } else {
        showToast((res && res.message) || "No se pudo exportar diagnóstico.", "error");
      }
    });
  }

  if (updateBtn) {
    updateBtn.addEventListener("click", async () => {
      const bridge = api();
      if (!bridge) return;
      const res = await bridge.check_for_updates();
      if (res && res.update_available) {
        showToast(`Nueva versión disponible: v${res.version}`, "info", 5000);
      } else {
        showToast(`Ya tienes la última versión (v${(res && res.current_version) || "1.4.0"}).`, "success");
      }
    });
  }
}
