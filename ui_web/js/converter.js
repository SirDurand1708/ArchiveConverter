/** Controlador unificado para "Convertir Archivos" y "Convertir IMG" con auto-enrutamiento por tipo. */

import { api, currentSession, isImageExtension, state } from "./state.js";
import { clearEl, createSvgFromStatic, el, showToast } from "./dom_utils.js";
import { FORMAT_META, getFormatSvg } from "./icons.js";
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

  for (const fmt of targets) {
    const meta = FORMAT_META[fmt] || { label: fmt.toUpperCase(), desc: "" };
    const isActive = fmt === sess.selectedFormat;
    const btn = el("button", {
      type: "button",
      className: `icon-btn${isActive ? " active" : ""}`,
      "aria-label": meta.label,
      "aria-pressed": isActive ? "true" : "false",
      dataset: { tooltip: meta.label, format: fmt },
      onclick: () => {
        sess.selectedFormat = fmt;
        for (const child of container.querySelectorAll(".icon-btn")) {
          const active = child.dataset.format === fmt;
          child.classList.toggle("active", active);
          child.setAttribute("aria-pressed", active ? "true" : "false");
        }
        updateHeader(fmt);
      },
    });
    btn.appendChild(createSvgFromStatic(getFormatSvg(fmt)));
    container.appendChild(btn);
  }
}

export async function renderConverterMode() {
  const mode = state.converterMode;
  const copy = MODE_COPY[mode] || MODE_COPY.files;
  const sess = currentSession();

  document.getElementById("conv-view-title").textContent = copy.title;
  document.getElementById("conv-view-subtitle").textContent = copy.subtitle;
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
    document.getElementById("conv-card").style.display = "none";
    document.getElementById("conv-batch-card").style.display = "none";
    document.getElementById("conv-progress-wrap").classList.remove("active");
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
  document.getElementById("conv-card").style.display = "flex";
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

  const ext = (info.ext || "").toLowerCase();
  const isImg = isImageExtension(ext);
  const isExcel = ["xlsx", "xls"].includes(ext);
  document.getElementById("ai-remove-bg-container").style.display = isImg ? "block" : "none";
  document.getElementById("image-compress-container").style.display = isImg ? "block" : "none";
  document.getElementById("excel-options-container").style.display = isExcel ? "block" : "none";

  renderFormatButtons("conv-format-icons", info.targets || [], "conv-format-title", "conv-format-desc");
}

async function showBatchView(files) {
  const bridge = api();
  const sess = currentSession();
  sess.singleFile = null;
  sess.batchFiles = files;

  document.getElementById("conv-dropzone").style.display = "none";
  document.getElementById("conv-card").style.display = "none";
  document.getElementById("conv-batch-card").style.display = "flex";
  document.getElementById("conv-status-banner").className = "status-banner";
  document.getElementById("conv-batch-count").textContent = `${files.length} archivos seleccionados`;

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
    const wrap = document.getElementById("conv-progress-wrap");
    const fill = document.getElementById("conv-progress-fill");
    const label = document.getElementById("conv-progress-label");
    const track = document.getElementById("conv-progress-track");
    if (!wrap || !fill || !label || !track) return;

    wrap.classList.add("active");
    track.classList.remove("indeterminate");
    const ratio = total > 0 ? Math.min(1, curr / total) : 0;
    fill.style.transform = `scaleX(${ratio})`;
    label.textContent = name ? `Procesando (${curr}/${total}): ${name}` : `Completado: ${curr}/${total}`;
  };

  document.getElementById("conv-dropzone").addEventListener("click", async () => {
    const bridge = api();
    if (!bridge) return;
    const files = await bridge.select_batch_files(state.converterMode);
    await routeDetailsToConverter(files);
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
    const wrap = document.getElementById("conv-progress-wrap");
    const track = document.getElementById("conv-progress-track");
    const label = document.getElementById("conv-progress-label");

    btn.disabled = true;
    wrap.classList.add("active");
    track.classList.add("indeterminate");
    label.textContent = "Convirtiendo archivo...";
    banner.className = "status-banner";

    const options = {
      auto_fit: document.getElementById("excel-autofit-check").checked,
      orientation: document.getElementById("excel-orientation-select").value,
    };

    const res = await bridge.convert_file(sess.singleFile.path, sess.selectedFormat, null, options);
    btn.disabled = false;
    wrap.classList.remove("active");
    track.classList.remove("indeterminate");

    clearEl(banner);
    if (res && res.status === "ok") {
      banner.className = "status-banner success";
      banner.appendChild(el("span", { text: `Guardado en: ${res.output_path}` }));
      banner.appendChild(
        el("button", {
          type: "button",
          className: "btn-secondary",
          text: "Abrir carpeta",
          onclick: () => bridge.open_folder(res.output_path),
        })
      );
      showToast("Conversión completada.", "success");
      refreshHistoryUI();
    } else {
      banner.className = "status-banner error";
      banner.appendChild(el("span", { text: (res && res.message) || "Error al convertir." }));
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
    window.onBatchProgressUpdate(0, sess.batchFiles.length, "Iniciando lote...");

    const res = await bridge.convert_batch(
      sess.batchFiles.map((f) => f.path),
      sess.selectedFormat
    );

    sess.isBatchRunning = false;
    startBtn.disabled = false;
    cancelBtn.style.display = "none";

    clearEl(banner);
    if (res && res.status === "ok") {
      banner.className = res.failed > 0 ? "status-banner error" : "status-banner success";
      banner.appendChild(
        el("span", {
          text: `Lote finalizado: ${res.completed} completados, ${res.failed} fallidos. Destino: ${res.output_dir}`,
        })
      );
      banner.appendChild(
        el("button", {
          type: "button",
          className: "btn-secondary",
          text: "Abrir carpeta",
          onclick: () => bridge.open_folder(res.output_dir),
        })
      );
      showToast(`Lote procesado (${res.completed}/${res.total}).`, res.failed > 0 ? "warning" : "success");
      refreshHistoryUI();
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
    } else {
      showToast((res && res.message) || "Error en remoción de fondo.", "error");
    }
  });

  document.getElementById("img-compress-btn").addEventListener("click", async () => {
    const bridge = api();
    const sess = currentSession();
    if (!bridge || !sess.singleFile) return;
    const val = document.getElementById("img-target-size-select").value;
    const targetKb = val === "none" ? null : parseInt(val, 10);
    const res = await bridge.compress_image(sess.singleFile.path, targetKb);
    if (res && res.status === "ok") {
      showToast(`Imagen comprimida en: ${res.output_path}`, "success", 4500);
      refreshHistoryUI();
    } else {
      showToast((res && res.message) || "Error al comprimir.", "error");
    }
  });
}
