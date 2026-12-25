/** Controlador unificado para "Convertir Archivos" y "Convertir IMG" con auto-enrutamiento por tipo. */

import { api, currentSession, isImageExtension, state } from "./state.js";
import { clearEl, createSvgFromStatic, createThemeIcon, el, showToast } from "./dom_utils.js";
import { FORMAT_META, FORMAT_PNG_ICONS, FORMAT_THEME_ICONS, getFormatSvg } from "./icons.js";
import { refreshHistoryUI } from "./history.js";

const MODE_COPY = {
  files: {
    title: "Convertir Archivos",
    subtitle: "Convierte PDF, Word, Excel y PowerPoint localmente. Los resultados se organizan en Documentos\\DocForge.",
    dropTitle: "Arrastra tus documentos aquí",
    dropDesc: "Soporta PDF, Word (.docx), Excel (.xlsx/.xls) y PowerPoint (.pptx/.ppt) — individuales o lotes de 100+",
    btnLabel: "Seleccionar archivo(s)",
  },
  images: {
    title: "Convertir IMG",
    subtitle: "Convierte imágenes, fotos de iPhone (HEIC), comprime peso o quita el fondo con IA localmente.",
    dropTitle: "Arrastra tus imágenes aquí",
    dropDesc: "Soporta PNG, JPG, WebP, BMP, TIFF, GIF, ICO y HEIC/HEIF — individuales o lotes de 100+",
    btnLabel: "Seleccionar imagen(es)",
  },
};

let thumbObserver = null;
const pendingThumbTimers = new Map();
let navSwitcher = null;

export function registerNavSwitcher(fn) {
  navSwitcher = fn;
}

function getThumbObserver() {
  if (thumbObserver) return thumbObserver;
  thumbObserver = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        const slot = entry.target;
        const filePath = slot.dataset.filePath;
        if (!filePath) continue;

        if (entry.isIntersecting) {
          if (slot.dataset.loaded === "1" || pendingThumbTimers.has(filePath)) continue;
          const timer = setTimeout(async () => {
            pendingThumbTimers.delete(filePath);
            const bridge = api();
            if (!bridge || !slot.isConnected) return;
            const dataUrl = await bridge.get_thumbnail(filePath);
            if (dataUrl && slot.isConnected) {
              clearEl(slot);
              slot.appendChild(el("img", { src: dataUrl, alt: "" }));
              slot.dataset.loaded = "1";
              thumbObserver.unobserve(slot);
            }
          }, 100);
          pendingThumbTimers.set(filePath, timer);
        } else if (pendingThumbTimers.has(filePath)) {
          clearTimeout(pendingThumbTimers.get(filePath));
          pendingThumbTimers.delete(filePath);
        }
      }
    },
    { rootMargin: "80px" }
  );
  return thumbObserver;
}

