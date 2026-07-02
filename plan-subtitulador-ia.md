# Plan de Proyecto: Subtitulador y Traductor de Video con IA (100% Gratuito y Local)

> Nombre propuesto: **SubForge** (o el que prefieras). Aplicación de escritorio para Windows 10/11 basada en Electron + React + Python, capaz de transcribir, traducir, editar y exportar subtítulos usando solo modelos open-source, funcionando completamente offline tras la descarga inicial de modelos.

---

## 1. Arquitectura general

Arquitectura de **dos procesos separados que se comunican por IPC/HTTP local**, en lugar de meter todo en un solo proceso Electron:

```
┌─────────────────────────────────────────────────────────┐
│                     ELECTRON (Shell)                     │
│  ┌───────────────────────────────────────────────────┐  │
│  │           React + TypeScript + Tailwind             │  │
│  │  (UI: proyectos, editor, traducción, exportación)   │  │
│  └───────────────────────────────────────────────────┘  │
│                        │  IPC (electron)                 │
│                        ▼                                 │
│  ┌───────────────────────────────────────────────────┐  │
│  │        Proceso Node "orquestador" (main.ts)          │  │
│  │  - gestiona ventanas, filesystem, colas de trabajo   │  │
│  └───────────────────────────────────────────────────┘  │
│                        │  HTTP/WebSocket local (127.0.0.1)│
│                        ▼                                 │
│  ┌───────────────────────────────────────────────────┐  │
│  │         Backend Python (FastAPI + Uvicorn)           │  │
│  │  - FFmpeg wrapper                                    │  │
│  │  - Faster-Whisper / Whisper.cpp                      │  │
│  │  - NLLB-200 / M2M100 / Argos Translate / MarianMT    │  │
│  │  - pysubs2 (generación/edición de subtítulos)        │  │
│  │  - OpenCV (miniaturas, metadata)                     │  │
│  │  - Cola de trabajos (Celery-lite / RQ / cola propia)  │  │
│  └───────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
```

**Por qué esta separación:**
- Python es el lenguaje natural para IA (PyTorch, CTranslate2, Whisper), pero es mala idea empaquetarlo dentro del runtime de Node/Electron directamente.
- FastAPI expone una API REST + WebSocket local (sin salir a internet) que la UI consume igual que consumiría cualquier backend, facilitando testing, logs y, si algún día se quiere, una versión web local (Electron → navegador).
- El backend Python se empaqueta con **PyInstaller** como ejecutable independiente y Electron lo lanza como subproceso al iniciar la app (el usuario nunca necesita instalar Python).

**Comunicación:**
- REST para operaciones puntuales (crear proyecto, listar modelos, exportar).
- WebSocket para progreso en tiempo real (transcripción %, traducción %, descarga de modelos %, cola de trabajos).

---

## 2. Estructura de carpetas

```
subforge/
├── electron/                     # Proceso principal de Electron
│   ├── main.ts
│   ├── preload.ts
│   ├── ipc/
│   │   ├── project.ipc.ts
│   │   ├── files.ipc.ts
│   │   └── backend.ipc.ts        # arranca/detiene el backend Python
│   └── python-runtime/           # backend empaquetado (build)
│
├── src/                           # Frontend React + TS
│   ├── main.tsx
│   ├── App.tsx
│   ├── pages/
│   │   ├── Home/
│   │   ├── Import/
│   │   ├── Transcription/
│   │   ├── BilingualEditor/
│   │   ├── SubtitleGenerator/
│   │   ├── Preview/
│   │   ├── Export/
│   │   ├── BatchQueue/
│   │   └── Settings/
│   ├── components/
│   │   ├── VideoPlayer/
│   │   ├── Timeline/
│   │   ├── SubtitleTable/
│   │   ├── ModelDownloader/
│   │   ├── GpuStatusBadge/
│   │   └── ui/                   # botones, inputs, etc. (shadcn-like)
│   ├── hooks/
│   │   ├── useBackendSocket.ts
│   │   ├── useProject.ts
│   │   └── useJobQueue.ts
│   ├── store/                     # Zustand o Redux Toolkit
│   ├── types/
│   └── utils/
│
├── backend/                       # Backend Python
│   ├── app/
│   │   ├── main.py                # FastAPI app
│   │   ├── api/
│   │   │   ├── projects.py
│   │   │   ├── media.py
│   │   │   ├── transcription.py
│   │   │   ├── translation.py
│   │   │   ├── subtitles.py
│   │   │   ├── export.py
│   │   │   └── models.py          # descarga/gestión de modelos IA
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   └── gpu.py             # detección CUDA/ROCm/CPU
│   │   ├── services/
│   │   │   ├── ffmpeg_service.py
│   │   │   ├── whisper_service.py
│   │   │   ├── translation_service.py
│   │   │   ├── subtitle_service.py
│   │   │   ├── chunking_service.py  # división de video largo
│   │   │   └── diarization_service.py (opcional)
│   │   ├── queue/
│   │   │   ├── job_manager.py
│   │   │   └── worker.py
│   │   ├── models_registry/       # metadata de modelos disponibles
│   │   └── db/
│   │       ├── models.py          # SQLite (proyectos, jobs)
│   │       └── session.py
│   ├── tests/
│   ├── requirements.txt
│   └── pyinstaller.spec
│
├── shared/                        # tipos/contratos compartidos (JSON schema)
├── resources/                     # iconos, ffmpeg binario, etc.
├── scripts/
│   ├── install-deps.ps1           # instalador automático Windows
│   └── build.ts
├── electron-builder.yml
├── package.json
└── README.md
```

