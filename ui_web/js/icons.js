/**
 * Metadatos sobrios y re-exportación del catálogo vectorial SVG oficial de DocForge
 * (Grafito Mate de Oficina — extraído del Kit 00A de Google Stitch).
 */

export {
  BRAND_SVGS,
  FORMAT_SVGS,
  PDF_TOOL_SVGS,
  UI_SVGS,
  getFormatSvg,
  getPdfToolSvg,
  getUiSvg,
} from "./svg_catalog.js";

export const FORMAT_META = {
  pdf: { label: "PDF", subtitle: "Documento PDF", desc: "Conserva tipografías y maquetación.", folder: "pdf", color: "#B91C1C" },
  docx: { label: "DOCX", subtitle: "Documento Word", desc: "Documento editable para Office.", folder: "docx", color: "#2563EB" },
  xlsx: { label: "XLSX", subtitle: "Hoja de cálculo", desc: "Libro Excel moderno (.xlsx).", folder: "xlsx", color: "#15803D" },
  xls: { label: "XLS", subtitle: "Excel 97–2003", desc: "Libro Excel compatible.", folder: "xls", color: "#166534" },
  pptx: { label: "PPTX", subtitle: "Presentación", desc: "Diapositivas PowerPoint (.pptx).", folder: "pptx", color: "#C2410C" },
  ppt: { label: "PPT", subtitle: "PowerPoint 97–2003", desc: "Presentación compatible.", folder: "ppt", color: "#9A3412" },
  txt: { label: "TXT", subtitle: "Texto plano", desc: "Texto UTF-8 sin formato.", folder: "txt", color: "#475569" },
  png: { label: "PNG", subtitle: "Sin pérdida", desc: "Imagen nítida con transparencia.", folder: "png", color: "#0F766E" },
  jpg: { label: "JPG", subtitle: "Imagen ligera", desc: "Fotografía comprimida estándar.", folder: "jpg", color: "#B45309" },
  jpeg: { label: "JPEG", subtitle: "Imagen ligera", desc: "Fotografía comprimida estándar.", folder: "jpg", color: "#B45309" },
  webp: { label: "WEBP", subtitle: "Web ligera", desc: "Compresión moderna con alfa.", folder: "webp", color: "#0369A1" },
  heic: { label: "HEIC", subtitle: "Alta eficiencia", desc: "Formato nativo de cámara móvil.", folder: "heic", color: "#1E40AF" },
  bmp: { label: "BMP", subtitle: "Mapa de bits", desc: "Imagen sin compresión.", folder: "bmp", color: "#52525B" },
  ico: { label: "ICO", subtitle: "Icono Windows", desc: "Icono multi-resolución 16–256px.", folder: "ico", color: "#0E7490" },
  tiff: { label: "TIFF", subtitle: "Archivo / imprenta", desc: "Imagen de archivo de alta fidelidad.", folder: "tiff", color: "#3F6212" },
};

export const PDF_TOOLS_META = {
  merge: { label: "Unir PDFs", badge: "UNIR", icon: "merge", desc: "Combina dos o más documentos PDF en un solo archivo ordenado." },
  split: { label: "Dividir PDF", badge: "DIVIDIR", icon: "split", desc: "Extrae un rango de páginas o separa cada página en un archivo." },
  compress: { label: "Comprimir PDF", badge: "PESO", icon: "compress", desc: "Reduce el peso del PDF ajustando resolución y compresión." },
  extract: { label: "Extraer Fotos", badge: "IMÁGENES", icon: "extract", desc: "Extrae todas las imágenes incrustadas dentro del documento PDF." },
  rotate: { label: "Rotar y Reordenar", badge: "PÁGINAS", icon: "rotate", desc: "Gira todas las páginas del PDF 90°, 180° o 270°." },
  watermark: { label: "Marca de Agua", badge: "SELLO", icon: "watermark", desc: "Estampa un texto diagonal semitransparente sobre cada página." },
  sign: { label: "Firmar PDF", badge: "FIRMA", icon: "sign", desc: "Inserta una imagen de firma en la posición elegida del documento." },
  security: { label: "Proteger / Desbloquear", badge: "AES-256", icon: "security", desc: "Protege con cifrado AES-256 o desbloquea un PDF con clave." },
  ocr: { label: "OCR Local", badge: "OCR", icon: "ocr", desc: "Reconoce texto en PDFs escaneados y exporta a TXT, DOCX o PDF buscable." },
};