function renderFormatButtons(containerId, targets, titleId, descId) {
  const container = document.getElementById(containerId);
  const titleEl = document.getElementById(titleId);
  const descEl = document.getElementById(descId);
  const sess = currentSession();
  if (!container) return;

  clearEl(container);
  if (!targets || targets.length === 0) {
    sess.selectedFormat = null;
    if (titleEl) titleEl.textContent = "Sin formatos compatibles en común";
    if (descEl) descEl.textContent = "Selecciona archivos compatibles para ver los formatos de salida.";
    return;
  }

  if (!sess.selectedFormat || !targets.includes(sess.selectedFormat)) {
    sess.selectedFormat = targets[0];
  }

  const updateHeader = (fmt) => {
    const meta = FORMAT_META[fmt] || { label: fmt.toUpperCase(), desc: "Formato de salida" };
    if (titleEl) titleEl.textContent = `Convertir a: ${meta.label}`;
    if (descEl) descEl.textContent = meta.desc;
  };

  updateHeader(sess.selectedFormat);

  const useRichCards = containerId === "conv-format-icons" && state.converterMode === "files";
  const useImgGrid = state.converterMode === "images";
  container.className = useRichCards ? "format-cards-grid" : useImgGrid ? "img-format-grid" : "icon-grid";

  for (const fmt of targets) {
    const meta = FORMAT_META[fmt] || { label: fmt.toUpperCase(), subtitle: "Formato", desc: "Formato de salida", foot: fmt.toUpperCase() };
    const isActive = fmt === sess.selectedFormat;
    const themeIcon = FORMAT_THEME_ICONS[fmt];
    const pngPath = FORMAT_PNG_ICONS[fmt];

    const onSelect = () => {
      sess.selectedFormat = fmt;
      const selector = useRichCards ? ".format-card" : ".icon-btn";
      for (const child of container.querySelectorAll(selector)) {
        const active = child.dataset.format === fmt;
        child.classList.toggle("active", active);
        child.setAttribute("aria-pressed", active ? "true" : "false");
      }
      updateHeader(fmt);
    };

    if (useRichCards) {
      const iconEl = themeIcon
        ? createThemeIcon(themeIcon, "format-card-img", meta.label)
        : pngPath
          ? el("img", { src: pngPath, alt: meta.label, className: "format-card-img" })
          : el("div", { className: "format-card-svg" }, [createSvgFromStatic(getFormatSvg(fmt))]);
      const card = el(
        "button",
        {
          type: "button",
          className: `format-card${isActive ? " active" : ""}`,
          "aria-label": meta.label,
          "aria-pressed": isActive ? "true" : "false",
          dataset: { format: fmt },
          onclick: onSelect,
        },
        [
          el("div", { className: "format-card-top" }, [
            iconEl,
            el("span", { className: "format-card-check", text: "✓" }),
          ]),
          el("div", { className: "format-card-head" }, [
            el("span", { className: "format-card-title", text: meta.label }),
            el("span", { className: "format-card-sub", text: meta.foot || fmt.toUpperCase() }),
          ]),
        ]
      );
      container.appendChild(card);
    } else {
      const btn = el("button", {
        type: "button",
        className: `icon-btn icon-btn-labeled${isActive ? " active" : ""}`,
        "aria-label": meta.label,
        "aria-pressed": isActive ? "true" : "false",
        dataset: { tooltip: meta.label, format: fmt },
        onclick: onSelect,
      });
      if (themeIcon) {
        btn.appendChild(createThemeIcon(themeIcon, "icon-tile-png", meta.label));
      } else if (pngPath) {
        btn.appendChild(el("img", { src: pngPath, alt: meta.label, className: "icon-tile-png" }));
      } else {
        btn.appendChild(el("div", { className: "icon-tile-svg" }, [createSvgFromStatic(getFormatSvg(fmt))]));
      }
      btn.appendChild(el("span", { className: "icon-btn-tag", text: fmt.toUpperCase() }));
      container.appendChild(btn);
    }
  }
}

function updateSupportedStrip(visible, mode) {
  const strip = document.getElementById("conv-supported-strip");
  const pills = document.getElementById("conv-supported-pills");
  const pasteBtn = document.getElementById("conv-paste-btn");
  const imgEmptyCards = document.getElementById("conv-img-empty-cards");
  if (pasteBtn) pasteBtn.style.display = mode === "images" ? "inline-flex" : "none";
  if (imgEmptyCards) imgEmptyCards.style.display = visible && mode === "images" ? "grid" : "none";
  if (!strip || !pills) return;
  strip.style.display = visible && mode !== "images" ? "flex" : "none";
  if (!visible || mode === "images") return;
  clearEl(pills);
  pills.appendChild(el("span", { className: "field-label", text: "FORMATOS SOPORTADOS" }));
  const items =
    mode === "images"
      ? [
          ["PNG / JPG", "pptx"],
          ["WEBP", "xlsx"],
          ["HEIC / HEIF", "docx"],
          ["TIFF / BMP / ICO", ""],
        ]
      : [
          ["PDF", "pdf"],
          ["DOCX", "docx"],
          ["XLSX", "xlsx"],
          ["XLS", ""],
          ["PPTX", "pptx"],
          ["PPT", ""],
        ];
  for (const [label, cls] of items) {
    pills.appendChild(el("span", { className: `supported-pill${cls ? " " + cls : ""}`, text: label }));
  }
}