---

## 3. Tecnologías elegidas y justificación

| Capa | Tecnología | Justificación |
|---|---|---|
| UI Shell | **Electron** | Empaqueta app de escritorio multiplataforma con tecnologías web; acceso a filesystem nativo. |
| Frontend | **React + TypeScript** | Tipado fuerte para un dominio complejo (proyectos, timelines, colas); ecosistema maduro. |
| Estilos | **TailwindCSS** | Desarrollo rápido de UI consistente (modo oscuro/claro nativo con `dark:`). |
| Estado global | **Zustand** | Más liviano que Redux para el volumen de estado de esta app. |
| Backend | **Python + FastAPI** | Único lenguaje con soporte de primer nivel para PyTorch/Whisper/CTranslate2; FastAPI da async + WebSockets fácil. |
| Transcripción | **Faster-Whisper (CTranslate2)** | Hasta 4x más rápido que Whisper original, menor uso de RAM/VRAM, soporta cuantización int8. |
| Transcripción alterna | **Whisper.cpp** | Fallback para CPUs sin buen soporte AVX2 o para binarios ultra-livianos sin PyTorch. |
| Traducción | **NLLB-200** (principal) | Mejor cobertura multilingüe (200 idiomas) de código abierto disponible hoy. |
| Traducción alterna | **Argos Translate, M2M100, MarianMT** | Alternativas más livianas para pares de idiomas específicos o hardware modesto. |
| Video/Audio | **FFmpeg** | Estándar de facto, gratuito, maneja prácticamente cualquier códec/contenedor. |
| Subtítulos | **pysubs2** | Librería madura para leer/escribir SRT/ASS/SSA/VTT con soporte de estilos. |
| Metadata/miniaturas | **OpenCV** | Extracción de frames y metadata de video de forma eficiente. |
| Base de datos local | **SQLite** | Cero configuración, ideal para proyectos y cola de trabajos locales. |
| Empaquetado backend | **PyInstaller** | Convierte el backend Python en un ejecutable que el usuario no necesita instalar. |
| Instalador final | **electron-builder** | Genera instalador `.exe`/NSIS para Windows con auto-actualización. |

---

## 4. Diagrama de flujo de trabajo

```
[Inicio] 
   │
   ▼
[Importar video] → detecta duración/códec/FPS/idioma → miniatura
   │
   ▼
[Extraer audio] (FFmpeg) → WAV temporal (mono/estéreo, frecuencia configurable)
   │
   ▼
[Chunking] → si el video es largo, se corta el audio en bloques de 5-15 min
   │
   ▼
[Transcripción] (Faster-Whisper) → por bloque → se re-ensamblan timestamps globales
   │
   ▼
[Editor de transcripción] → el usuario corrige texto/tiempos
   │
   ▼
[Traducción] (NLLB-200 / M2M100 / Argos / MarianMT) → línea por línea, preserva timing
   │
   ▼
[Editor bilingüe] → revisión original/traducción lado a lado
   │
   ▼
[Generador de subtítulos] → aplica reglas (CPL, CPS, duración min/máx) → SRT/ASS/VTT/...
   │
   ▼
[Personalización] → fuente, color, posición, animaciones (solo aplica a ASS)
   │
   ▼
[Vista previa] → reproducción sincronizada con subtítulos renderizados
   │
   ▼
[Exportación] → subtítulos solos o video con subtítulos incrustados (FFmpeg + GPU/CPU)
   │
   ▼
[Fin / Guardar proyecto]
```

El **procesamiento por lotes** ejecuta este mismo flujo en una cola FIFO con estados `pendiente → procesando → pausado → completado/error`, persistida en SQLite para poder cerrar y reabrir la app sin perder la cola.

---

## 5. Diseño de interfaz (UI/UX)

