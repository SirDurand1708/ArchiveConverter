/** Logos SVG a color planos (sin colisiones de IDs) para formatos de salida y las 9 herramientas PDF. */

export const FORMAT_THEME_ICONS = {
  pdf: "fmt_pdf.svg",
  docx: "fmt_docx.svg",
  xlsx: "fmt_xlsx.svg",
  pptx: "fmt_pptx.svg",
  txt: "fmt_txt.svg",
  png: "fmt_png.svg",
  jpg: "fmt_jpg.svg",
  jpeg: "fmt_jpg.svg",
  webp: "fmt_webp.svg",
  bmp: "fmt_bmp.svg",
  ico: "fmt_ico.svg",
  tiff: "fmt_tiff.svg",
};

export const FORMAT_PNG_ICONS = {
  pdf: "assets/icons/pdf.png",
  docx: "assets/icons/docx.png",
  png: "assets/icons/png.png",
  jpg: "assets/icons/jpg.png",
  jpeg: "assets/icons/jpg.png",
  webp: "assets/icons/webp.png",
  bmp: "assets/icons/bmp.png",
  ico: "assets/icons/ico.png",
  xlsx: "assets/icons/xlsx.png",
  pptx: "assets/icons/pptx.png",
};

export const FORMAT_META = {
  pdf: { label: "PDF (.pdf)", subtitle: "Estándar ISO", desc: "Conserva tipografías, vectores y maquetación compatible con cualquier lector.", color: "#ef4444", bg: "rgba(239,68,68,0.14)", foot: "VECTORIAL / UNIVERSAL" },
  docx: { label: "Word (.docx)", subtitle: "Editable Office", desc: "Reconstrucción estructural editable con párrafos, tablas y estilos.", color: "#2563eb", bg: "rgba(37,99,235,0.15)", foot: "ESTRUCTURAL" },
  png: { label: "PNG (.png)", subtitle: "Lossless Alpha", desc: "Máxima nitidez píxel a píxel con transparencia alfa sin pérdida.", color: "#8b5cf6", bg: "rgba(139,92,246,0.15)", foot: "CANAL ALFA 32-BIT" },
  jpg: { label: "JPG (.jpg)", subtitle: "Fotografía Rápida", desc: "Gráficos rasterizados de alta resolución optimizados para web y peso ligero.", color: "#ec4899", bg: "rgba(236,72,153,0.15)", foot: "COMPRIMIDO" },
  jpeg: { label: "JPEG (.jpeg)", subtitle: "Fotografía Rápida", desc: "Imagen fotográfica comprimida compatible universalmente.", color: "#f43f5e", bg: "rgba(244,63,94,0.15)", foot: "COMPRIMIDO" },
  webp: { label: "WebP (.webp)", subtitle: "Ultra Rápido", desc: "Formato web moderno con excelente compresión y soporte de transparencia.", color: "#10b981", bg: "rgba(16,185,129,0.15)", foot: "MODERNO WEB" },
  bmp: { label: "BMP (.bmp)", subtitle: "Sin Compresión", desc: "Mapa de bits puro sin pérdida ni compresión para edición directa.", color: "#f59e0b", bg: "rgba(245,158,11,0.15)", foot: "MAPA DE BITS" },
  tiff: { label: "TIFF (.tiff)", subtitle: "Imprenta / Archivo", desc: "Imagen de archivo profesional de alta fidelidad.", color: "#06b6d4", bg: "rgba(6,182,212,0.15)", foot: "ALTA FIDELIDAD" },
  ico: { label: "ICO (.ico)", subtitle: "Favicon Multi", desc: "Icono de aplicación Windows multi-resolución (16px a 256px).", color: "#3b82f6", bg: "rgba(59,130,246,0.15)", foot: "MULTI-TAMAÑO" },
  txt: { label: "Texto (.txt)", subtitle: "Texto Puro", desc: "Extrae únicamente el texto plano limpio en codificación UTF-8.", color: "#94a3b8", bg: "rgba(148,163,184,0.16)", foot: "UTF-8 PURO" },
};