export async function renderConverterMode() {
  const mode = state.converterMode;
  const copy = MODE_COPY[mode] || MODE_COPY.files;
  const sess = currentSession();

  const titleEl = document.getElementById("topbar-title");
  const subEl = document.getElementById("topbar-subtitle");
  if (titleEl) titleEl.textContent = copy.title;
  if (subEl) subEl.textContent = copy.subtitle;
  document.getElementById("conv-drop-title").textContent = copy.dropTitle;
  document.getElementById("conv-drop-desc").textContent = copy.dropDesc;
  document.getElementById("conv-drop-btn").textContent = copy.btnLabel;
  document.getElementById("conv-status-banner").className = "status-banner";

  if (sess.singleFile) {
    showSingleView(sess.singleFile);
  } else if (sess.batchFiles.length > 1) {
    await showBatchView(sess.batchFiles);
  } else {
    document.getElementById("conv-dropzone").style.display = "flex";
    const cardEl = document.getElementById("conv-card");
    cardEl.style.display = "none";
    cardEl.classList.remove("is-img-mode");
    document.getElementById("conv-batch-card").style.display = "none";
    const liveEl = document.getElementById("conv-live-progress");
    const compEl = document.getElementById("conv-completed-view");
    if (liveEl) liveEl.style.display = "none";
    if (compEl) compEl.style.display = "none";
    updateSupportedStrip(true, mode);
  }
}

export function setConverterMode(mode) {
  state.converterMode = mode === "images" ? "images" : "files";
  renderConverterMode();
}

export function clearConverterSelection() {
  const sess = currentSession();
  sess.singleFile = null;
  sess.batchFiles = [];
  sess.selectedFormat = null;
  renderConverterMode();
}

function showSingleView(info) {
  const sess = currentSession();
  sess.singleFile = info;
  sess.batchFiles = [];

  document.getElementById("conv-dropzone").style.display = "none";
  document.getElementById("conv-batch-card").style.display = "none";
  const liveEl = document.getElementById("conv-live-progress");
  const compEl = document.getElementById("conv-completed-view");
  if (liveEl) liveEl.style.display = "none";
  if (compEl) compEl.style.display = "none";
  updateSupportedStrip(false, state.converterMode);
  const ext = (info.ext || "").toLowerCase();
  const isImg = isImageExtension(ext);
  const isExcel = ["xlsx", "xls"].includes(ext);
  const cardEl = document.getElementById("conv-card");
  cardEl.classList.toggle("is-img-mode", isImg);
  cardEl.style.display = isImg ? "grid" : "flex";
  document.getElementById("conv-status-banner").className = "status-banner";

  document.getElementById("conv-badge").textContent = (info.ext || "FILE").toUpperCase();
  document.getElementById("conv-filename").textContent = info.name;
  document.getElementById("conv-filesize").textContent = info.size;

  const thumbImg = document.getElementById("conv-thumbnail-img");
  if (info.thumbnail) {
    thumbImg.src = info.thumbnail;
    thumbImg.style.display = "block";
  } else {
    thumbImg.style.display = "none";
  }

  document.getElementById("ai-remove-bg-container").style.display = isImg ? "flex" : "none";
  document.getElementById("image-compress-container").style.display = isImg ? "flex" : "none";
  document.getElementById("excel-options-container").style.display = isExcel ? "grid" : "none";

  renderFormatButtons("conv-format-icons", info.targets || [], "conv-format-title", "conv-format-desc");
}

function collectConversionOptions() {
  const sess = currentSession();
  const isBatchImg = sess.batchFiles.length > 1 && state.converterMode === "images";
  const isBatchFiles = sess.batchFiles.length > 1 && state.converterMode === "files";
  const qSlider = document.getElementById(isBatchImg ? "batch-img-quality-slider" : "img-quality-slider");
  const quality = qSlider ? parseInt(qSlider.value, 10) || 80 : 80;
  return {
    auto_fit: Boolean(document.getElementById(isBatchFiles ? "batch-excel-autofit-check" : "excel-autofit-check")?.checked),
    orientation: document.getElementById(isBatchFiles ? "batch-excel-orientation-select" : "excel-orientation-select")?.value || "auto",
    quality,
    strip_exif: document.getElementById(isBatchImg ? "batch-img-strip-exif-check" : "img-strip-exif-check")?.checked ?? true,
    preserve_srgb: document.getElementById(isBatchImg ? "batch-img-preserve-srgb-check" : "img-preserve-srgb-check")?.checked ?? true,
  };
}

