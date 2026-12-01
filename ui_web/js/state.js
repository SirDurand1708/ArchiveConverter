/** Estado centralizado de la aplicación DocForge con sesiones independientes para Archivos e IMG. */

export const IMAGE_EXTS = new Set([
  "png",
  "jpg",
  "jpeg",
  "webp",
  "bmp",
  "tiff",
  "tif",
  "gif",
  "ico",
  "heic",
  "heif",
]);

export function isImageExtension(ext) {
  return IMAGE_EXTS.has(String(ext || "").toLowerCase().replace(/^\./, ""));
}

function createConverterSession() {
  return {
    singleFile: null,
    batchFiles: [],
    selectedFormat: null,
    isBatchRunning: false,
  };
}

export const state = {
  activeNav: "converter-files",
  converterMode: "files",
  sessions: {
    files: createConverterSession(),
    images: createConverterSession(),
  },

  activePdfTool: "merge",
  mergeFiles: [],
  pdfToolFiles: {
    split: null,
    compress: null,
    extract: null,
    rotate: null,
    watermark: null,
    sign: null,
    security: null,
    ocr: null,
  },
  signImageFile: null,

  settings: {
    theme: "dark",
    default_output_dir: null,
    organize_by_format: true,
    pdf_compression_mode: "balanced",
    recursive_folder_scan: true,
  },
};

export function currentSession() {
  return state.sessions[state.converterMode] || state.sessions.files;
}

export function api() {
  return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
}
