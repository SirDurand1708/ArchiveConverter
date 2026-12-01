/** Logos SVG a color planos (sin colisiones de IDs) para formatos de salida y las 9 herramientas PDF. */

export const FORMAT_META = {
  pdf: { label: "PDF (.pdf)", desc: "Documento portÃ¡til estÃ¡ndar", color: "#ef4444", bg: "rgba(239,68,68,0.14)" },
  docx: { label: "Word (.docx)", desc: "Documento editable Microsoft Word", color: "#2563eb", bg: "rgba(37,99,235,0.15)" },
  png: { label: "PNG (.png)", desc: "Imagen sin pÃ©rdida con transparencia", color: "#8b5cf6", bg: "rgba(139,92,246,0.15)" },
  jpg: { label: "JPG (.jpg)", desc: "Imagen fotogrÃ¡fica comprimida", color: "#ec4899", bg: "rgba(236,72,153,0.15)" },
  jpeg: { label: "JPEG (.jpeg)", desc: "Imagen fotogrÃ¡fica comprimida", color: "#f43f5e", bg: "rgba(244,63,94,0.15)" },
  webp: { label: "WebP (.webp)", desc: "Imagen web moderna de bajo peso", color: "#10b981", bg: "rgba(16,185,129,0.15)" },
  bmp: { label: "BMP (.bmp)", desc: "Mapa de bits sin compresiÃ³n", color: "#f59e0b", bg: "rgba(245,158,11,0.15)" },
  tiff: { label: "TIFF (.tiff)", desc: "Imagen de archivo / imprenta", color: "#06b6d4", bg: "rgba(6,182,212,0.15)" },
  ico: { label: "ICO (.ico)", desc: "Icono de aplicaciÃ³n Windows", color: "#3b82f6", bg: "rgba(59,130,246,0.15)" },
  txt: { label: "Texto (.txt)", desc: "Texto plano extraÃ­do", color: "#94a3b8", bg: "rgba(148,163,184,0.16)" },
};

export const PDF_TOOLS_META = {
  merge: { label: "Unir PDFs", desc: "Combina dos o mÃ¡s documentos PDF en un solo archivo ordenado." },
  split: { label: "Dividir PDF", desc: "Extrae un rango de pÃ¡ginas o separa cada pÃ¡gina en un archivo." },
  compress: { label: "Comprimir PDF", desc: "Reduce el peso del PDF ajustando resoluciÃ³n y compresiÃ³n." },
  extract: { label: "Extraer Fotos", desc: "Extrae todas las imÃ¡genes incrustadas dentro del documento PDF." },
  rotate: { label: "Rotar PÃ¡ginas", desc: "Gira todas las pÃ¡ginas del PDF 90Â°, 180Â° o 270Â°." },
  watermark: { label: "Marca de Agua", desc: "Estampa un texto diagonal semitransparente sobre cada pÃ¡gina." },
  sign: { label: "Firmar PDF", desc: "Inserta una imagen de firma en la posiciÃ³n elegida del documento." },
  security: { label: "Seguridad PDF", desc: "Protege con cifrado AES-256 o desbloquea un PDF con clave." },
  ocr: { label: "OCR Local", desc: "Reconoce texto en PDFs escaneados usando RapidOCR sin conexiÃ³n." },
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