function appendConsoleLine(msg) {
  const box = document.getElementById("conv-live-console");
  if (!box) return;
  const ts = new Date().toLocaleTimeString("es-ES", { hour12: false });
  box.textContent += `\n[${ts}] ${msg}`;
  box.scrollTop = box.scrollHeight;
}

let batchStartMs = 0;

function formatElapsed(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const mm = String(Math.floor(s / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}

function showLiveProgress(files) {
  batchStartMs = Date.now();
  const live = document.getElementById("conv-live-progress");
  const cardEl = document.getElementById("conv-card");
  const batchEl = document.getElementById("conv-batch-card");
  const compEl = document.getElementById("conv-completed-view");
  if (cardEl) cardEl.style.display = "none";
  if (batchEl) batchEl.style.display = "none";
  if (compEl) compEl.style.display = "none";
  if (!live) return;
  live.style.display = "flex";
  const badgeEl = document.getElementById("topbar-badge");
  if (badgeEl) badgeEl.textContent = files.length > 1 ? "PROCESANDO LOTE" : "PROCESANDO";
  const countBadge = document.getElementById("conv-live-count-badge");
  if (countBadge) countBadge.textContent = `${files.length} ELEMENTO${files.length === 1 ? "" : "S"}`;
  const metaEl = document.getElementById("conv-progress-meta");
  if (metaEl) metaEl.textContent = `Tiempo: 00:00 · ${state.settings?.max_threads || 4} hilos CPU · Motor local`;
  const box = document.getElementById("conv-live-console");
  if (box) box.textContent = `[INFO] Inicializando worker pool local (${state.settings?.max_threads || 4} hilos CPU).`;
  const queueEl = document.getElementById("conv-live-queue");
  const fmt = (currentSession().selectedFormat || "").toUpperCase();
  if (queueEl) {
    clearEl(queueEl);
    for (const f of files) {
      queueEl.appendChild(
        el("div", { className: "divide-row", dataset: { queueName: f.name || f.path } }, [
          el("div", { style: "display: flex; align-items: center; gap: 10px; min-width: 0;" }, [
            createThemeIcon("procesando", "theme-icon-sm", "En cola"),
            el("span", { className: "file-name", text: `${f.name || f.path}${fmt ? ` → ${fmt}` : ""}` }),
          ]),
          el("span", { className: "mono-badge", text: "EN COLA" }),
        ])
      );
    }
  }
}

function showCompletedView({ okCount, errCount, outputDir, outputs = [] }) {
  const live = document.getElementById("conv-live-progress");
  const cardEl = document.getElementById("conv-card");
  const batchEl = document.getElementById("conv-batch-card");
  const compEl = document.getElementById("conv-completed-view");
  if (live) live.style.display = "none";
  if (cardEl) cardEl.style.display = "none";
  if (batchEl) batchEl.style.display = "none";
  if (!compEl) return;

  compEl.style.display = "flex";
  const total = okCount + errCount;
  const elapsed = batchStartMs ? formatElapsed(Date.now() - batchStartMs) : "00:01";
  const badgeEl = document.getElementById("topbar-badge");
  if (badgeEl) badgeEl.textContent = total > 1 ? "LOTE COMPLETADO" : "COMPLETADO";
  document.getElementById("conv-completed-title").textContent = `Conversión completada (${okCount} de ${total} archivo${total === 1 ? "" : "s"})`;
  document.getElementById("conv-completed-subtitle").textContent = `Tiempo total: ${elapsed} · ${errCount} errores · ${state.settings?.max_threads || 4} hilos CPU · ${outputDir || "Documentos\\DocForge"}`;
  const listTitle = document.getElementById("conv-completed-list-title");
  if (listTitle) listTitle.textContent = `ARCHIVOS PROCESADOS (${outputs.length})`;

  const listEl = document.getElementById("conv-completed-list");
  clearEl(listEl);
  const bridge = api();
  for (const outPath of outputs) {
    const name = outPath.split(/[\\/]/).pop() || outPath;
    const ext = (name.split(".").pop() || "").toLowerCase();
    const fmtIcon = FORMAT_THEME_ICONS[ext];
    listEl.appendChild(
      el("div", { className: "divide-row" }, [
        el("div", { style: "display: flex; align-items: center; gap: 10px; min-width: 0;" }, [
          fmtIcon ? createThemeIcon(fmtIcon, "theme-icon-sm", ext.toUpperCase()) : createThemeIcon("completado", "theme-icon-sm", "OK"),
          el("span", { className: "file-name", text: name, style: "font-family: var(--font-mono); font-size: 12px;" }),
        ]),
        el("div", { style: "display: flex; align-items: center; gap: 10px; flex-shrink: 0;" }, [
          el("span", { className: "mono-badge", text: "COMPLETADO", style: "color: var(--primary);" }),
          el("div", { style: "display: flex; gap: 6px;" }, [
            el("button", { type: "button", className: "btn-secondary", text: "Abrir", onclick: () => bridge?.open_file(outPath) }),
            el("button", { type: "button", className: "btn-secondary", text: "Carpeta", onclick: () => bridge?.open_folder(outPath) }),
          ]),
        ]),
      ])
    );
  }

  const liveConsole = document.getElementById("conv-live-console");
  const compConsole = document.getElementById("conv-completed-console");
  const evBadge = document.getElementById("conv-completed-events-badge");
  if (compConsole) {
    const baseText = liveConsole ? liveConsole.textContent : "";
    const doneLine = `\n[${new Date().toLocaleTimeString("es-ES", { hour12: false })}] DONE: Lote finalizado (${okCount}/${total}). 0 bytes enviados a la red.`;
    compConsole.textContent = `${baseText}${doneLine}`.trim();
    if (evBadge) {
      const lines = compConsole.textContent.split("\n").filter(Boolean).length;
      evBadge.textContent = `stdout · ${lines} eventos`;
    }
  }

  const openOutBtn = document.getElementById("conv-open-out-btn");
  if (openOutBtn) {
    openOutBtn.onclick = () => {
      if (outputDir) bridge?.open_folder(outputDir);
    };
  }
}

async function showBatchView(files) {
  const bridge = api();
  const sess = currentSession();
  sess.singleFile = null;
  sess.batchFiles = files;

  document.getElementById("conv-dropzone").style.display = "none";
  const cardEl = document.getElementById("conv-card");
  cardEl.style.display = "none";
  cardEl.classList.remove("is-img-mode");
  const liveEl = document.getElementById("conv-live-progress");
  const compEl = document.getElementById("conv-completed-view");
  if (liveEl) liveEl.style.display = "none";
  if (compEl) compEl.style.display = "none";
  updateSupportedStrip(false, state.converterMode);
  document.getElementById("conv-batch-card").style.display = "flex";
  document.getElementById("conv-status-banner").className = "status-banner";
  document.getElementById("conv-batch-count").textContent = `${files.length} archivos seleccionados`;
  const badgeEl = document.getElementById("topbar-badge");
  if (badgeEl) badgeEl.textContent = "MODO LOTE";
  const hasExcel = files.some((f) => ["xlsx", "xls"].includes((f.ext || "").toLowerCase()));
  const batchExcel = document.getElementById("batch-excel-options");
  const batchImg = document.getElementById("batch-img-options");
  if (batchExcel) batchExcel.style.display = hasExcel && state.converterMode === "files" ? "grid" : "none";
  if (batchImg) batchImg.style.display = state.converterMode === "images" ? "grid" : "none";

  const listEl = document.getElementById("batch-files-preview");
  clearEl(listEl);
  const observer = getThumbObserver();

  for (const f of files) {
    const thumbSlot = el("div", {
      className: "batch-thumb-slot",
      dataset: { filePath: f.path },
      text: (f.ext || "?").toUpperCase().slice(0, 4),
    });
    if (f.thumbnail) {
      clearEl(thumbSlot);
      thumbSlot.appendChild(el("img", { src: f.thumbnail, alt: "" }));
      thumbSlot.dataset.loaded = "1";
    } else {
      observer.observe(thumbSlot);
    }

    const row = el("div", { className: "batch-row" }, [
      el("div", { className: "batch-row-left" }, [
        thumbSlot,
        el("div", { style: "min-width: 0;" }, [
          el("div", { className: "file-name", text: f.name, style: "max-width: 440px;" }),
          el("div", { className: "file-size", text: f.size }),
        ]),
      ]),
      el("button", {
        type: "button",
        className: "btn-secondary btn-danger-pill",
        text: "✕",
        "aria-label": `Quitar ${f.name}`,
        onclick: () => {
          sess.batchFiles = sess.batchFiles.filter((item) => item.path !== f.path);
          if (sess.batchFiles.length === 0) {
            clearConverterSelection();
          } else if (sess.batchFiles.length === 1) {
            showSingleView(sess.batchFiles[0]);
          } else {
            showBatchView(sess.batchFiles);
          }
        },
      }),
    ]);
    listEl.appendChild(row);
  }

  if (bridge) {
    const common = await bridge.get_common_target_formats(files.map((x) => x.path));
    renderFormatButtons("conv-batch-format-icons", common, "conv-batch-format-title", "conv-batch-format-desc");
  }
}

export async function routeDetailsToConverter(details) {
  if (!details || details.length === 0) return;

  const imgCount = details.filter((d) => isImageExtension(d.ext)).length;
  const allImages = imgCount === details.length;
  const mixed = imgCount > 0 && imgCount < details.length;

  const targetMode = allImages ? "images" : "files";
  const targetNav = targetMode === "images" ? "converter-images" : "converter-files";

  if (state.activeNav !== targetNav && navSwitcher) {
    navSwitcher(targetNav);
  } else {
    state.converterMode = targetMode;
  }

  if (mixed) {
    showToast("Lote mixto: mostrando formatos compatibles en común.", "info");
  }

  if (details.length === 1) {
    showSingleView(details[0]);
  } else {
    await showBatchView(details);
  }
}

export async function handleDroppedConverterPaths(rawPaths) {
  const bridge = api();
  if (!bridge || !rawPaths || rawPaths.length === 0) return;
  const expanded = await bridge.expand_dropped_paths(rawPaths);
  if (!expanded || expanded.length === 0) {
    showToast("No se encontraron archivos válidos.", "warning");
    return;
  }
  const details = await bridge.load_files_from_paths(expanded);
  await routeDetailsToConverter(details);
}

export function initConverter() {
  window.onBatchProgressUpdate = (curr, total, name) => {
    const fill = document.getElementById("conv-progress-fill");
    const label = document.getElementById("conv-progress-label");
    const track = document.getElementById("conv-progress-track");
    const pct = document.getElementById("conv-progress-pct");
    if (!fill || !label || !track) return;

    track.classList.remove("indeterminate");
    const ratio = total > 0 ? Math.min(1, curr / total) : 0;
    fill.style.transform = `scaleX(${ratio})`;
    if (pct) pct.textContent = `${Math.round(ratio * 100)}%`;
    label.textContent = name ? `Procesando (${curr}/${total}): ${name}` : `Completado: ${curr}/${total}`;
    if (name) appendConsoleLine(`Procesando (${curr}/${total}): ${name}`);
    const metaEl = document.getElementById("conv-progress-meta");
    if (metaEl && batchStartMs) {
      metaEl.textContent = `Tiempo: ${formatElapsed(Date.now() - batchStartMs)} · ${state.settings?.max_threads || 4} hilos CPU · Motor local`;
    }
    const rows = document.querySelectorAll("#conv-live-queue .divide-row");
    rows.forEach((row, idx) => {
      const badge = row.querySelector(".mono-badge");
      if (!badge) return;
      if (idx < curr) {
        badge.textContent = "COMPLETADO";
        badge.style.color = "var(--success)";
      } else if (idx === curr) {
        badge.textContent = "PROCESANDO";
        badge.style.color = "var(--primary)";
      }
    });
  };

  document.getElementById("conv-live-cancel-btn")?.addEventListener("click", async () => {
    const bridge = api();
    if (bridge) {
      await bridge.cancel_current_task();
      appendConsoleLine("Operación cancelada por el usuario.");
      showToast("Cancelando operación...", "warning");
    }
  });

  document.getElementById("conv-new-btn")?.addEventListener("click", clearConverterSelection);

  document.getElementById("batch-img-quality-slider")?.addEventListener("input", (e) => {
    const v = document.getElementById("batch-img-quality-val");
    if (v) v.textContent = `${e.target.value}%`;
  });

  document.getElementById("conv-dropzone").addEventListener("click", async (e) => {
    if (e.target.closest("#conv-paste-btn")) return;
    const bridge = api();
    if (!bridge) return;
    const files = await bridge.select_batch_files(state.converterMode);
    await routeDetailsToConverter(files);
  });

  const handlePasteClipboard = async () => {
    const bridge = api();
    if (!bridge || !bridge.paste_clipboard_image) return;
    const res = await bridge.paste_clipboard_image();
    if (res && res.status === "ok" && res.files && res.files.length > 0) {
      await routeDetailsToConverter(res.files);
      showToast("Imagen pegada desde el portapapeles.", "success");
    } else {
      showToast((res && res.message) || "No hay imagen en el portapapeles.", "info");
    }
  };

  document.getElementById("conv-paste-btn")?.addEventListener("click", async (e) => {
    e.stopPropagation();
    await handlePasteClipboard();
  });

  document.addEventListener("keydown", async (e) => {
    if (e.ctrlKey && e.key.toLowerCase() === "v" && state.activeNav === "converter-images") {
      if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
      await handlePasteClipboard();
    }
  });

  document.getElementById("conv-change-btn").addEventListener("click", async () => {
    const bridge = api();
    if (!bridge) return;
    const f = state.converterMode === "images" ? await bridge.select_image_file() : await bridge.select_file();
    if (f) await routeDetailsToConverter([f]);
  });

  document.getElementById("conv-clear-btn").addEventListener("click", clearConverterSelection);
  document.getElementById("conv-batch-clear-btn").addEventListener("click", clearConverterSelection);

  document.getElementById("conv-start-btn").addEventListener("click", async () => {
    const bridge = api();
    const sess = currentSession();
    if (!bridge || !sess.singleFile || !sess.selectedFormat) return;
    const btn = document.getElementById("conv-start-btn");
    const banner = document.getElementById("conv-status-banner");
    const track = document.getElementById("conv-progress-track");
    const label = document.getElementById("conv-progress-label");

    btn.disabled = true;
    showLiveProgress([sess.singleFile]);
    if (track) track.classList.add("indeterminate");
    if (label) label.textContent = `Convirtiendo ${sess.singleFile.name}...`;
    appendConsoleLine(`Iniciando conversión hacia ${sess.selectedFormat.toUpperCase()}...`);
    banner.className = "status-banner";

    const options = collectConversionOptions();
    const res = await bridge.convert_file(sess.singleFile.path, sess.selectedFormat, null, options);
    btn.disabled = false;
    if (track) track.classList.remove("indeterminate");

    clearEl(banner);
    if (res && res.status === "ok") {
      showToast("Conversión completada.", "success");
      refreshHistoryUI();
      const outDir = res.output_path.replace(/[\\/][^\\/]+$/, "");
      showCompletedView({
        okCount: 1,
        errCount: 0,
        outputDir: outDir,
        outputs: res.outputs || [res.output_path],
      });
      if (document.getElementById("conv-open-folder-check")?.checked) {
        bridge.open_folder(res.output_path);
      }
    } else {
      const live = document.getElementById("conv-live-progress");
      if (live) live.style.display = "none";
      const cardEl = document.getElementById("conv-card");
      if (cardEl) cardEl.style.display = isImageExtension((sess.singleFile.ext || "").toLowerCase()) ? "grid" : "flex";
      const errMsg = (res && res.message) || "Error al convertir.";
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
                  code: "ERR_CONVERSION_FAILED",
                  file: sess.singleFile?.name || "--",
                  engine: "DocForge Converter Engine",
                  path: sess.singleFile?.path || "--",
                  trace: errMsg,
                  onRetry: () => btn.click(),
                },
              })
            ),
        })
      );
    }
  });

  document.getElementById("conv-batch-start-btn").addEventListener("click", async () => {
    const bridge = api();
    const sess = currentSession();
    if (!bridge || sess.batchFiles.length === 0 || !sess.selectedFormat) {
      showToast("Selecciona un formato de destino compatible.", "warning");
      return;
    }
    const startBtn = document.getElementById("conv-batch-start-btn");
    const cancelBtn = document.getElementById("conv-batch-cancel-btn");
    const banner = document.getElementById("conv-status-banner");

    sess.isBatchRunning = true;
    startBtn.disabled = true;
    cancelBtn.style.display = "inline-flex";
    banner.className = "status-banner";
    showLiveProgress(sess.batchFiles);
    window.onBatchProgressUpdate(0, sess.batchFiles.length, "Iniciando lote...");

    const res = await bridge.convert_batch(
      sess.batchFiles.map((f) => f.path),
      sess.selectedFormat,
      null,
      collectConversionOptions()
    );

    sess.isBatchRunning = false;
    startBtn.disabled = false;
    cancelBtn.style.display = "none";

    clearEl(banner);
    if (res && res.status === "ok") {
      showToast(`Lote procesado (${res.completed}/${res.total}).`, res.failed > 0 ? "warning" : "success");
      refreshHistoryUI();
      const outFiles = (res.results || []).filter((r) => r.success && r.output).map((r) => r.output);
      showCompletedView({
        okCount: res.completed || 0,
        errCount: res.failed || 0,
        outputDir: res.output_dir,
        outputs: outFiles,
      });
      if (document.getElementById("conv-batch-open-folder-check")?.checked && res.output_dir) {
        bridge.open_folder(res.output_dir);
      }
    } else {
      const live = document.getElementById("conv-live-progress");
      if (live) live.style.display = "none";
      document.getElementById("conv-batch-card").style.display = "flex";
      const errMsg = (res && res.message) || "Error al procesar el lote.";
      banner.className = "status-banner error";
      banner.appendChild(createThemeIcon("error", "theme-icon-sm", "Error"));
      banner.appendChild(el("span", { text: errMsg }));
      showToast(errMsg, "error");
    }
  });

  document.getElementById("conv-batch-cancel-btn").addEventListener("click", async () => {
    const bridge = api();
    if (bridge) {
      await bridge.cancel_current_task();
      showToast("Cancelando lote...", "warning");
    }
  });

  document.getElementById("ai-remove-bg-btn").addEventListener("click", async () => {
    const bridge = api();
    const sess = currentSession();
    if (!bridge || !sess.singleFile) return;
    const btn = document.getElementById("ai-remove-bg-btn");
    btn.disabled = true;
    showToast("Quitando fondo con IA localmente...", "info");
    const res = await bridge.remove_image_bg(sess.singleFile.path);
    btn.disabled = false;
    if (res && res.status === "ok") {
      showToast(`PNG transparente guardado: ${res.output_path}`, "success", 4500);
      refreshHistoryUI();
      if (document.getElementById("conv-open-folder-check")?.checked) {
        bridge.open_folder(res.output_path);
      }
    } else {
      showToast((res && res.message) || "Error en remoción de fondo.", "error");
    }
  });

  document.getElementById("img-quality-slider")?.addEventListener("input", (e) => {
    const valEl = document.getElementById("img-quality-val");
    if (valEl) valEl.textContent = `${e.target.value}%`;
  });

  document.getElementById("img-compress-btn").addEventListener("click", async () => {
    const bridge = api();
    const sess = currentSession();
    if (!bridge || !sess.singleFile) return;
    const btn = document.getElementById("img-compress-btn");
    const val = document.getElementById("img-target-size-select").value;
    const targetKb = val === "none" ? null : parseInt(val, 10);
    const opts = collectConversionOptions();
    if (btn) btn.disabled = true;
    try {
      const res = await bridge.compress_image(
        sess.singleFile.path,
        targetKb,
        opts.quality,
        null,
        opts.strip_exif,
        opts.preserve_srgb
      );
      if (res && res.status === "ok") {
        showToast(`Imagen comprimida en: ${res.output_path}`, "success", 4500);
        refreshHistoryUI();
        if (document.getElementById("conv-open-folder-check")?.checked) {
          bridge.open_folder(res.output_path);
        }
      } else {
        showToast((res && res.message) || "Error al comprimir.", "error");
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  });
}