**Principios de diseño:**
- Layout de app profesional tipo "editor" (sidebar de navegación fija + panel de trabajo central + panel de detalles a la derecha), similar en espíritu a Aegisub/Subtitle Edit pero con estética moderna.
- Modo oscuro por defecto (uso prolongado, edición de video).
- Todo lo que implique espera (transcripción, traducción, descarga de modelo, exportación) debe mostrar **progreso real** (%, tiempo restante, velocidad), nunca un spinner ciego, porque son procesos que pueden tardar minutos/horas.

**Pantallas clave:**

1. **Home**: tarjetas grandes (Nuevo proyecto / Abrir / Historial), con un panel lateral compacto de estado del sistema (GPU detectada, modelo IA activo, espacio en disco).
2. **Importación**: zona drag-and-drop grande, lista de videos importados como tarjetas con miniatura + metadata + barra de progreso de análisis.
3. **Transcripción**: panel de configuración (modelo Whisper, idioma, opciones) a la izquierda; al ejecutar, se transforma en tabla editable de segmentos.
4. **Editor de transcripción**: tabla tipo hoja de cálculo (línea, inicio, fin, texto), con reproductor de video sincronizado arriba, buscar/reemplazar como barra flotante.
5. **Traducción**: selector de motor + idioma destino, botón "traducir todo" / "traducir selección", barra de progreso.
6. **Editor bilingüe**: dos columnas sincronizadas por fila, con resaltado de la línea activa según el tiempo del video.
7. **Generador de subtítulos**: formulario de reglas (CPL, CPS, duración) con vista previa en vivo de cómo quedarían las líneas divididas.
8. **Vista previa**: reproductor con overlay de subtítulos renderizado con el estilo real (ASS), timeline con zoom tipo editor de audio.
9. **Personalización**: panel visual con selectores de fuente/color/posición y previsualización en tiempo real sobre un frame del video.
10. **Exportación**: checklist de formatos + opción de incrustar en video, con selector de códec/calidad/GPU-CPU y estimación de tiempo.
11. **Cola por lotes**: tabla de trabajos con estado, progreso, botones pausar/reanudar/cancelar por fila y global.
12. **Configuración**: pestañas para IA (modelos, hardware), carpetas, atajos de teclado, apariencia.

---

## 6. Lista de dependencias

**Frontend (`package.json`):**
```
electron, electron-builder
react, react-dom, react-router-dom
typescript
tailwindcss, postcss, autoprefixer
zustand
zod (validación de esquemas compartidos con el backend)
socket.io-client o ws (WebSocket)
video.js o react-player (reproductor)
react-dnd (drag & drop de videos y líneas)
lucide-react (iconos)
```

**Backend (`requirements.txt`):**
```
fastapi
uvicorn[standard]
python-multipart
websockets
sqlalchemy
faster-whisper
ctranslate2
torch (CPU y variante CUDA aparte, ver nota de instalación)
transformers        # para NLLB-200 / M2M100 / MarianMT
sentencepiece
argos-translate
pysubs2
opencv-python
ffmpeg-python
pydantic
loguru
pyinstaller (build)
pyannote.audio        # opcional, diarización
noisereduce            # opcional, reducción de ruido
```

**Binarios externos (no vía pip, se empaquetan/descargan aparte):**
- `ffmpeg.exe` (build estático para Windows, incluido en `resources/`).
- Modelos Whisper (`.bin`/`ct2`) descargados bajo demanda a una carpeta `models/whisper/`.
- Modelos de traducción (NLLB-200 distilled 600M/1.3B, M2M100, Argos `.argosmodel`) descargados bajo demanda a `models/translation/`.

---

## 7. Plan de desarrollo por fases

**Fase 0 — Setup (1 semana)**
- Scaffolding de Electron + React + Tailwind + FastAPI.
- Comunicación IPC ↔ HTTP/WS funcionando ("hello world" end-to-end).
- Detección de GPU (CUDA/CPU) y logging básico.

**Fase 1 — MVP funcional (3-4 semanas)**
- Importar 1 video → extraer audio → transcribir con Faster-Whisper (modelo `base`) → mostrar transcripción en tabla editable → exportar a SRT.
- Sin traducción todavía, sin lotes, sin personalización avanzada.
- Objetivo: validar el pipeline completo de principio a fin con un solo video corto.

**Fase 2 — Traducción y editor bilingüe (2-3 semanas)**
- Integrar NLLB-200 y Argos Translate.
- Editor bilingüe con sincronización de tiempos.
- Glosario/memoria de traducción básica (tabla local en SQLite).

**Fase 3 — Generador y personalización de subtítulos (2 semanas)**
- Reglas de división (CPL, CPS, duración).
- Exportación multi-formato (SRT, ASS, SSA, VTT, TXT, LRC) vía pysubs2.
- Personalización visual (fuente, color, posición) para ASS.

