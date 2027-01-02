/** Utilidades seguras de construcción DOM (sin interpolación innerHTML con datos de usuario). */

import { getFormatSvg, getPdfToolSvg, getUiSvg } from "./svg_catalog.js";

export function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, val] of Object.entries(attrs)) {
    if (val === null || val === undefined) continue;
    if (key === "className") {
      node.className = String(val);
    } else if (key === "text") {
      node.textContent = String(val);
    } else if (key === "dataset" && typeof val === "object") {
      for (const [dk, dv] of Object.entries(val)) {
        if (dv !== undefined && dv !== null) {
          node.dataset[dk] = String(dv);
        }
      }
    } else if (key.startsWith("on") && typeof val === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), val);
    } else {
      node.setAttribute(key, String(val));
    }
  }
  const list = Array.isArray(children) ? children : [children];
  for (const child of list) {
    if (child === null || child === undefined) continue;
    if (typeof child === "string" || typeof child === "number") {
      node.appendChild(document.createTextNode(String(child)));
    } else {
      node.appendChild(child);
    }
  }
  return node;
}

export function clearEl(node) {
  while (node && node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

export function currentEffectiveTheme() {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

export function createSvgFromStatic(svgMarkup) {
  let markup = String(svgMarkup || "").trim();
  if (!markup) {
    return document.createElementNS("http://www.w3.org/2000/svg", "svg");
  }
  if (!markup.includes("xmlns=")) {
    markup = markup.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"');
  }
  const doc = new DOMParser().parseFromString(markup, "image/svg+xml");
  const svg = doc.documentElement;
  return document.importNode(svg, true);
}

export function createUiIcon(name, className = "ui-svg", ariaLabel = "") {
  const markup = getUiSvg(name);
  const svg = createSvgFromStatic(markup);
  if (className) svg.setAttribute("class", className);
  if (ariaLabel) {
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", ariaLabel);
  } else {
    svg.setAttribute("aria-hidden", "true");
  }
  return svg;
}

export function createFormatIcon(fmt, className = "fmt-svg", ariaLabel = "") {
  const markup = getFormatSvg(fmt);
  const svg = createSvgFromStatic(markup);
  if (className) svg.setAttribute("class", className);
  if (ariaLabel) {
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", ariaLabel);
  } else {
    svg.setAttribute("aria-hidden", "true");
  }
  return svg;
}

export function createPdfToolIcon(tool, className = "pdf-tool-svg", ariaLabel = "") {
  const markup = getPdfToolSvg(tool);
  const svg = createSvgFromStatic(markup);
  if (className) svg.setAttribute("class", className);
  if (ariaLabel) {
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", ariaLabel);
  } else {
    svg.setAttribute("aria-hidden", "true");
  }
  return svg;
}

const LEGACY_ICON_MAP = {
  completado: "success",
  error: "error",
  alerta: "warning",
  procesando: "loading",
  offline_seguro: "offline",
  convertir_archivos: "nav_files",
  convertir_img: "nav_images",
  herramientas_pdf: "nav_pdf",
  historial: "nav_history",
  ajustes: "nav_settings",
  acerca_de: "nav_about",
  carpeta_destino: "folder",
  subir_archivo: "upload",
  "act_remove_bg.svg": "remove_bg",
  "act_compress_img.svg": "compress_img",
  "act_diagnostics.svg": "diagnostics",
  "act_update.svg": "update",
  extraer_fotos: "extract",
  ocr_local: "ocr",
};

export function createThemeIcon(iconName, className = "ui-svg", alt = "") {
  const key = String(iconName || "").replace(/\.(png|svg)$/i, "");
  const uiKey = LEGACY_ICON_MAP[iconName] || LEGACY_ICON_MAP[key];
  if (uiKey) {
    if (uiKey === "extract" || uiKey === "ocr") {
      return createPdfToolIcon(uiKey, className, alt);
    }
    return createUiIcon(uiKey, className, alt);
  }
  const fmtMatch = /^fmt_([a-z0-9]+)$/i.exec(key);
  if (fmtMatch) {
    return createFormatIcon(fmtMatch[1], className, alt);
  }
  return createUiIcon("nav_files", className, alt);
}

export function showToast(message, type = "info", durationMs = 3500) {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const iconName = type === "success" ? "success" : type === "error" ? "error" : type === "warning" ? "warning" : "nav_about";
  const toast = el("div", { className: `toast-item ${type}`, role: "status" }, [
    createUiIcon(iconName, "ui-svg toast-icon"),
    el("span", { text: message, className: "toast-msg" }),
    el("button", {
      type: "button",
      className: "btn-icon-quiet",
      "aria-label": "Cerrar notificación",
      onclick: () => toast.remove(),
    }, [createUiIcon("error", "ui-svg-sm")]),
  ]);
  container.appendChild(toast);
  setTimeout(() => {
    if (toast.isConnected) toast.remove();
  }, durationMs);
}
