/** Módulo de las 9 Herramientas PDF: navegación por iconos, salida en pdf-tools\ y tarjetas unificadas. */

import { api, state } from "./state.js";
import { clearEl, createThemeIcon, el, showToast } from "./dom_utils.js";
import { PDF_TOOLS_META } from "./icons.js";
import { refreshHistoryUI } from "./history.js";

const SINGLE_TOOLS = ["split", "compress", "extract", "rotate", "watermark", "sign", "security", "ocr"];

export function showPdfHub() {
  const hub = document.getElementById("pdf-hub-view");
  const ws = document.getElementById("pdf-workspace-view");
  if (hub) hub.style.display = "flex";
  if (ws) ws.style.display = "none";
  const titleEl = document.getElementById("topbar-title");
  const badgeEl = document.getElementById("topbar-badge");
  if (titleEl) titleEl.textContent = "Herramientas PDF";
  if (badgeEl) badgeEl.textContent = "MÓDULO PDF LOCAL";
}

export function openPdfWorkspace(toolName = "merge") {
  const hub = document.getElementById("pdf-hub-view");
  const ws = document.getElementById("pdf-workspace-view");
  if (hub) hub.style.display = "none";
  if (ws) ws.style.display = "flex";
  switchTool(null, toolName);
  const meta = PDF_TOOLS_META[toolName] || PDF_TOOLS_META.merge;
  const titleEl = document.getElementById("topbar-title");
  const badgeEl = document.getElementById("topbar-badge");
  if (titleEl) titleEl.textContent = `Herramientas PDF / ${meta.label}`;
  if (badgeEl) badgeEl.textContent = meta.badge || "LOCAL";
}