**Fase 4 — Vista previa y exportación de video (2 semanas)**
- Reproductor con overlay de subtítulos en tiempo real.
- Exportación con incrustación vía FFmpeg (filtro `subtitles=`), selección de códec/GPU (NVENC/QSV/AMF) o CPU (libx264).

**Fase 5 — Videos largos y rendimiento (2-3 semanas)**
- Chunking de audio (5-15 min) + reensamblado de timestamps.
- Procesamiento sin cargar el video completo en memoria.
- Pruebas con películas de 2+ horas.

**Fase 6 — Procesamiento por lotes y proyectos (2 semanas)**
- Cola de trabajos persistente (pausar/reanudar/cancelar).
- Guardado/apertura de proyectos con todo el estado.

**Fase 7 — Gestión de modelos y configuración (1-2 semanas)**
- Descarga automática de modelos con progreso.
- Panel de configuración IA (modelo, hardware, hilos, carpetas).

**Fase 8 — Pulido, logs y funciones avanzadas opcionales (continuo)**
- Registro de errores exportable.
- Diarización, reducción de ruido, OCR, doblaje TTS (Coqui/Piper) como plugins opcionales.
- Modo oscuro/claro, atajos de teclado, auto-actualizador.

**Fase 9 — Empaquetado e instalador (1-2 semanas)**
- PyInstaller para el backend, electron-builder para el instalador final.
- Script de instalación automática de dependencias/modelos en primer arranque.

> Estimación total orientativa: **4-5 meses** con un desarrollador full-time trabajando de forma incremental, entregando un MVP usable ya en la Fase 1.

---

## 8. Estrategia para videos largos sin consumir demasiada memoria

1. **Nunca cargar el video completo en RAM.** FFmpeg trabaja por streaming; solo se extrae el audio (mucho más liviano que el video) a un WAV temporal.
2. **Chunking del audio en bloques de 5-15 min** con pequeño solapamiento (ej. 2 segundos) entre bloques para no cortar palabras a la mitad; al re-ensamblar, se eliminan duplicados por comparación de timestamps/texto.
3. **Streaming de resultados**: cada bloque transcrito se envía a la UI vía WebSocket apenas termina, en vez de esperar a que todo el video esté listo — la persona puede empezar a editar el inicio mientras el resto se sigue procesando.
4. **Modelos cuantizados** (int8 vía CTranslate2) para reducir uso de VRAM/RAM sin perder demasiada precisión, especialmente relevante en modelos `medium`/`large-v3`.
5. **Limpieza de temporales**: los WAV de cada bloque se eliminan tras procesarse, dejando solo el resultado (texto + timestamps), que ocupa órdenes de magnitud menos espacio.
6. **Límite configurable de RAM/hilos** en Configuración IA, para que el usuario adapte la carga a su hardware.
7. **Exportación de video también por streaming**: FFmpeg incrusta subtítulos leyendo/escribiendo el video en flujo continuo, sin necesidad de tenerlo completo en memoria.

---

## 9. Sistema de instalación automática de dependencias y modelos

**Primer arranque de la app:**
1. Electron detecta si el backend Python empaquetado (PyInstaller) existe y responde en `127.0.0.1:PORT`; si no, lo extrae/inicia.
2. Un wizard de "Primera configuración" guía al usuario:
   - Detecta GPU disponible (NVIDIA/AMD/Intel/ninguna) y sugiere el modelo Whisper más adecuado según VRAM/RAM disponible.
   - Ofrece descargar el modelo Whisper recomendado (ej. `small` o `medium`) y un modelo de traducción base (NLLB-200 distilled 600M), mostrando peso, velocidad estimada y progreso real.
   - Verifica que FFmpeg esté disponible (se distribuye embebido en `resources/`, no requiere instalación aparte del usuario).
3. **Gestión de modelos posterior**: en Configuración → Modelos, el usuario puede descargar/eliminar modelos adicionales bajo demanda; todos los modelos se cachean en una carpeta local configurable (por defecto `%APPDATA%/SubForge/models`) y se reutilizan entre proyectos.
4. **Verificación de integridad**: cada descarga se valida por checksum antes de marcarse como "lista para usar", evitando modelos corruptos.
5. Todo el proceso posterior a esta instalación inicial funciona **100% offline**.

---

## Próximo paso

Con este plan aprobado, el desarrollo empezaría por la **Fase 0 (setup) y Fase 1 (MVP)**: un flujo end-to-end de un solo video → transcripción → edición → exportación a SRT, usando Faster-Whisper. Este MVP es el que valida que toda la arquitectura (Electron ↔ FastAPI ↔ modelos IA) funciona antes de invertir en las fases más avanzadas (traducción, lotes, personalización, videos de horas de duración).

¿Quieres que empecemos por ahí — armando el scaffolding del proyecto (Fase 0) y el MVP de transcripción (Fase 1) con código real?
