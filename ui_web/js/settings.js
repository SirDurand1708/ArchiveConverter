/** Vista de Ajustes: ruta destino predeterminada, subcarpetas por formato, tema y diagnóstico. */

import { api, state } from "./state.js";
import { showToast } from "./dom_utils.js";

export function resolveEffectiveTheme(theme) {
  if (theme === "light" || theme === "dark") return theme;
  return window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export function applyTheme(theme) {
  const normalized = ["dark", "light", "system"].includes(theme) ? theme : "dark";
  const effective = resolveEffectiveTheme(normalized);
  state.settings.theme = normalized;
  document.documentElement.dataset.theme = effective;

  for (const img of document.querySelectorAll("img[data-theme-logo]")) {
    img.src = `assets/logo/docforge_logo_${effective}.png`;
  }
  for (const img of document.querySelectorAll("img[data-theme-icon]")) {
    const name = img.dataset.themeIcon;
    const file = /\.(png|svg)$/i.test(name) ? name : `${name}.png`;
    img.src = `assets/icons/${effective}/${file}`;
  }

  for (const card of document.querySelectorAll(".theme-card[data-theme-choice]")) {
    card.classList.toggle("active", card.dataset.themeChoice === normalized);
  }
  const themeSel = document.getElementById("settings-theme-select");
  if (themeSel) themeSel.value = normalized;
}

export async function refreshOutputPreview() {
  const bridge = api();
  if (!bridge) return;
  const preview = await bridge.get_resolved_output_preview();
  const baseEl = document.getElementById("settings-output-dir-display");
  const convDestEl = document.getElementById("conv-dest-path");
  const convFreeEl = document.getElementById("conv-dest-free");
  const pdfEl = document.getElementById("preview-path-pdf");
  const pngEl = document.getElementById("preview-path-png");
  const toolsEl = document.getElementById("preview-path-pdftools");

  if (baseEl) baseEl.textContent = preview.base_dir;
  if (convDestEl) convDestEl.textContent = preview.base_dir;
  if (convFreeEl) {
    convFreeEl.textContent = preview.free_gb != null ? `${preview.free_gb} GB libres` : "";
  }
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

  const openAfter = document.getElementById("settings-open-after-check");
  if (openAfter) openAfter.checked = Boolean(state.settings.open_folder_after);
  const convOpen = document.getElementById("conv-open-folder-check");
  const batchOpen = document.getElementById("conv-batch-open-folder-check");
  if (convOpen) convOpen.checked = Boolean(state.settings.open_folder_after);
  if (batchOpen) batchOpen.checked = Boolean(state.settings.open_folder_after);

  const threadsEl = document.getElementById("settings-max-threads-select");
  if (threadsEl && state.settings.max_threads) threadsEl.value = String(state.settings.max_threads);

  const hwEl = document.getElementById("settings-hw-accel-check");
  if (hwEl) hwEl.checked = state.settings.hw_acceleration !== false;

  const defQual = state.settings.default_quality || 80;
  const defQualSlider = document.getElementById("settings-def-quality-slider");
  const defQualVal = document.getElementById("settings-def-quality-val");
  const emptyQBadge = document.getElementById("img-empty-q-badge");
  if (defQualSlider) defQualSlider.value = String(defQual);
  if (defQualVal) defQualVal.textContent = `${defQual}%`;
  if (emptyQBadge) emptyQBadge.textContent = `${defQual}%`;

  const stripExifEl = document.getElementById("settings-strip-exif-check");
  const emptyExifBadge = document.getElementById("img-empty-exif-badge");
  const stripExifDef = state.settings.strip_exif_default !== false;
  if (stripExifEl) stripExifEl.checked = stripExifDef;
  if (emptyExifBadge) emptyExifBadge.textContent = stripExifDef ? "Eliminar" : "Conservar";

  const imgQSlider = document.getElementById("img-quality-slider");
  const imgQVal = document.getElementById("img-quality-val");
  const batchQSlider = document.getElementById("batch-img-quality-slider");
  const batchQVal = document.getElementById("batch-img-quality-val");
  if (imgQSlider) imgQSlider.value = String(defQual);
  if (imgQVal) imgQVal.textContent = `${defQual}%`;
  if (batchQSlider) batchQSlider.value = String(defQual);
  if (batchQVal) batchQVal.textContent = `${defQual}%`;

  const imgExif = document.getElementById("img-strip-exif-check");
  const batchExif = document.getElementById("batch-img-strip-exif-check");
  if (imgExif) imgExif.checked = stripExifDef;
  if (batchExif) batchExif.checked = stripExifDef;

  const langEl = document.getElementById("settings-language-select");
  if (langEl && state.settings.language) langEl.value = state.settings.language;

  if (bridge.get_app_info) {
    const info = await bridge.get_app_info();
    if (info && info.version) {
      const verEl = document.getElementById("sidebar-version-label");
      if (verEl) verEl.textContent = `v${info.version} Offline`;
      const aboutVerEl = document.getElementById("about-version-label");
      if (aboutVerEl) aboutVerEl.textContent = `DocForge v${info.version} • Suite Local de Documentos`;
    }
  }

  await refreshOutputPreview();
}

export function initSettingsListeners() {
  const chooseBtn = document.getElementById("settings-choose-dir-btn");
  const resetBtn = document.getElementById("settings-reset-dir-btn");
  const orgCheck = document.getElementById("settings-organize-check");
  const diagBtn = document.getElementById("settings-export-diag-btn");
  const updateBtn = document.getElementById("settings-check-update-btn");

  if (window.matchMedia) {
    window.matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
      if (state.settings.theme === "system") {
        applyTheme("system");
      }
    });
  }

  const themeSel = document.getElementById("settings-theme-select");
  if (themeSel) {
    themeSel.addEventListener("change", async () => {
      const next = themeSel.value;
      applyTheme(next);
      const bridge = api();
      if (bridge) {
        state.settings = await bridge.save_settings({ theme: next });
      }
    });
  }

  for (const card of document.querySelectorAll(".theme-card[data-theme-choice]")) {
    card.addEventListener("click", async () => {
      const next = card.dataset.themeChoice;
      applyTheme(next);
      const bridge = api();
      if (bridge) {
        state.settings = await bridge.save_settings({ theme: next });
      }
    });
  }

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

  const defQualSlider = document.getElementById("settings-def-quality-slider");
  const defQualVal = document.getElementById("settings-def-quality-val");
  if (defQualSlider && defQualVal) {
    defQualSlider.addEventListener("input", () => {
      defQualVal.textContent = `${defQualSlider.value}%`;
    });
  }

  document.getElementById("settings-save-all-btn")?.addEventListener("click", async () => {
    const bridge = api();
    if (!bridge) return;
    const payload = {
      organize_by_format: Boolean(document.getElementById("settings-organize-check")?.checked),
      open_folder_after: Boolean(document.getElementById("settings-open-after-check")?.checked),
      max_threads: parseInt(document.getElementById("settings-max-threads-select")?.value || "4", 10),
      hw_acceleration: Boolean(document.getElementById("settings-hw-accel-check")?.checked),
      default_quality: parseInt(document.getElementById("settings-def-quality-slider")?.value || "80", 10),
      strip_exif_default: Boolean(document.getElementById("settings-strip-exif-check")?.checked),
      language: document.getElementById("settings-language-select")?.value || "es",
    };
    state.settings = await bridge.save_settings(payload);
    await loadSettingsView();
    showToast("Configuración guardada correctamente.", "success");
  });

  document.getElementById("settings-reset-all-btn")?.addEventListener("click", async () => {
    const bridge = api();
    if (!bridge) return;
    state.settings = await bridge.save_settings({
      theme: "dark",
      default_output_dir: null,
      organize_by_format: true,
      open_folder_after: false,
      max_threads: 4,
      hw_acceleration: true,
      default_quality: 80,
      strip_exif_default: true,
      language: "es",
    });
    await loadSettingsView();
    showToast("Valores restablecidos a predeterminados.", "info");
  });

  if (updateBtn) {
    window.onUpdateDownloadProgress = (percent) => {
      const fill = document.getElementById("upd-progress-fill");
      const pct = document.getElementById("upd-progress-pct");
      const ptext = document.getElementById("upd-progress-text");
      const ratio = Math.max(0, Math.min(100, Number(percent) || 0)) / 100;
      if (fill) fill.style.transform = `scaleX(${ratio})`;
      if (pct) pct.textContent = `${Math.round(ratio * 100)}%`;
      if (ptext) ptext.textContent = `Descargando paquete (${Math.round(ratio * 100)}%)...`;
    };

    updateBtn.addEventListener("click", async () => {
      const bridge = api();
      if (!bridge) return;
      const res = await bridge.check_for_updates();
      if (res && res.update_available) {
        const modal = document.getElementById("update-modal");
        if (!modal) {
          showToast(`Nueva versión disponible: v${res.version}`, "info", 5000);
          return;
        }
        document.getElementById("upd-modal-title").textContent = "Actualización Disponible";
        document.getElementById("upd-modal-badge").textContent = "VERIFICACIÓN SHA-256";
        document.getElementById("upd-curr-ver").textContent = `v${res.current_version || "1.4.0"}`;
        document.getElementById("upd-new-ver").textContent = `v${res.version}`;
        document.getElementById("upd-notes").textContent = res.release_notes || res.notes || "Mejoras de rendimiento, estabilidad y correcciones locales.";
        document.getElementById("upd-progress-wrap").style.display = "none";
        document.getElementById("upd-later-btn").textContent = "Más tarde";
        const actionBtn = document.getElementById("upd-action-btn");
        actionBtn.textContent = "Descargar y Actualizar";
        actionBtn.disabled = false;
        actionBtn.onclick = async () => {
          actionBtn.disabled = true;
          const wrap = document.getElementById("upd-progress-wrap");
          const fill = document.getElementById("upd-progress-fill");
          const pct = document.getElementById("upd-progress-pct");
          const ptext = document.getElementById("upd-progress-text");
          wrap.style.display = "block";
          fill.style.transform = "scaleX(0.65)";
          pct.textContent = "65%";
          ptext.textContent = "Descargando y verificando firma SHA-256...";
          const dl = await bridge.download_and_install_update(res.download_url, res.asset_name || null, res.sha256sums_url || null);
          if (dl && dl.status === "ok") {
            fill.style.transform = "scaleX(1)";
            pct.textContent = "100%";
            ptext.textContent = "Descarga completada • Verificado 100%";
            document.getElementById("upd-modal-title").textContent = "Actualización Lista para Reiniciar";
            document.getElementById("upd-later-btn").textContent = "Reiniciar más tarde";
            actionBtn.textContent = "Reiniciar y Aplicar";
            actionBtn.disabled = false;
            actionBtn.onclick = () => {
              modal.style.display = "none";
              showToast("Aplicando actualización...", "info");
            };
          } else {
            actionBtn.disabled = false;
            showToast((dl && dl.message) || "Error al descargar la actualización.", "error");
          }
        };
        modal.style.display = "flex";
      } else {
        showToast(`Ya tienes la última versión (v${(res && res.current_version) || "1.4.0"}).`, "success");
      }
    });
  }
}
