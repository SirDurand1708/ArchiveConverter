/** Módulo de las 9 Herramientas PDF: navegación por iconos, salida en pdf-tools\ y tarjetas unificadas. */

import { api, state } from "./state.js";
import { clearEl, createSvgFromStatic, el, showToast } from "./dom_utils.js";
import { getPdfToolSvg, PDF_TOOLS_META } from "./icons.js";
import { refreshHistoryUI } from "./history.js";

const SINGLE_TOOLS = ["split", "compress", "extract", "rotate", "watermark", "sign", "security", "ocr"];

function renderToolNav() {
  const nav = document.getElementById("pdf-tools-nav");
  if (!nav) return;
  clearEl(nav);

  for (const [toolKey, meta] of Object.entries(PDF_TOOLS_META)) {
    const btn = el("button", {
      type: "button",
      className: `icon-btn${toolKey === state.activePdfTool ? " active" : ""}`,
      "aria-label": meta.label,
      dataset: { tooltip: meta.label, tool: toolKey },
      onclick: (event) => switchTool(event, toolKey),
    });
    btn.appendChild(createSvgFromStatic(getPdfToolSvg(toolKey)));
    nav.appendChild(btn);
  }
  updateActiveToolHeader();
}

function updateActiveToolHeader() {
  const meta = PDF_TOOLS_META[state.activePdfTool] || PDF_TOOLS_META.merge;
  const titleEl = document.getElementById("pdf-active-tool-title");
  const descEl = document.getElementById("pdf-active-tool-desc");
  if (titleEl) titleEl.textContent = meta.label;
  if (descEl) descEl.textContent = meta.desc;
}

export function switchTool(event, toolName) {
  if (event) event.preventDefault();
  state.activePdfTool = toolName;
  const nav = document.getElementById("pdf-tools-nav");
  if (nav) {
    for (const btn of nav.querySelectorAll(".icon-btn")) {
      btn.classList.toggle("active", btn.dataset.tool === toolName);
    }
  }
  for (const panel of document.querySelectorAll(".tool-panel")) {
    panel.classList.toggle("active", panel.id === `tool-panel-${toolName}`);
    panel.style.display = panel.id === `tool-panel-${toolName}` ? "flex" : "none";
  }
  updateActiveToolHeader();
}