export const PDF_TOOLS_META = {
  merge: { label: "Unir PDFs", badge: "UNIR / LOTE", icon: "unir_pdf", desc: "Combina dos o más documentos PDF en un solo archivo ordenado." },
  split: { label: "Dividir PDF", badge: "RANGOS / PÁGINAS", icon: "dividir_pdf", desc: "Extrae un rango de páginas o separa cada página en un archivo." },
  compress: { label: "Comprimir PDF", badge: "REDUCCIÓN LOCAL", icon: "comprimir_pdf", desc: "Reduce el peso del PDF ajustando resolución y compresión." },
  extract: { label: "Extraer Fotos", badge: "EXTRACCIÓN", icon: "extraer_fotos", desc: "Extrae todas las imágenes incrustadas dentro del documento PDF." },
  rotate: { label: "Rotar y Reordenar", badge: "ESTRUCTURA", icon: "rotar_reordenar", desc: "Gira todas las páginas del PDF 90°, 180° o 270°." },
  watermark: { label: "Marca de Agua", badge: "SELLO / NUMERACIÓN", icon: "marca_agua", desc: "Estampa un texto diagonal semitransparente sobre cada página." },
  sign: { label: "Firmar PDF", badge: "FIRMA", icon: "firmar_pdf", desc: "Inserta una imagen de firma en la posición elegida del documento." },
  security: { label: "Proteger / Desbloquear", badge: "CIFRADO AES-256", icon: "proteger_desbloquear", desc: "Protege con cifrado AES-256 o desbloquea un PDF con clave." },
  ocr: { label: "OCR Local", badge: "OCR / TEXTO", icon: "ocr_local", desc: "Reconoce texto en PDFs escaneados usando RapidOCR sin conexión." },
};

