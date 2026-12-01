# DocForge: Refactorización a Nivel de Portafolio y Escala de Lotes

*   **Author:** SirDurand1708
*   **Status:** Approved
*   **Date:** 2026-11-30

--------------------------------------------------------------------------------

## Overview

**DocForge** (anteriormente `ArchiveConverter`) es una aplicación de escritorio para Windows orientada a conversión local de archivos (imágenes, documentos de oficina, PDFs, OCR y remoción de fondo por IA) y manipulación avanzada de PDFs, operando sin conexión a internet mediante `PyWebView` y Python.

Este diseño especifica la reestructuración integral del proyecto para llevarlo a un estándar de portafolio técnico de producción:
1. Rebranding completo a **DocForge** (identidad visual, logo, instalador y repositorio `SirDurand1708/DocForge`).
2. Descomposición arquitectónica de `ui_web/api.py` (1,044 líneas) y `ui_web/index.html` (3,256 líneas), eliminando la UI heredada en `ui/` (CustomTkinter).
3. Procesamiento de lotes de 100+ archivos sin saturar CPU/RAM de la máquina del usuario.
4. Enrutamiento automático de salidas en `Documentos\DocForge\<formato>\` y `Documentos\DocForge\pdf-tools\`, configurable desde una nueva vista de **Ajustes**.
5. Modernización visual con botones basados en iconos/logos para formatos y las 9 herramientas PDF (*Unir, Dividir, Comprimir, Extraer Fotos, Rotar, Marca de Agua, Firmar PDF, Seguridad, OCR*), tooltips a `400 ms` con grupo caliente, transiciones ligeras y barra de progreso animada.

## The Problem

Aunque el proyecto cuenta con una base de empaquetado (`ArchiveConverter.spec`, Inno Setup) y pipeline de release, presenta bloqueos concretos para demostrar ingeniería de producción y operar a escala:

*   **Deuda arquitectónica y bugs activos en UI/Puente:**
    *   `ui_web/index.html` concentra HTML, CSS y ~1,600 líneas de JavaScript global sin módulos ni pruebas, con bugs confirmados: clase de tema desincronizada (`light-theme` vs `light`), riesgo XSS en `refreshHistoryUI()` (`innerHTML`), doble llamada a `checkInitialFile()` al arrancar y dependencia de `window.event` implícito en `switchTool(toolName)`.
    *   `ui_web/api.py` actúa como God-Object mezclando I/O, concurrencia, miniaturas, historial y despacho de herramientas PDF, con código inalcanzable tras un `return` en `cancel_current_task`.
    *   La carpeta `ui/` permanece en el repositorio pese a estar excluida del binario final.
*   **Cuellos de botella al escalar a 100+ archivos:**
    *   El fallback de arrastre Base64 (`FileReader` → `load_dropped_base64`) duplica archivos en RAM entre JS y Python (~33% de sobrecarga) y puede colapsar `WebView2`.
    *   `_file_info()` genera miniaturas Base64 de forma síncrona para todos los archivos al cargar el lote.
    *   `OfficeConverter` y `DocumentConverter` (`docx2pdf`) abren y destruyen una instancia COM de Excel/Word por cada archivo, disparando 100 arranques COM en un lote de 100 documentos, mientras `convert_batch()` emite eventos IPC sin throttling.
*   **Ausencia de organización automática y configuración visual:**
    *   Las salidas caen por defecto junto al archivo origen (`in_p.parent`), dispersando resultados en lotes grandes. No existe una vista en la UI para gestionar preferencias persistentes de `core/settings.py`.
*   **Brechas de reproducibilidad y verificación en CI:**
    *   `requirements.txt` usa rangos abiertos (`>=`); no hay `pyproject.toml`, `ruff`, pruebas de contrato de `DesktopAPI` ni mocks para probar la orquestación COM sin Office instalado.

## Goals

*   **Modularidad verificable:** Reducir `DesktopAPI` en `ui_web/api.py` a una fachada fina que delegue en 3 servicios dedicados (`core/services/`) y dividir el frontend en ES Modules servidos con `webview.start(http_server=True)`.
*   **Estabilidad en lotes de 100+ archivos:** Procesar lotes de 100 archivos mixtos (imágenes, PDFs y documentos Office) sin superar la cuota conservadora de workers (`min(4, max(1, (os.cpu_count() or 2) // 2))`), eliminando el canal Base64, con carga diferida de miniaturas y reutilización controlada de sesión COM con timeout por ítem.
*   **Enrutamiento ordenado y Ajustes:** Guardar conversiones automáticamente en `<base_dir>\<formato>\` (donde el valor por defecto `default_output_dir=None` resuelve a `<Documentos>\DocForge` vía `SHGetKnownFolderPath` y deduplicación de colisiones) y resultados de Herramientas PDF en `<base_dir>\pdf-tools\`, con opción de cambiar `default_output_dir` en la pestaña **Ajustes**.
*   **Interfaz basada en iconos y transiciones fluidas:** Reemplazar texto de opciones de formato y de las 9 herramientas PDF por iconos SVG con tooltip a `400 ms` (grupo caliente de `0–50 ms` dentro de la barra, accesible por `:focus-visible`, `aria-label` y `data-tooltip`), título visible de la herramienta activa y animaciones compuestas por GPU (`transform`/`opacity`).
*   **Calidad de portafolio en CI:** Incorporar `pyproject.toml`, `ruff` (`check` + `format`), `pytest`, tests unitarios con fakes para COM y smoke tests de arranque congelado (`--smoke-gui`, `--verify-model`, `--verify-ocr`) en GitHub Actions, además de provenance attestation en Releases.

## Non-Goals

*   Migrar el frontend a frameworks SPA con bundler pesado (React, Vue, Electron, Node/Vite en runtime).
*   Adquirir certificados comerciales de firma Authenticode en esta fase (se mantiene `SHA256SUMS.txt` y provenance en GitHub Releases).
*   Implementar procesamiento distribuido en red o servidores web externos; todo el procesamiento permanece local y offline.
*   Mantener compatibilidad con la interfaz eliminada `ui/` (CustomTkinter) ni con el flag `--legacy`.

## Open Questions

*Ninguna bloqueante.* Todas las decisiones de contrato, rutas, arquitectura COM y simplificación fueron cerradas tras la revisión de Peces Dorados.

## Critical User Journeys (CUJs)

### CUJ 1: Conversión por lotes de 100+ archivos sin saturar la máquina
*   **Given**: El usuario tiene 100 archivos mixtos (DOCX, XLSX, PNG, PDF) en distintas carpetas y abre **DocForge** con `default_output_dir = None` (resuelto a `<Documentos>\DocForge`).
*   **When**: Arrastra los 100 archivos al convertidor, selecciona el formato destino mediante su icono/logo (con tooltip a `400 ms`) e inicia la conversión.
*   **Then**: El host captura las rutas nativas vía `pywebviewFullPath` sin pasar bytes por Base64; la lista muestra metadatos ligeros con miniaturas bajo demanda; un pool acotado + sesión COM reutilizada procesa los archivos escribiendo en staging local y moviendo atómicamente a `<Documentos>\DocForge\<formato>\` evitando sobrescrituras por nombres repetidos (`nombre (1).ext`).

### CUJ 2: Uso de Herramientas PDF con interfaz de iconos y salida aislada
*   **Given**: El usuario accede a **Herramientas PDF**.
*   **When**: Pasa el cursor `400 ms` (o navega con `Tab`) sobre los iconos de herramientas para identificar *Unir* o *Comprimir*, visualiza el nombre activo en la cabecera del panel, arrastra sus PDFs y ejecuta la operación.
*   **Then**: La transición entre paneles se ejecuta sin pérdida de FPS y el archivo resultante se almacena en `<Documentos>\DocForge\pdf-tools\` (o `<Documentos>\DocForge\pdf-tools\<pdf_stem>\` para salidas multi-archivo como *Dividir* o *Extraer Fotos*).

### CUJ 3: Personalización de ruta destino en Ajustes y migración de nombre
*   **Given**: El usuario tenía configuraciones previas en `%APPDATA%\ArchiveConverter\settings.json` o es un usuario nuevo en **DocForge**.
*   **When**: Abre la pestaña **Ajustes**, cambia `default_output_dir` a una ruta personalizada (por ejemplo `D:\Salidas`) y alterna el tema claro/oscuro.
*   **Then**: Las preferencias migradas o nuevas se guardan atómicamente en `%APPDATA%\DocForge\settings.json` (conservando intacto el archivo antiguo para rollback), el tema se aplica de forma consistente sin recargar y las siguientes conversiones enrutan los archivos directamente a `D:\Salidas\<formato>\` (o a `D:\Salidas\` si `organize_by_format = False`) y herramientas PDF a `D:\Salidas\pdf-tools\`.

--------------------------------------------------------------------------------

## Technical Plan (Architecture)

La arquitectura adopta un modelo **hexagonal ligero**: `DesktopAPI` actúa como adaptador fino de IPC para `PyWebView`, mientras la lógica de orquestación, enrutamiento de salidas y generación diferida de miniaturas vive en 3 módulos dentro de `core/services/`, desacoplados del entorno gráfico.

```text
+-----------------------------------------------------------------------------+
|                        Frontend Modular (ui_web/)                           |
|  index.html + styles/*.css + js/*.js (ES Modules via http_server=True)      |
|  - Tooltip 400ms + Warm Group                - Miniaturas lazy (Observer)   |
|  - Iconos de formato y 9 herramientas PDF    - Vista Ajustes + Historial    |
|  - Renderizado seguro (createElement + textContent, sin innerHTML inseguro) |
+--------------------------------------+--------------------------------------+
                                       | PyWebView IPC + DOMEventHandler drop
                                       v
+-----------------------------------------------------------------------------+
|                  Adaptador IPC: DesktopAPI (ui_web/api.py)                  |
|   Validación de payload/rutas, historial en sesión (50) y eventos (120 ms)  |
+-------+------------------------------+--------------------------------------+
        |                              |                              |
        v                              v                              v
+-----------------------+  +-----------------------+  +-----------------------+
| OutputRouter          |  | BatchOrchestrator     |  | ThumbnailService      |
| (output_router.py)    |  | (batch_orchestrator)  |  | (thumbnail_service.py)|
|                       |  |                       |  |                       |
| SHGetKnownFolderPath  |  | 3 Colas + Cancelación |  | @lru_cache(64)        |
| Staging %LOCALAPPDATA%|  | 1. CPU/IO (<=4)       |  | Semáforo (max 2)      |
|  ├─ <base>\<fmt>\     |  | 2. COM Worker (60s)   |  | Carga bajo demanda    |
|  └─ <base>\pdf-tools\ |  | 3. IA/OCR secuencial  |  |                       |
+-----------------------+  +-----------------------+  +-----------------------+
```

### 1. Rebrand y Migración de Identidad (`DocForge`)
*   **Configuración y Datos de Usuario (`core/settings.py`):**
    *   La ruta principal cambia a `%APPDATA%\DocForge\settings.json`.
    *   En el primer arranque, si no existe `%APPDATA%\DocForge\settings.json` pero sí `%APPDATA%\ArchiveConverter\settings.json`, `SettingsManager.load()` lee, sanitiza y copia el archivo previo automáticamente (si el JSON previo está corrupto, cae a `DEFAULT_SETTINGS` sin borrar el archivo antiguo).
    *   Se conserva la clave canónica existente **`default_output_dir: Optional[str] = None`** (`None` resuelve a `<Documentos>\DocForge`), añadiendo únicamente **`organize_by_format: bool = True`** en `DEFAULT_SETTINGS`.
*   **Identificadores de Sistema y Empaquetado:**
    *   `core/single_instance.py`: actualizar constantes Win32 reales `DEFAULT_MUTEX_NAME = r"Local\DocForgeSingleInstanceMutex"`, `DEFAULT_PIPE_NAME = r"\\.\pipe\DocForgeIPC"` y nombre de hilo `"DocForge-IPC-Server"`.
    *   `core/updater.py`: actualizar `GITHUB_RELEASES_API` (`SirDurand1708/DocForge`), `_INNO_UNINSTALL_KEY` (sincronizado con el nuevo `AppId` de `installer/setup.iss`), `TEMP_FOLDER`, `User-Agent` y fallback `asset_name`.
    *   `core/diagnostics.py`: actualizar carpeta de logs a `%LOCALAPPDATA%\DocForge\logs` (manteniendo `%LOCALAPPDATA%` como en el diseño actual) y reutilizar/renombrar el método existente `export_diagnostic_report()` con nombre de salida `DocForge_diagnostico.txt`.
    *   `ui_web/api.py` y `core/pdf_tools.py`: actualizar `TEMP_FOLDER` y prefijos en `create_isolated_temp_file` a `DocForge`.
    *   `DocForge.spec` (reemplaza a `ArchiveConverter.spec`) e `installer/setup.iss`: actualizar ejecutable (`DocForge.exe`), icono/logo en `assets/` y `AppId`.

### 2. Enrutamiento de Salidas (`core/services/output_router.py`)
*   **Resolución nativa de `Documentos`:** En Windows se invoca `SHGetKnownFolderPath` (`FOLDERID_Documents`, GUID `{FDD39AD0-238F-46AF-ADB4-6C85480369C7}`) mediante `ctypes.windll.shell32`, liberando obligatoriamente el puntero `PWSTR` en un bloque `finally` con `ctypes.windll.ole32.CoTaskMemFree`. Si falla o en otros SO, usa `Path.home() / "Documents"`.
*   **Reglas de destino único:**
    *   Si `default_output_dir` es `None`, `<base_dir>` = `<Documentos>\DocForge`. Si el usuario configuró `default_output_dir` en Ajustes (ej. `D:\Salidas`), `<base_dir>` = `D:\Salidas`.
    *   **Conversiones directas:** `<base_dir>\<formato>\` cuando `organize_by_format=True`, o `<base_dir>\` cuando `organize_by_format=False`. `target_format` se valida contra una lista blanca de formatos soportados (rechazando separadores o `..`).
    *   **Herramientas PDF:** `<base_dir>\pdf-tools\` para salidas individuales (*Unir, Dividir rango, Comprimir, Rotar, Proteger, Desbloquear, Marca de Agua, Firmar, OCR*), y `<base_dir>\pdf-tools\<pdf_stem>\` (mediante `resolve_batch_subdir`) para salidas multi-archivo (*Dividir todas las páginas*, *Extraer Fotos*, o `PDF -> PNG/JPG` multipágina).
*   **Staging local, `MAX_PATH` y OneDrive:** Las escrituras intermedias de COM/PDF se realizan en `%LOCALAPPDATA%\DocForge\staging\<job_id>\` (ruta corta fuera de OneDrive) truncando `stem` para garantizar `len(final_path) <= 220` (`<= 180` en staging COM). Al cerrar handles, `commit_staged_file` resuelve el nombre único (`nombre (1).ext`) y mueve atómicamente con hasta 3 reintentos (`100–300 ms`) ante `PermissionError` transitorio de OneDrive/antivirus.

### 3. Orquestación para Lotes de 100+ Archivos (`core/services/batch_orchestrator.py`)
*   **Separación en 3 perfiles de ejecución:**
    1.  **Pool CPU/IO acotado:** `ThreadPoolExecutor(max_workers=min(4, max(1, (os.cpu_count() or 2) // 2)))` para imágenes, HEIC, manipulación PDF y fallbacks LibreOffice/ReportLab cuando Office COM no está disponible.
    2.  **COM Session Worker (hilo dedicado):** Para `.docx`, `.xlsx`, `.pptx` cuando hay Office instalado. Reemplaza `docx2pdf` por automatización directa `win32com.client.DispatchEx("Word.Application")` (`Visible=False`, `DisplayAlerts=0`, `AutomationSecurity=3`, `ReadOnly=True`), cubriendo también `Excel.Application` y `PowerPoint.Application`. Reutiliza la instancia durante el lote (reciclando cada 20 archivos) y ejecuta cada ítem bajo un **timeout duro de 60s**: si ocurre timeout, excepción o cancelación, termina el PID exacto mediante el helper compartido `core/com_watchdog.py` (`_resolve_com_pid` vía `Hwnd` + `_terminate_orphaned_pid`), marca ese ítem como fallido y reinicia una sesión limpia para continuar con el resto del lote.
    3.  **Worker IA/OCR secuencial:** `BackgroundRemover` (`onnxruntime` en subproceso con Windows Job Object) y `RapidOCR` se ejecutan en secuencia bajo `_AI_EXECUTION_LOCK`.
*   **Cancelación y progreso:** `BatchOrchestrator` administra el `threading.Event` de cancelación del lote activo y emite `onBatchProgressUpdate` con throttling cada `120 ms` (más evento final garantizado).

### 4. Carga Nativa de Archivos y Miniaturas Diferidas
*   **Eliminación de Base64 en Drop:** Se elimina `load_dropped_base64` y `getFilesInfoFromDrop` en JS. En `ui_web/app.py`, dentro de `window.events.loaded`, se suscribe `window.dom.document.events.drop += DOMEventHandler(on_drop, prevent_default=True, stop_propagation=True)` para leer `pywebviewFullPath` y despachar las rutas al frontend vía `window.evaluate_js(...)` (`CustomEvent('docforge:files-dropped', ...)`), manteniendo el diálogo nativo `create_file_dialog` como alternativa directa.
*   **ThumbnailService (`core/services/thumbnail_service.py`):** Al cargar un lote, `DesktopAPI` devuelve únicamente metadatos ligeros (`name`, `path`, `ext`, `size_bytes`). Las miniaturas se generan bajo demanda (`get_thumbnail(path)`) con `@lru_cache(maxsize=64)` y un semáforo de máximo 2 renders simultáneos, invocadas por `IntersectionObserver` con *debounce* de `100 ms` (sin virtualización manual de DOM).

### 5. Contratos Públicos y Seguridad IPC (`core/services/*` y `ui_web/api.py`)
*   **Contrato estándar de respuesta IPC en `DesktopAPI`:**
    *   Formato uniforme: `{"status": "ok" | "error", "data": <dict|list|None>, "message": <str>}`.
    *   Seguridad de rutas: `open_file(path)` y `open_folder(path)` validan que la ruta pertenezca a archivos de entrada de la sesión o esté dentro de `default_output_dir` / `TEMP_FOLDER`.
*   **Firmas clave:**
    *   `OutputRouter.resolve_conversion_path(input_path: Path, target_format: str, settings: dict) -> Path`
    *   `OutputRouter.resolve_pdf_tool_path(input_path: Path, tool_name: str, suffix: str, ext: str, settings: dict) -> Path`
    *   `OutputRouter.resolve_batch_subdir(stem: str, category: str, settings: dict) -> Path`
    *   `BatchOrchestrator.run_batch(file_paths: list[str], target_format: str, options: dict, settings: dict, progress_cb: Callable[[int, int, str], None]) -> dict` / `cancel(job_id: str) -> bool`
    *   `ThumbnailService.get_thumbnail(file_path: str) -> Optional[str]` (retorna Data URL PNG/JPEG Base64 máx. 128px, o `None` si no aplica)
    *   `DesktopAPI`: `get_settings()`, `save_settings(updates: dict)`, `choose_default_output_dir()`, `get_resolved_output_preview()`, `get_thumbnail(path: str)`, `export_diagnostic_report()` y las 9 operaciones PDF actualizadas para delegar rutas en `OutputRouter`.

### 6. Frontend Modular (`ui_web/`) y Nueva Vista de Ajustes
*   **Servidor local integrado (`ui_web/app.py`):** Iniciar `webview.start(http_server=True)` pasando `url="index.html"` relativo al directorio de `ui_web/` (compatible con `sys._MEIPASS` en PyInstaller), sin usar `localStorage` (todo estado persistente en Python).
*   **Corrección de bugs heredados y seguridad DOM:**
    *   Unificar el tema en `document.documentElement.dataset.theme` (`"dark" | "light"`), eliminando la discrepancia `light-theme` vs `light`.
    *   Eliminar la doble llamada a `checkInitialFile()` (invocar una sola vez al inicializar `main.js`) y pasar `event` explícito en `switchTool(event, toolName)`.
    *   Reemplazar todo `innerHTML` con datos de usuario (`refreshHistoryUI`, listas, errores) por `document.createElement` y `textContent` en `js/dom_utils.js`.
*   **Botones con iconos SVG y Tooltip (`js/tooltip.js`):**
    *   Los botones de formatos destino y las 9 herramientas PDF muestran iconos SVG limpios (almacenados en `ui_web/assets/icons/` y servidos junto a `ui_web/`) con `aria-label` y `data-tooltip`.
    *   El controlador global de tooltip aplica `400 ms` en el primer ingreso a la barra de herramientas/formatos y `0–50 ms` mientras el cursor navega entre botones hermanos ("grupo caliente"), además de activarse de inmediato en `:focus-visible` y ocultarse en `mouseleave`/`focusout`/`Escape`. La cabecera del panel activo muestra siempre el nombre completo seleccionado.
    *   Transiciones CSS restringidas a `transform` y `opacity` con `@media (prefers-reduced-motion: reduce)`.

### 7. Eliminación de Código Legado y Calidad CI
*   Eliminar por completo `ui/` y los flags `--legacy` en `main.py`.
*   Añadir `pyproject.toml` (`ruff`, `pytest`) y actualizar `.github/workflows/build-release.yml` + nuevo `.github/workflows/ci.yml` para correr `ruff check`, `ruff format --check`, `pytest` (incluyendo mocks COM), `--smoke-gui` (nuevo flag en `main.py` que verifica arranque con `http_server=True` y cierra limpio) y `actions/attest-build-provenance`.

--------------------------------------------------------------------------------

## Alternatives Considered

### Alternative A: Mantener `ui/` (CustomTkinter) como interfaz alternativa
*   **Pros:** Permite un respaldo nativo en caso de que WebView2 no esté disponible en equipos Windows muy antiguos sin runtime Edge.
*   **Cons:** Ya está excluida explícitamente en `ArchiveConverter.spec`, carece de las funciones recientes, duplica el mantenimiento y fragmenta la cobertura de pruebas.
*   **Reason for Rejection:** Rejected by author: mantener código muerto desincronizado reduce la calidad percibida del portafolio y no aporta valor real en Windows 10/11 donde WebView2 es estándar.

### Alternative B: Reescribir el frontend en React / TypeScript + Vite
*   **Pros:** Tipado estático en compilación para la UI, ecosistema amplio de componentes y bundling automático.
*   **Cons:** Introduce dependencia permanente de Node.js/npm en el entorno de desarrollo y CI, complica `DocForge.spec` de PyInstaller y añade abstracciones pesadas para una aplicación offline de 5 vistas.
*   **Reason for Rejection:** Rejected by author: `webview.start(http_server=True)` permite usar ES Modules nativos sin bundler ni Node, manteniendo la arquitectura ligera y fácil de auditar en entrevistas.

### Alternative C: Usar `Path.home() / "Documents"` directamente para la carpeta `DocForge`
*   **Pros:** Implementación de una sola línea multiplataforma sin llamadas `ctypes`.
*   **Cons:** En Windows 10/11 con OneDrive activo o perfiles localizados, `Documents` suele estar redirigido (ej. `OneDrive\Documentos`). El usuario vería que el programa guarda archivos en una ruta distinta a su biblioteca real de Documentos.
*   **Reason for Rejection:** Rejected by author: `SHGetKnownFolderPath` (`FOLDERID_Documents`) consulta al shell de Windows la ruta real activa y solo recurre a `Path.home() / "Documents"` como fallback.

### Alternative D: Mantener arrastre por Base64 (`FileReader` → `load_dropped_base64`) para lotes
*   **Pros:** Funciona dentro de JS sin depender de hooks nativos del host PyWebView.
*   **Cons:** Infla el payload en ~33%, genera copias simultáneas en RAM y bloquea o colapsa WebView2 al arrastrar 100+ archivos pesados.
*   **Reason for Rejection:** Rejected by author: `DOMEventHandler` con `pywebviewFullPath` entrega rutas nativas con costo O(1) en memoria y elimina duplicidad de rutas de entrada.

### Alternative E: Instanciar Excel/Word/PowerPoint COM por cada archivo o depender de `docx2pdf`
*   **Pros:** Aislamiento total por archivo sin estado compartido entre documentos.
*   **Cons:** En un lote de 100 documentos Office implica 100 arranques y cierres completos de `EXCEL.EXE`, `WINWORD.EXE` o `POWERPNT.EXE`, multiplicando el tiempo total y el riesgo de procesos huérfanos.
*   **Reason for Rejection:** Rejected by author: un COM Session Worker dedicado con `win32com` directo, timeout duro de `60s` por ítem y watchdog PID reutiliza la instancia de forma segura.

--------------------------------------------------------------------------------

## Non-Functional Requirements

*   **Security & Privacy:**
    *   100% de procesamiento local sin telemetría ni envío de archivos a servidores externos.
    *   Eliminación total de `innerHTML` interpolado con datos de usuario; todo nodo dinámico en `ui_web/js/` usa `document.createElement` y `textContent`.
    *   Validación estricta de `target_format` (lista blanca) y de `open_file`/`open_folder` contra rutas permitidas de la sesión.
    *   Liberación obligatoria de memoria nativa `PWSTR` con `CoTaskMemFree` al resolver `SHGetKnownFolderPath`.
*   **Performance & Latency:**
    *   Arranque en frío de GUI < 1.5s para el paquete `--onedir` (instalador Inno Setup) manteniendo importación diferida de `pymupdf`, `pillow_heif`, `onnxruntime` y `rapidocr`.
    *   Carga inicial de un lote de 100 archivos en UI < 500 ms (solo metadatos ligeros; miniaturas bajo demanda con `@lru_cache(maxsize=64)` y semáforo de máx. 2 renders simultáneos).
    *   Límite conservador de workers (`min(4, max(1, (os.cpu_count() or 2) // 2))`) y throttling de eventos de progreso (`120 ms`).
    *   Animaciones CSS restringidas a `transform` y `opacity`, desactivables mediante `prefers-reduced-motion`.
*   **Rollout & Backward Compatibility:**
    *   Migración automática y no destructiva de `%APPDATA%\ArchiveConverter\settings.json` hacia `%APPDATA%\DocForge\settings.json` en el primer inicio.
    *   **Rollback:** Conservar intacto `%APPDATA%\ArchiveConverter\settings.json` permite que una eventual reversión a la versión anterior siga leyendo las preferencias previas sin pérdida de datos.
    *   Sin firma Authenticode en esta etapa; se mantiene publicación de `SHA256SUMS.txt` y attestation criptográfica (`actions/attest-build-provenance`) en GitHub Releases.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

### Target Files to Create, Modify, or Delete

#### 1. Eliminación de Código Legado
*   **`ui/` (Delete):** Eliminar por completo el directorio `ui/` (`ui/__init__.py`, `ui/app.py`, `ui/components/`, `ui/tabs/`).
*   **`ArchiveConverter.spec` (Delete):** Reemplazado por `DocForge.spec`.

#### 2. Configuración, Calidad Estática y CI/CD
*   **`pyproject.toml` (Create):** Metadatos de `DocForge`, reglas de `ruff` (`check` + `format`) y configuración de `pytest`.
*   **`requirements.txt` (Modify):** Limpiar dependencias no usadas en el binario si corresponde y mantener compatibilidad con `pip install -r requirements.txt`.
*   **`.github/workflows/ci.yml` (Create):** Pipeline en `push` y `pull_request` que ejecute `ruff check .`, `ruff format --check .` y `pytest tests/ -v` (headless, sin requerir Office).
*   **`.github/workflows/build-release.yml` (Modify):** Actualizar referencias a `DocForge` (`DocForge.spec`, `DocForge-Portable.zip`, `DocForge-Setup.exe`), ejecutar `pytest` en lugar de `unittest`, validar `--verify-model --verify-ocr` y `--smoke-gui` sobre el `.exe` congelado, y añadir `actions/attest-build-provenance`.

#### 3. Capa Core y Servicios Desacoplados (`core/` y `core/services/`)
*   **`core/com_watchdog.py` (Create):** Extraer `_snapshot_pids`, `_resolve_com_pid` (`Hwnd` → `GetWindowThreadProcessId`) y `_terminate_orphaned_pid` desde `core/office_converter.py` para reutilizarlo entre `OfficeConverter` y `DocumentConverter`.
*   **`core/services/__init__.py` (Create):** Exportar `OutputRouter`, `BatchOrchestrator` y `ThumbnailService`.
*   **`core/services/output_router.py` (Create):** Implementar resolución nativa de `Documentos` (`SHGetKnownFolderPath` + `CoTaskMemFree`), enrutamiento `<base_dir>\<formato>\` (o `<base_dir>\` si `organize_by_format=False`), `<base_dir>\pdf-tools\`, `resolve_batch_subdir`, truncamiento para `MAX_PATH` (`<= 220`), staging local `%LOCALAPPDATA%\DocForge\staging\<job_id>\` y `commit_staged_file` con reintentos ante `PermissionError`.
*   **`core/services/batch_orchestrator.py` (Create):** Orquestar lotes de 100+ archivos en 3 colas (pool CPU/IO acotado, COM Session Worker con timeout `60s` y reciclaje cada 20 archivos, cola IA/OCR secuencial), cancelación cooperativa por `threading.Event` y throttling `120 ms`.
*   **`core/services/thumbnail_service.py` (Create):** Extraer generación de miniaturas desde `ui_web/api.py` con `@lru_cache(maxsize=64)` y semáforo de máx. 2 renders simultáneos.
*   **`core/settings.py` (Modify):** Cambiar ruta a `%APPDATA%\DocForge\settings.json`, migrar desde `%APPDATA%\ArchiveConverter\settings.json` conservando `default_output_dir`, y añadir `organize_by_format: bool = True`.
*   **`core/office_converter.py` y `core/document_converter.py` (Modify):** Reemplazar `docx2pdf` por `win32com.client.DispatchEx("Word.Application")`, soportar reutilización de sesión COM por lote (`Word`, `Excel`, `PowerPoint`), usar `core/com_watchdog.py` y recibir `output_dir`/`output_path` desde `OutputRouter` en salidas multipágina (`PDF -> PNG/JPG`).
*   **`core/pdf_tools.py` (Modify):** Estandarizar parámetros `output_dir`/`output_path` en las 9 operaciones PDF, actualizar `create_isolated_temp_file` a `DocForge`, y usar `OutputRouter` para `pdf-tools\` y subcarpetas multi-archivo.
*   **`core/single_instance.py`, `core/updater.py`, `core/diagnostics.py`, `main.py` (Modify):** Actualizar constantes Win32/URLs/`_INNO_UNINSTALL_KEY`/logs (`%LOCALAPPDATA%\DocForge\logs`), adaptar `export_diagnostic_report()` a `DocForge_diagnostico.txt`, eliminar `--legacy` y añadir `--smoke-gui` en `main.py`.

#### 4. Adaptador IPC y Frontend Modular (`ui_web/`)
*   **`ui_web/api.py` (Modify):** Reducir `DesktopAPI` a fachada fina (~250–350 líneas) delegando en `OutputRouter`, `BatchOrchestrator` y `ThumbnailService`; eliminar `load_dropped_base64` y el código muerto en `cancel_current_task`; mantener historial en memoria acotado (50 entradas); validar `open_file`/`open_folder`; actualizar las firmas PDF hacia `OutputRouter`; y exponer `get_settings()`, `save_settings()`, `choose_default_output_dir()`, `get_resolved_output_preview()`, `get_thumbnail(path)` y `export_diagnostic_report()`.
*   **`ui_web/app.py` e `ui_web/__init__.py` (Modify):** Habilitar `webview.start(http_server=True)` con `url="index.html"` relativo a `ui_web/` (compatible con `sys._MEIPASS`), registrar `DOMEventHandler` sobre `window.dom.document.events.drop` para capturar `pywebviewFullPath`, y configurar título/icono **DocForge**.
*   **`ui_web/index.html` (Modify):** Estructura HTML semántica declarativa (Sidebar con Convertidor, Herramientas PDF, Historial, **Ajustes** y Acerca de; cabeceras con título activo; carga de ES Modules).
*   **`ui_web/styles/tokens.css`, `layout.css`, `components.css`, `animations.css` (Create):** Separar estilos, unificar tema bajo `[data-theme="light"]`/`[data-theme="dark"]`, estilos para botones con iconos SVG, tooltip flotante y transiciones GPU (`transform`/`opacity`) con `prefers-reduced-motion`.
*   **`ui_web/js/main.js`, `state.js`, `dom_utils.js`, `tooltip.js`, `converter.js`, `pdf_tools.js`, `settings.js`, `history.js` (Create):**
    *   `main.js`: bootstrap único (corrige doble `checkInitialFile()`) y escucha de `docforge:files-dropped`.
    *   `tooltip.js`: `400 ms` inicial + `0–50 ms` en grupo caliente, activación en `:focus-visible`, ocultado en `mouseleave`/`focusout`/`Escape`.
    *   `dom_utils.js`: construcción segura con `createElement`/`textContent` (sin `innerHTML` interpolado).
    *   `converter.js` y `pdf_tools.js`: botones con iconos SVG de formatos y las 9 herramientas PDF, `switchTool(event, name)` explícito, `IntersectionObserver` con *debounce* `100 ms` para miniaturas lazy, barra de progreso animada y resumen final de lote.
    *   `settings.js`: UI para `default_output_dir`, toggle `organize_by_format`, cambio de tema y botón para `export_diagnostic_report()`.

#### 5. Empaquetado, Assets y Documentación
*   **`assets/` y `ui_web/assets/icons/` (Modify / Create):** Nuevo logo e icono de **DocForge** (`icon.ico`, `icon.png`) y SVGs limpios para formatos y las 9 herramientas PDF.
*   **`DocForge.spec` e `installer/setup.iss` (Create / Modify):** Incluir `ui_web/styles`, `ui_web/js` y `ui_web/assets/icons`; actualizar `AppName=DocForge` y nuevo `AppId` sincronizado con `core/updater.py:_INNO_UNINSTALL_KEY`.
*   **`README.md`, `CONTRIBUTING.md`, `architecture_plan.md` (Modify):** Actualizar identidad a **DocForge**, arquitectura de 3 servicios y guía de desarrollo.

#### 6. Pruebas Automatizadas (`tests/`)
*   **`tests/test_output_router.py` (Create):** Probar `SHGetKnownFolderPath` mockeado, rutas `<base>\<formato>\`, `organize_by_format=False`, `pdf-tools\`, `resolve_batch_subdir`, truncamiento `MAX_PATH` y reintentos ante `PermissionError`.
*   **`tests/test_batch_orchestrator.py` (Create):** Probar lote de 120 archivos sintéticos (imágenes + PDFs + mocks COM), timeout `60s` con limpieza de PID, reciclaje cada 20 archivos, cancelación cooperativa y throttling `120 ms`.
*   **`tests/test_settings_migration.py` (Create):** Probar migración desde `%APPDATA%\ArchiveConverter` hacia `%APPDATA%\DocForge`, manejo de JSON corrupto y preservación del archivo previo para rollback.
*   **`tests/test_ui_api.py` (Modify):** Actualizar pruebas a la nueva fachada `DesktopAPI` (miniaturas bajo demanda, validación de `open_file`, contratos de Ajustes y enrutamiento PDF).

### Verification Plan

*   **Compilation/Build:**
    *   `pyinstaller DocForge.spec --noconfirm` con `REQUIRE_OFFLINE_MODEL=1`.
    *   Smoke tests congelados: `.\dist\DocForge\DocForge.exe --verify-model --verify-ocr` y `.\dist\DocForge\DocForge.exe --smoke-gui`.
    *   Compilación de `installer/setup.iss` con `ISCC.exe`.
*   **Static Analysis & Linting:**
    *   `ruff check .` y `ruff format --check .` (0 errores).
*   **Unit & Integration Tests:**
    *   `pytest tests/ -v --cov=core/services --cov-fail-under=85` (todos los tests headless pasando con cobertura >= 85% en `core/services/`).
    *   Validación manual en Windows WebView2: carga de ES Modules bajo `http_server=True`, arrastre nativo de 100 archivos con `pywebviewFullPath`, tooltips a `400 ms` + grupo caliente, persistencia en **Ajustes** y salida en `Documentos\DocForge\<formato>\` y `pdf-tools\`.

--------------------------------------------------------------------------------

*Drafted with EGM*