function renderPdfHub() {
  const grid = document.getElementById("pdf-hub-grid");
  if (!grid) return;
  clearEl(grid);

  for (const [toolKey, meta] of Object.entries(PDF_TOOLS_META)) {
    const iconWrap = el("div", { className: "pdf-hub-icon" });
    iconWrap.appendChild(createThemeIcon(meta.icon || "unir_pdf", "pdf-hub-png", meta.label));

    const card = el(
      "button",
      {
        type: "button",
        className: "pdf-hub-card",
        dataset: { tool: toolKey },
        onclick: () => openPdfWorkspace(toolKey),
      },
      [
        el("div", { className: "pdf-hub-card-top" }, [
          iconWrap,
          el("span", { className: "mono-badge", text: meta.badge || "LOCAL" }),
        ]),
        el("h3", { text: meta.label }),
        el("p", { text: meta.desc }),
      ]
    );
    grid.appendChild(card);
  }
}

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
    btn.appendChild(createThemeIcon(meta.icon || "unir_pdf", "pdf-nav-png", meta.label));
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
  cardEl.style.display = "grid";
  if (runBtn) runBtn.disabled = state.mergeFiles.length < 2;
  const totalInfo = document.getElementById("merge-total-info");
  if (totalInfo) {
    const pages = state.mergeFiles.reduce((acc, f) => acc + (f.pages || 0), 0);
    totalInfo.textContent = `${state.mergeFiles.length} archivos${pages ? ` • ${pages} págs` : ""}`;
  }

  clearEl(listEl);
  state.mergeFiles.forEach((f, idx) => {
    const row = el("div", { className: "batch-row" }, [
      el("div", { className: "batch-row-left" }, [
        el("span", { className: "pdf-queue-num", text: `${idx + 1}` }),
        el("span", { className: "file-badge", text: "PDF" }),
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

async function loadPdfPageThumbnails(gridId, filePath, angleDeg = 0) {
  const grid = document.getElementById(gridId);
  const bridge = api();
  if (!grid || !bridge || !bridge.pdf_get_page_thumbnails) return;
  clearEl(grid);
  grid.appendChild(el("span", { className: "file-size", text: "Generando miniaturas..." }));
  const pages = await bridge.pdf_get_page_thumbnails(filePath, 24);
  clearEl(grid);
  if (!pages || pages.length === 0) {
    grid.appendChild(el("span", { className: "file-size", text: "Vista previa no disponible para este PDF." }));
    return;
  }
  for (const p of pages) {
    const img = el("img", { src: p.thumbnail, alt: `Página ${p.page}` });
    if (angleDeg) img.style.transform = `rotate(${angleDeg}deg)`;
    grid.appendChild(
      el("div", { className: "pdf-page-thumb-card" }, [
        img,
        el("span", { className: "mono-badge", text: `Pág. ${String(p.page).padStart(2, "0")}` }),
      ])
    );
  }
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
  cardEl.style.display = "grid";
  if (nameEl) nameEl.textContent = info.name;
  if (metaEl) metaEl.textContent = `${info.size}${info.pages ? ` • ${info.pages} páginas` : ""}`;
  if (tool === "split") loadPdfPageThumbnails("split-pages-grid", info.path);
  if (tool === "rotate") {
    const deg = parseInt(document.getElementById("rotate-angle-select")?.value || "90", 10);
    loadPdfPageThumbnails("rotate-pages-grid", info.path, deg);
  }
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
  const ws = document.getElementById("pdf-workspace-view");
  const hubOpen = !ws || ws.style.display === "none";
  if (hubOpen) {
    openPdfWorkspace(details.length > 1 ? "merge" : state.activePdfTool || "split");
  }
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
    banner.appendChild(createThemeIcon("completado", "theme-icon-sm", "Completado"));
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
    const errMsg = (res && res.message) || "Error en herramienta PDF.";
    banner.className = "status-banner error";
    banner.appendChild(createThemeIcon("error", "theme-icon-sm", "Error"));
    banner.appendChild(el("span", { text: errMsg }));
    banner.appendChild(
      el("button", {
        type: "button",
        className: "btn-secondary",
        text: "Ver detalle técnico",
        onclick: () =>
          window.dispatchEvent(
            new CustomEvent("docforge:show-error", {
              detail: {
                code: "ERR_PDF_TOOLKIT",
                file: state.activePdfTool.toUpperCase(),
                engine: "PyMuPDF / QPDF Local Engine",
                path: state.pdfToolFiles[state.activePdfTool]?.path || "--",
                trace: errMsg,
              },
            })
          ),
      })
    );
  }
}

export function initPdfTools() {
  renderPdfHub();
  renderToolNav();
  switchTool(null, "merge");
  showPdfHub();

  document.getElementById("pdf-back-hub-btn")?.addEventListener("click", showPdfHub);
  document.getElementById("pdf-quick-dropzone")?.addEventListener("click", async () => {
    const bridge = api();
    if (!bridge) return;
    const files = await bridge.select_multiple_files();
    if (!files || files.length === 0) return;
    if (files.length > 1) {
      openPdfWorkspace("merge");
      state.mergeFiles.push(...files);
      renderMergeList();
    } else {
      openPdfWorkspace("split");
      setSingleToolFile("split", files[0]);
    }
  });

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

  // Compress level cards -> select sync
  for (const card of document.querySelectorAll("#compress-level-cards .pdf-choice-card")) {
    card.addEventListener("click", () => {
      const mode = card.dataset.compressMode;
      const sel = document.getElementById("compress-mode-select");
      if (sel) sel.value = mode;
      for (const c of document.querySelectorAll("#compress-level-cards .pdf-choice-card")) {
        c.classList.toggle("active", c === card);
      }
      const box = document.getElementById("compress-savings-box");
      if (box) {
        box.textContent =
          mode === "balanced"
            ? "Modo equilibrado · Sin pérdida visible"
            : mode === "aggressive_150"
              ? "150 DPI · Ahorro estimado ~45%"
              : "96 DPI · Máxima compresión";
      }
    });
  }

  // Rotate angle live thumbnail preview
  document.getElementById("rotate-angle-select")?.addEventListener("change", (e) => {
    const deg = parseInt(e.target.value, 10) || 0;
    for (const img of document.querySelectorAll("#rotate-pages-grid img")) {
      img.style.transform = `rotate(${deg}deg)`;
    }
  });

  // Watermark live A4 preview
  const syncWmPreview = () => {
    const txt = document.getElementById("watermark-text-input")?.value || "CONFIDENCIAL";
    const op = (parseInt(document.getElementById("watermark-opacity-slider")?.value || "35", 10) / 100).toFixed(2);
    const rot = parseInt(document.getElementById("watermark-rot-slider")?.value || "-35", 10);
    const prev = document.getElementById("watermark-a4-text");
    if (prev) {
      prev.textContent = txt;
      prev.style.opacity = op;
      prev.style.transform = `rotate(${rot}deg)`;
    }
  };
  document.getElementById("watermark-text-input")?.addEventListener("input", syncWmPreview);
  document.getElementById("watermark-opacity-slider")?.addEventListener("input", syncWmPreview);
  document.getElementById("watermark-rot-slider")?.addEventListener("input", syncWmPreview);

  // Sign position cards -> select sync
  for (const card of document.querySelectorAll("#sign-pos-cards .pdf-choice-card")) {
    card.addEventListener("click", () => {
      const pos = card.dataset.signPos;
      const sel = document.getElementById("sign-pos-select");
      if (sel) sel.value = pos;
      for (const c of document.querySelectorAll("#sign-pos-cards .pdf-choice-card")) {
        c.classList.toggle("active", c === card);
      }
    });
  }

  // Security password eye toggle
  document.getElementById("security-toggle-eye")?.addEventListener("click", (e) => {
    const inp = document.getElementById("security-password-input");
    if (!inp) return;
    const isPwd = inp.type === "password";
    inp.type = isPwd ? "text" : "password";
    e.currentTarget.textContent = isPwd ? "Ocultar" : "Ver";
  });

  // OCR format cards -> select sync
  for (const card of document.querySelectorAll("#ocr-format-cards .pdf-choice-card")) {
    card.addEventListener("click", () => {
      const fmt = card.dataset.ocrFmt;
      const sel = document.getElementById("ocr-format-select");
      if (sel) sel.value = fmt;
      for (const c of document.querySelectorAll("#ocr-format-cards .pdf-choice-card")) {
        c.classList.toggle("active", c === card);
      }
    });
  }

  // Tool actions
  const splitModeEl = document.getElementById("split-mode-select");
  const splitRangeBox = document.getElementById("split-range-box");
  if (splitModeEl && splitRangeBox) {
    const syncSplitRange = () => {
      splitRangeBox.style.display = splitModeEl.value === "range" ? "flex" : "none";
    };
    splitModeEl.addEventListener("change", syncSplitRange);
    syncSplitRange();
  }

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
    const deg = parseInt(document.getElementById("rotate-angle-select").value, 10);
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
      const box = document.getElementById("sign-preview-box");
      if (box && img.thumbnail) {
        clearEl(box);
        box.appendChild(el("img", { src: img.thumbnail, alt: img.name }));
      }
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