export function getFormatSvg(fmt) {
  const key = (fmt || "").toLowerCase();
  const meta = FORMAT_META[key] || { color: "#64748b", bg: "rgba(100,116,139,0.15)" };
  const tag = key.toUpperCase().slice(0, 4);

  if (key === "pdf") {
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <rect x="4" y="2" width="24" height="28" rx="4" fill="${meta.bg}" stroke="${meta.color}" stroke-width="1.8"/>
      <path d="M18 2v6h6" stroke="${meta.color}" stroke-width="1.8" stroke-linejoin="round"/>
      <rect x="7" y="15" width="18" height="9" rx="2.5" fill="${meta.color}"/>
      <text x="16" y="21.5" text-anchor="middle" font-size="6.8" font-weight="800" fill="#ffffff" font-family="Segoe UI, sans-serif">PDF</text>
    </svg>`;
  }

  if (key === "docx") {
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <rect x="4" y="2" width="24" height="28" rx="4" fill="${meta.bg}" stroke="${meta.color}" stroke-width="1.8"/>
      <rect x="7" y="9" width="18" height="14" rx="3" fill="${meta.color}"/>
      <text x="16" y="19" text-anchor="middle" font-size="9.5" font-weight="800" fill="#ffffff" font-family="Segoe UI, sans-serif">W</text>
    </svg>`;
  }

  if (["png", "jpg", "jpeg", "webp", "bmp", "tiff", "ico"].includes(key)) {
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <rect x="3" y="4" width="26" height="24" rx="4" fill="${meta.bg}" stroke="${meta.color}" stroke-width="1.8"/>
      <circle cx="10.5" cy="11" r="2.2" fill="${meta.color}"/>
      <path d="M5 23l5.5-5.5 4 3.5 5-5.5 7.5 7.5" stroke="${meta.color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
      <rect x="7" y="19" width="18" height="7.5" rx="2" fill="${meta.color}"/>
      <text x="16" y="24.8" text-anchor="middle" font-size="5.6" font-weight="800" fill="#ffffff" font-family="Segoe UI, sans-serif">${tag}</text>
    </svg>`;
  }

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
    <rect x="4" y="2" width="24" height="28" rx="4" fill="${meta.bg}" stroke="${meta.color}" stroke-width="1.8"/>
    <line x1="9" y1="10" x2="23" y2="10" stroke="${meta.color}" stroke-width="2" stroke-linecap="round"/>
    <line x1="9" y1="15" x2="20" y2="15" stroke="${meta.color}" stroke-width="2" stroke-linecap="round"/>
    <rect x="7" y="19" width="18" height="8" rx="2" fill="${meta.color}"/>
    <text x="16" y="25" text-anchor="middle" font-size="5.8" font-weight="800" fill="#ffffff" font-family="Segoe UI, sans-serif">${tag}</text>
  </svg>`;
}

export function getPdfToolSvg(tool) {
  const icons = {
    merge: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <rect x="4" y="4" width="13" height="16" rx="2.5" fill="rgba(59,130,246,0.18)" stroke="#3b82f6" stroke-width="1.8"/>
      <rect x="15" y="12" width="13" height="16" rx="2.5" fill="rgba(16,185,129,0.22)" stroke="#10b981" stroke-width="1.8"/>
      <path d="M19 20h5M21.5 17.5v5" stroke="#10b981" stroke-width="2" stroke-linecap="round"/>
    </svg>`,
    split: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <circle cx="9" cy="9" r="3.5" fill="rgba(239,68,68,0.18)" stroke="#ef4444" stroke-width="1.8"/>
      <circle cx="9" cy="23" r="3.5" fill="rgba(239,68,68,0.18)" stroke="#ef4444" stroke-width="1.8"/>
      <path d="M26 7L12 20.5M18 17.5L26 25" stroke="#ef4444" stroke-width="2" stroke-linecap="round"/>
    </svg>`,
    compress: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <rect x="4" y="4" width="24" height="24" rx="5" fill="rgba(16,185,129,0.15)" stroke="#10b981" stroke-width="1.8"/>
      <path d="M7 25l7-7M14 23v-5H9M25 7l-7 7M18 9v5h5" stroke="#10b981" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>`,
    extract: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <rect x="4" y="5" width="24" height="22" rx="4" fill="rgba(139,92,246,0.16)" stroke="#8b5cf6" stroke-width="1.8"/>
      <circle cx="11.5" cy="12" r="2.3" fill="#8b5cf6"/>
      <path d="M6 23l6.5-6.5 4.5 4 4.5-5 5.5 7.5" stroke="#8b5cf6" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>`,
    rotate: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <circle cx="16" cy="16" r="11" fill="rgba(6,182,212,0.14)"/>
      <path d="M25 16a9 9 0 1 1-2.64-6.36L25 12" stroke="#06b6d4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M25 6v6h-6" stroke="#06b6d4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>`,
    watermark: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <path d="M16 4l7.5 7.5a10.6 10.6 0 1 1-15 0L16 4z" fill="rgba(14,165,233,0.18)" stroke="#0ea5e9" stroke-width="1.8" stroke-linejoin="round"/>
      <path d="M12.5 19.5c.8 1.4 2.1 2.2 3.5 2.2" stroke="#0ea5e9" stroke-width="1.8" stroke-linecap="round"/>
    </svg>`,
    sign: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <path d="M6 26h20" stroke="#f59e0b" stroke-width="2" stroke-linecap="round"/>
      <path d="M21 5.5a2.8 2.8 0 0 1 4 4L11.5 23 6 24.5 7.5 19 21 5.5z" fill="rgba(245,158,11,0.2)" stroke="#f59e0b" stroke-width="1.8" stroke-linejoin="round"/>
    </svg>`,
    security: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <rect x="6" y="14" width="20" height="14" rx="3.5" fill="rgba(249,115,22,0.18)" stroke="#f97316" stroke-width="1.8"/>
      <path d="M10.5 14v-3.5a5.5 5.5 0 0 1 11 0V14" stroke="#f97316" stroke-width="1.9" stroke-linecap="round"/>
      <circle cx="16" cy="21" r="2" fill="#f97316"/>
    </svg>`,
    ocr: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="none">
      <path d="M5 10V6h4M27 10V6h-4M5 22v4h4M27 22v4h-4" stroke="#ec4899" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      <rect x="8" y="10" width="16" height="12" rx="2" fill="rgba(236,72,153,0.14)"/>
      <line x1="8" y1="16" x2="24" y2="16" stroke="#ec4899" stroke-width="2" stroke-linecap="round"/>
    </svg>`,
  };
  return icons[tool] || icons.merge;
}
