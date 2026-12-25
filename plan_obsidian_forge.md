# Plan de Rediseño Obsidian Forge (DocForge v1.4.0)

## 1. Principios de Diseño y Alcance
- **Estética:** Aplicar el sistema de diseño **Obsidian Forge** (`obsidian_forge/DESIGN.md`) y las 4 pantallas de Stitch (`Convertir Archivos`, `Convertir IMG`, `Herramientas PDF`, `Ajustes`) sobre la arquitectura modular `v1.4.0`.
- **100% Offline:** Cero CDN de Tailwind, cero Google Fonts externas y cero imágenes remotas. Todo mediante CSS local (`ui_web/styles/*.css`) y SVGs locales (`ui_web/js/icons.js`).
- **Marco nativo Windows:** Se conserva la ventana nativa de `pywebview` (sin duplicar botones `_ □ ×`).
- **Navegación completa:** Sidebar con `Convertir Archivos`, `Convertir IMG`, `Herramientas PDF`, `Historial` (con badge), `Ajustes` y `Acerca de`, más versión real dinámica (`APP_VERSION = "1.4.0"`).
- **Sin elementos falsos:** Se omiten textos decorativos no reales (*Motor V8 Nativo*, *LibRaw & Skia*, *~0.4s*, *switch GPU sin backend*).

---

## 2. Backend y Lógica Real

### A. Tema `Seguir al Sistema` (`core/settings.py`)
- Ampliar `_ALLOWED_THEMES = {"dark", "light", "system"}`.

### B. Opciones de Imagen EXIF y sRGB (`core/image_converter.py` y `ui_web/api.py`)
- En `ImageConverter._do_convert(..., strip_exif: bool = True, preserve_srgb: bool = True, **kwargs)`:
  - Si `strip_exif` es `False` y el formato destino soporta EXIF (`.jpg`, `.jpeg`, `.webp`, `.tiff`, `.png`), reenviar `exif=img.info.get("exif")` si existe. Si `strip_exif` es `True`, omitir `exif` explícitamente.
  - Si `preserve_srgb` es `True` y existe `icc_profile` en `img.info`, conservar `icc_profile` (o convertir a sRGB si aplica) al guardar en formatos compatibles (`.jpg`, `.jpeg`, `.png`, `.webp`).
- En `ImageConverter.compress_to_target_size(...)`: aceptar `strip_exif: bool = True, preserve_srgb: bool = True` con el mismo comportamiento.
- En `DesktopAPI.convert_file`, `convert_batch` y `compress_image` (`ui_web/api.py`): aceptar `strip_exif` y `preserve_srgb` dentro de `options` / argumentos opcionales (con defaults `True` para retrocompatibilidad total con tests existentes).
- Añadir `DesktopAPI.get_app_info()` (o incluir `app_version` en `get_settings()` / `check_updates`) para mostrar la versión real `v1.4.0` en la UI.

---

## 3. Frontend Modular (`ui_web/`)

### A. Tokens y Estilos Obsidian Forge (`ui_web/styles/*.css`)
- **`tokens.css`:** Variables de tema oscuro **Obsidian Forge** (`#0f131d` base, `#171b26` sidebar, `#1c1f2a` card, `#262a35` hover, `#313540` highest, `#dfe2f1` text, `#c2c6d6` muted, `#4d8eff` / `#adc6ff` primary, `#4edea3` mint, `#ffb4ab` / `#ef4444` danger, micro-bordes `rgba(255,255,255,0.08)`) + paleta limpia para `[data-theme="light"]`.
- **`layout.css`:** Sidebar 244px con pill `100% Offline & Seguro` (punto mint `#4edea3`), área principal `max-width: 980px`, cabeceras con chip de destino, tarjetas de métricas/estado al pie cuando corresponda.
- **`components.css`:** Tarjetas con línea superior sutil de brillo, formato cards/tiles con indicador activo, switches estilo toggle pill, sliders estilizados para calidad de imagen, selector de 3 tarjetas de tema (`Oscuro`, `Claro`, `Seguir al Sistema`), botones primarios con glow y botón IA con gradiente índigo-violeta.

### B. Funcionalidad por Vista (`ui_web/index.html` y `ui_web/js/*.js`)
- **`Convertir Archivos` (`converter.js`):**
  - Dropzone + tarjeta de archivo único + lista de lote + formatos dinámicos con estética Obsidian Forge.
  - Checkbox **"Abrir carpeta al finalizar"** (`conv-open-folder-check`): abre la carpeta de salida al terminar conversión individual o por lote.
  - Checkbox **"Extraer sólo texto puro"** (`conv-extract-text-check`, visible cuando los archivos soportan `.txt` como PDF/DOCX): selecciona `txt` automáticamente.
- **`Convertir IMG` (`converter.js`):**
  - Tarjeta destacada **Quitar Fondo con IA Local**.
  - Panel de **Compresión Inteligente**: slider de calidad (`10%–100%`, default `80%`), input numérico de peso objetivo (KB) y botón `Comprimir Imagen`.
  - **Opciones de Salida:** toggles `Eliminar Metadatos EXIF` y `Preservar Perfil Color sRGB` conectados al backend.
- **`Herramientas PDF` (`pdf_tools.js`):**
  - Barra de 9 herramientas estilizada al estilo Obsidian Forge + lista de cola de PDFs con badges y controles de orden/eliminación.
- **`Ajustes` (`settings.js`):**
  - Tarjeta **Ubicación de Salida** con árbol visual de subcarpetas (`\pdf`, `\png`, `\pdf-tools`).
  - Tarjeta **Apariencia y Rendimiento** con 3 tarjetas seleccionables de tema (**Modo Oscuro**, **Modo Claro**, **Seguir al Sistema**).
  - Tarjeta **Diagnóstico, Privacidad y Versión** con pill `100% Privado`, botones `Exportar logs (Sanitizados)` y `Comprobar en GitHub`.
