# ⚡ DocForge Desktop

> **Tu convertidor y caja de herramientas de archivos 100% privado, offline y sin anuncios.**

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.14-blue)
![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6)
![Privacy](https://img.shields.io/badge/privacy-100%25%20Offline%20Local-green)

<p align="center">
  <img src="assets/screenshot.png" alt="DocForge Desktop Interface" width="850">
</p>

---

## 🌟 ¿Por qué DocForge?

La mayoría de convertidores online tienen graves problemas:
* 🛑 **Riesgos de privacidad:** Subes contratos, identificaciones y documentos de tu empresa a servidores de terceros desconocidos.
* 🛑 **Publicidad invasiva:** Pantallas llenas de anuncios fraudulentos y botones falsos de descarga.
* 🛑 **Límites arbitrarios:** Cobros de suscripción o bloqueos si tu archivo pesa más de 5 MB.
* 🛑 **Conversiones mediocres:** Pegan una captura de imagen en lugar de extraer texto editable, o cortan las tablas de Excel en páginas sueltas.

**DocForge** procesa **todo localmente en la memoria de tu computadora**. No requiere internet, no almacena telemetría y es completamente gratuito y de código abierto.

---

## 🚀 Características Principales

### 📁 1. Convertidor Universal y por Lotes (Batch Mode)
* **Arrastrar y soltar:** Suelta decenas o cientos de archivos simultáneamente desde el Explorador de Windows.
* **Integración con el Menú Contextual:** Haz clic derecho sobre cualquier archivo en el explorador $\to$ *"Convertir con DocForge"* para abrirlo al instante.
* **Notificaciones de Escritorio:** Avisos nativos del sistema al finalizar conversiones extensas o tareas por lotes.
* **Documentos:**
  * **PDF $\to$ Word (DOCX):** Reconstrucción estructural real (párrafos, tablas y fuentes editables, ejecutada en subproceso aislado).
  * **Word $\to$ PDF:** Exportación nativa con máxima fidelidad visual vía worker COM dedicado o LibreOffice.
  * **Excel $\to$ PDF:** Algoritmo de **Auto-Ajuste Inteligente** (`FitToPagesWide = 1`) con orientación dinámica y fallback puro en Python (`openpyxl` + `reportlab`).
  * **PowerPoint $\to$ PDF:** Exportación diapositiva a diapositiva en calidad vectorial nítida.
* **Fotos e Imágenes:**
  * Soporte nativo para **fotos de iPhone (`.HEIC` / `.HEIF`)** a JPG, PNG, WEBP o PDF.
  * Corrección automática de orientación EXIF antes de limpiar metadatos.
  * Conversión entre PNG, JPG, WEBP, ICO, BMP, TIFF.
* **Optimizador de Imágenes:** Comprime imágenes indicando un peso máximo objetivo (ej: *máximo 500 KB o 1 MB* para trámites web).

---

### ✨ 2. Removedor de Fondos con IA y OCR Local
* **Removedor de fondos:** Segmentación con `u2net.onnx` sobre `onnxruntime` CPU en un subproceso aislado con Windows Job Object y TTL de liberación de RAM.
* **OCR local:** Reconocimiento óptico de texto con `rapidocr-onnxruntime` exportando a `.txt`, `.docx` o `.pdf` buscable en proceso aislado.

---

### 🛠️ 3. Caja de Herramientas PDF Avanzada
* 🔗 **Unir (Merge):** Combina múltiples PDFs en el orden deseado.
* ✂️ **Dividir (Split):** Separa todas las páginas o extrae rangos específicos (ej: `1-3`).
* 🗜️ **Comprimir (Compress):** Reduce el peso del documento optimizando flujos internos y downsampling opcional (`150` / `96` DPI).
* 🖼️ **Extraer Fotos:** Exporta todas las imágenes internas del PDF en resolución nativa.
* 🔄 **Rotar:** Corrige la orientación en 90°, 180° o 270°.
* 💧 **Marca de Agua:** Estampa textos como *"CONFIDENCIAL"* o *"COPIA"* en diagonal con opacidad suave en todas las páginas.
* ✍️ **Firmar Documento:** Estampa la imagen de tu firma o sello en la esquina o posición elegida.
* 🔒 **Seguridad:** Cifra con clave **AES-256** o desbloquea PDFs protegidos.

---

## 💻 Descarga e Instalación

### Opción A: Versión Portable (Recomendada - Sin instalación)
1. Descarga el archivo `DocForge-Portable.zip` desde la sección de **Releases**.
2. Descomprímelo en cualquier carpeta o memoria USB.
3. Haz doble clic en `DocForge.exe` para abrir el programa de inmediato.

### Opción B: Instalador de Windows (`Setup.exe`)
1. Descarga `DocForge-Setup-v1.5.0.exe` (o la última versión en **Releases**).
2. Sigue el asistente de instalación clásico (crea acceso directo en el escritorio, menú contextual opcional y desinstalador en el Panel de Control).

> **Nota sobre Windows SmartScreen / Windows Defender:** Al ser un proyecto Open Source independiente sin certificado comercial de firma de código (*Code Signing*), Windows puede mostrar el aviso *"Windows protegió su PC"* al ejecutar el binario por primera vez. Haz clic en **Más información → Ejecutar de todas formas** y verifica la integridad del archivo descargado comparando su hash SHA-256 (`Get-FileHash <archivo> -Algorithm SHA256`) contra el archivo `SHA256SUMS.txt` adjunto en cada Release.

---

## 🛠️ Ejecución desde el Código Fuente (Desarrolladores)

Si deseas clonar el repositorio y ejecutarlo o mejorarlo:

```powershell
# 1. Clonar el repositorio
git clone https://github.com/SirDurand1708/DocForge.git
cd DocForge

# 2. Crear entorno virtual
python -m venv .venv
.\.venv\Scripts\activate

# 3. Instalar dependencias de producción y desarrollo
pip install -r requirements-dev.txt

# 4. Iniciar la interfaz gráfica
python main.py

# 5. Iniciar el servidor API HTTP+JSON local (127.0.0.1, listo para Tauri)
python main.py serve --port 0

# 6. O usar en modo terminal (CLI)
python main.py documento.pdf docx
python main.py merge doc1.pdf doc2.pdf -o salida.pdf
python main.py compress reporte.pdf
```

### Calidad, Tipado y Pruebas Automatizadas
```powershell
ruff check .
ruff format --check .
mypy core ui_web/api.py
python -m pytest tests/ -v --ignore=tests/test_office_converters.py
```

---

## 🏗️ Compilar los Ejecutables por tu Cuenta

Para compilar el ejecutable portable y el instalador:

```powershell
# Instalar PyInstaller
pip install pyinstaller

# Generar ejecutable en dist/DocForge
pyinstaller DocForge.spec --noconfirm

# (Opcional) Compilar el instalador con Inno Setup
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\setup.iss
```

---

## 📜 Licencia

Distribuido bajo la Licencia **MIT**. Consulta el archivo [LICENSE](LICENSE) para más información.
