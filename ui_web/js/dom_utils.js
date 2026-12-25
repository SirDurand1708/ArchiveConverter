/** Utilidades seguras de construcción DOM (sin interpolación innerHTML con datos de usuario). */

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

export function createThemeIcon(iconName, className = "theme-icon", alt = "") {
  const theme = currentEffectiveTheme();
  const file = /\.(png|svg)$/i.test(iconName) ? iconName : `${iconName}.png`;
  return el("img", {
    src: `assets/icons/${theme}/${file}`,
    alt,
    className,
    dataset: { themeIcon: iconName },
  });
}

export function createSvgFromStatic(svgMarkup) {
  let markup = svgMarkup.trim();
  if (!markup.includes("xmlns=")) {
    markup = markup.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"');
  }
  const doc = new DOMParser().parseFromString(markup, "image/svg+xml");
  const svg = doc.documentElement;
  return document.importNode(svg, true);
}

export function showToast(message, type = "info", durationMs = 3500) {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const toast = el("div", { className: `toast-item ${type}` }, [
    el("span", { text: message, style: "flex: 1;" }),
    el("button", {
      type: "button",
      className: "btn-secondary",
      text: "✕",
      style: "padding: 2px 7px; font-size: 11px;",
      onclick: () => toast.remove(),
    }),
  ]);
  container.appendChild(toast);
  setTimeout(() => {
    if (toast.isConnected) toast.remove();
  }, durationMs);
}