function renderMergeList() {
  const listEl = document.getElementById("merge-files-list");
  const dropEl = document.getElementById("merge-dropzone");
  const cardEl = document.getElementById("merge-card");
  const runBtn = document.getElementById("merge-run-btn");
  if (!listEl || !dropEl || !cardEl) return;

  if (state.mergeFiles.length === 0) {
    dropEl.style.display = "flex";
    cardEl.style.display = "none";
    return;
  }

  dropEl.style.display = "none";
  cardEl.style.display = "flex";
  if (runBtn) runBtn.disabled = state.mergeFiles.length < 2;

  clearEl(listEl);
  state.mergeFiles.forEach((f, idx) => {
    const row = el("div", { className: "batch-row" }, [
      el("div", { className: "batch-row-left" }, [
        el("span", { className: "file-badge", text: `${idx + 1}` }),
        el("div", { style: "min-width: 0;" }, [
          el("div", { className: "file-name", text: f.name }),
          el("div", { className: "file-size", text: `${f.size}${f.pages ? ` • ${f.pages} págs` : ""}` }),
        ]),
      ]),
      el("div", { style: "display: flex; gap: 6px;" }, [
        el("button", {
          type: "button",
          className: "btn-secondary",
          text: "↑",
          disabled: idx === 0 ? "disabled" : null,
          onclick: () => {
            if (idx > 0) {
              const tmp = state.mergeFiles[idx - 1];
              state.mergeFiles[idx - 1] = state.mergeFiles[idx];
              state.mergeFiles[idx] = tmp;
              renderMergeList();
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn-secondary",
          text: "↓",
          disabled: idx === state.mergeFiles.length - 1 ? "disabled" : null,
          onclick: () => {
            if (idx < state.mergeFiles.length - 1) {
              const tmp = state.mergeFiles[idx + 1];
              state.mergeFiles[idx + 1] = state.mergeFiles[idx];
              state.mergeFiles[idx] = tmp;
              renderMergeList();
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn-secondary btn-danger-pill",
          text: "✕",
          onclick: () => {
            state.mergeFiles.splice(idx, 1);
            renderMergeList();
          },
        }),
      ]),
    ]);
    listEl.appendChild(row);
  });
}

function setSingleToolFile(tool, info) {
  state.pdfToolFiles[tool] = info;
  const dropEl = document.getElementById(`${tool}-dropzone`);
  const cardEl = document.getElementById(`${tool}-card`);
  const nameEl = document.getElementById(`${tool}-filename`);
  const metaEl = document.getElementById(`${tool}-meta`);
  if (!dropEl || !cardEl) return;

  if (!info) {
    dropEl.style.display = "flex";
    cardEl.style.display = "none";
    return;
  }
  dropEl.style.display = "none";
  cardEl.style.display = "flex";
  if (nameEl) nameEl.textContent = info.name;
  if (metaEl) metaEl.textContent = `${info.size}${info.pages ? ` • ${info.pages} páginas` : ""}`;
}

export function clearCurrentPdfTool() {
  if (state.activePdfTool === "merge") {
    state.mergeFiles = [];
    renderMergeList();
  } else {
    setSingleToolFile(state.activePdfTool, null);
  }
}

export async function handleDroppedPdfPaths(rawPaths) {
  const bridge = api();
  if (!bridge || !rawPaths || rawPaths.length === 0) return;
  const expanded = await bridge.expand_dropped_paths(rawPaths);
  const pdfPaths = expanded.filter((p) => p.toLowerCase().endsWith(".pdf"));
  if (pdfPaths.length === 0) {
    showToast("Por favor, selecciona archivos PDF válidos.", "warning");
    return;
  }
  const details = await bridge.load_files_from_paths(pdfPaths);
  if (state.activePdfTool === "merge") {
    state.mergeFiles.push(...details);
    renderMergeList();
  } else if (details[0]) {
    setSingleToolFile(state.activePdfTool, details[0]);
  }
}

async function runToolResult(promise, bannerId) {
  const bridge = api();
  const banner = document.getElementById(bannerId);
  if (!banner) return;
  clearEl(banner);
  banner.className = "status-banner";

  const res = await promise;
  if (res && res.status === "ok") {
    banner.className = "status-banner success";
    banner.appendChild(el("span", { text: `Guardado en: ${res.output_path}` }));
    if (bridge) {
      banner.appendChild(
        el("button", {
          type: "button",
          className: "btn-secondary",
          text: "Abrir carpeta",
          onclick: () => bridge.open_folder(res.output_path),
        })
      );
    }
    showToast("Operación PDF completada.", "success");
    refreshHistoryUI();
  } else {
    banner.className = "status-banner error";
    banner.appendChild(el("span", { text: (res && res.message) || "Error en herramienta PDF." }));
  }
}

export function initPdfTools() {
  renderToolNav();
  switchTool(null, "merge");

  // Merge listeners
  document.getElementById("merge-dropzone").addEventListener("click", async () => {
    const bridge = api();
    if (!bridge) return;
    const files = await bridge.select_multiple_files();
    if (files && files.length > 0) {
      state.mergeFiles.push(...files);
      renderMergeList();
    }
  });
  document.getElementById("merge-add-btn").addEventListener("click", async () => {
    const bridge = api();
    if (!bridge) return;
    const files = await bridge.select_multiple_files();
    if (files && files.length > 0) {
      state.mergeFiles.push(...files);
      renderMergeList();
    }
  });
  document.getElementById("merge-clear-btn").addEventListener("click", () => {
    state.mergeFiles = [];
    renderMergeList();
  });
  document.getElementById("merge-run-btn").addEventListener("click", () => {
    const bridge = api();
    if (!bridge) return;
    runToolResult(bridge.pdf_merge(state.mergeFiles.map((f) => f.path)), "pdf-status-banner");
  });

  // Single PDF tools setup
  for (const tool of SINGLE_TOOLS) {
    const dropEl = document.getElementById(`${tool}-dropzone`);
    const changeBtn = document.getElementById(`${tool}-change-btn`);
    const clearBtn = document.getElementById(`${tool}-clear-btn`);
    const pick = async () => {
      const bridge = api();
      if (!bridge) return;
      const files = await bridge.select_multiple_files();
      if (files && files[0]) setSingleToolFile(tool, files[0]);
    };
    if (dropEl) dropEl.addEventListener("click", pick);
    if (changeBtn) changeBtn.addEventListener("click", pick);
    if (clearBtn) clearBtn.addEventListener("click", () => setSingleToolFile(tool, null));
  }

  // Tool actions
  document.getElementById("split-run-btn").addEventListener("click", () => {
    const f = state.pdfToolFiles.split;
    if (!f) return;
    const mode = document.getElementById("split-mode-select").value;
    const range = document.getElementById("split-range-input").value;
    runToolResult(api().pdf_split(f.path, mode, range), "pdf-status-banner");
  });

  document.getElementById("compress-run-btn").addEventListener("click", () => {
    const f = state.pdfToolFiles.compress;
    if (!f) return;
    const mode = document.getElementById("compress-mode-select").value;
    runToolResult(api().pdf_compress(f.path, mode), "pdf-status-banner");
  });

  document.getElementById("extract-run-btn").addEventListener("click", () => {
    const f = state.pdfToolFiles.extract;
    if (!f) return;
    runToolResult(api().pdf_extract_images(f.path), "pdf-status-banner");
  });

  document.getElementById("rotate-run-btn").addEventListener("click", () => {
    const f = state.pdfToolFiles.rotate;
    if (!f) return;
    const deg = parseInt(document.getElementById("rotate-deg-select").value, 10);
    runToolResult(api().pdf_rotate(f.path, deg), "pdf-status-banner");
  });

  document.getElementById("watermark-run-btn").addEventListener("click", () => {
    const f = state.pdfToolFiles.watermark;
    const txt = document.getElementById("watermark-text-input").value.trim();
    if (!f || !txt) {
      showToast("Ingresa el texto de marca de agua.", "warning");
      return;
    }
    runToolResult(api().pdf_watermark(f.path, txt), "pdf-status-banner");
  });

  document.getElementById("sign-pick-img-btn").addEventListener("click", async () => {
    const bridge = api();
    if (!bridge) return;
    const img = await bridge.select_image_file();
    if (img) {
      state.signImageFile = img;
      document.getElementById("sign-img-name").textContent = img.name;
    }
  });

  document.getElementById("sign-run-btn").addEventListener("click", () => {
    const f = state.pdfToolFiles.sign;
    if (!f || !state.signImageFile) {
      showToast("Selecciona el PDF y la imagen de firma.", "warning");
      return;
    }
    const pos = document.getElementById("sign-pos-select").value;
    runToolResult(api().pdf_sign(f.path, state.signImageFile.path, -1, pos), "pdf-status-banner");
  });

  document.getElementById("security-protect-btn").addEventListener("click", () => {
    const f = state.pdfToolFiles.security;
    const pwd = document.getElementById("security-password-input").value;
    if (!f || !pwd) {
      showToast("Ingresa una contraseña.", "warning");
      return;
    }
    runToolResult(api().pdf_protect(f.path, pwd), "pdf-status-banner");
  });

  document.getElementById("security-unlock-btn").addEventListener("click", () => {
    const f = state.pdfToolFiles.security;
    const pwd = document.getElementById("security-password-input").value;
    if (!f || !pwd) {
      showToast("Ingresa la contraseña actual.", "warning");
      return;
    }
    runToolResult(api().pdf_unlock(f.path, pwd), "pdf-status-banner");
  });

  document.getElementById("ocr-run-btn").addEventListener("click", () => {
    const f = state.pdfToolFiles.ocr;
    if (!f) return;
    const fmt = document.getElementById("ocr-format-select").value;
    runToolResult(api().pdf_ocr(f.path, fmt), "pdf-status-banner");
  });
}
