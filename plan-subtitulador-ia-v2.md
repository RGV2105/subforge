# Plan de Proyecto v2: Subtitulador y Traductor de Video con IA (100% Gratuito y Local)

> Aplicación de escritorio para Windows 10/11 (Electron + React + Python), con arquitectura de **plugins de IA**: voz, traducción, OCR y TTS son módulos intercambiables. Transcribe, traduce (audio y texto en pantalla), edita y exporta subtítulos usando solo modelos open-source, funcionando 100% offline tras la descarga inicial.
>
> **Cambios respecto a v1** (a partir del feedback del usuario): arquitectura de plugins para motores IA, OCR opcional, caché incremental, división inteligente de subtítulos, sistema de proyectos ampliado, pestaña "Gestor de modelos IA", y reordenamiento de fases para maximizar entregables funcionales tempranos.

---

## 1. Arquitectura general

Se mantiene la separación **Electron (UI) ↔ Backend Python (FastAPI)**, pero el backend ahora se organiza alrededor de un **registro de plugins de IA** en vez de llamar directamente a librerías específicas. Esto es el cambio más importante de v2.

```
┌─────────────────────────────────────────────────────────────┐
│                      ELECTRON (Shell)                        │
│         React + TypeScript + Tailwind (UI)                   │
└──────────────────────────┬────────────────────────────────────┘
                            │ HTTP / WebSocket local (127.0.0.1)
                            ▼
┌─────────────────────────────────────────────────────────────┐
│              Backend Python (FastAPI + Uvicorn)               │
│                                                                │
│  ┌──────────────────────────────────────────────────────┐    │
│  │              Plugin Registry / Engine Manager           │    │
│  │  Expone una interfaz común por categoría de motor:      │    │
│  │  SpeechEngine · TranslationEngine · OCREngine ·          │    │
│  │  TTSEngine · DiarizationEngine · DenoiseEngine           │    │
│  └───────────────┬───────────────┬───────────────┬────────┘    │
│                  │               │               │             │
│      ┌───────────▼───┐  ┌────────▼───────┐  ┌────▼─────────┐  │
│      │ Speech plugins │  │ Translation    │  │ OCR plugins  │  │
│      │ Faster-Whisper │  │ plugins        │  │ PaddleOCR    │  │
│      │ Whisper.cpp    │  │ NLLB-200       │  │ EasyOCR      │  │
│      └────────────────┘  │ M2M100         │  └──────────────┘  │
│                           │ MarianMT       │                    │
│                           │ Argos          │  ┌──────────────┐  │
│                           └────────────────┘  │ TTS plugins  │  │
│                                                 │ Piper       │  │
│                                                 │ Coqui TTS   │  │
│                                                 └──────────────┘  │
│                                                                │
│  ┌──────────────────────────────────────────────────────┐    │
│  │  Servicios transversales: FFmpeg · pysubs2 · Chunking · │    │
│  │  Cache Manager (incremental) · Job Queue · SQLite       │    │
│  └──────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
```

**Por qué un Plugin Registry:**
- Cada motor (Whisper, NLLB-200, PaddleOCR, Piper...) implementa una interfaz mínima común (`load()`, `unload()`, `run(input) -> output`, `estimate_resources()`). El resto de la app nunca depende de un motor concreto, solo de la interfaz.
- Agregar un motor nuevo en el futuro (p. ej. un Whisper v4, o un motor de doblaje con clonación de voz) significa escribir un plugin nuevo, **no tocar el core**.
- El **Gestor de modelos IA** (nueva pestaña, ver sección 5) lee este registro para saber qué motores existen, cuáles están descargados y cuáles se están usando.

**Comunicación:** igual que en v1 — REST para operaciones puntuales, WebSocket para progreso en tiempo real (por cada plugin: transcripción, traducción, OCR, TTS, descarga de modelos).

---

## 2. Estructura de carpetas (actualizada)

```
subforge/
├── electron/                        # (igual que v1)
│
├── src/                              # Frontend React + TS
│   ├── pages/
│   │   ├── Home/
│   │   ├── Import/
│   │   ├── Transcription/
│   │   ├── BilingualEditor/
│   │   ├── OCR/                      # NUEVO: revisión de texto en pantalla
│   │   ├── SubtitleGenerator/
│   │   ├── Preview/
│   │   ├── Export/
│   │   ├── BatchQueue/
│   │   ├── ModelManager/             # NUEVO: Gestor de modelos IA
│   │   └── Settings/
│   ├── components/
│   │   ├── VideoPlayer/
│   │   ├── Timeline/
│   │   ├── SubtitleTable/
│   │   ├── EngineCard/               # NUEVO: tarjeta de motor (estado, tamaño, GPU)
│   │   ├── ModelDownloader/
│   │   ├── GpuStatusBadge/
│   │   └── ui/
│   ├── hooks/
│   ├── store/
│   ├── types/
│   └── utils/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── projects.py
│   │   │   ├── media.py
│   │   │   ├── transcription.py
│   │   │   ├── translation.py
│   │   │   ├── ocr.py                # NUEVO
│   │   │   ├── tts.py                # NUEVO (base para doblaje futuro)
│   │   │   ├── subtitles.py
│   │   │   ├── export.py
│   │   │   └── engines.py            # NUEVO: reemplaza a models.py, gestiona el registry
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   └── gpu.py
│   │   ├── engines/                  # NUEVO: el "sistema de plugins"
│   │   │   ├── base.py               # interfaces SpeechEngine, TranslationEngine, etc.
│   │   │   ├── registry.py           # descubrimiento y carga de plugins
│   │   │   ├── speech/
│   │   │   │   ├── faster_whisper_engine.py
│   │   │   │   └── whispercpp_engine.py
│   │   │   ├── translation/
│   │   │   │   ├── nllb_engine.py
│   │   │   │   ├── m2m100_engine.py
│   │   │   │   ├── marianmt_engine.py
│   │   │   │   └── argos_engine.py
│   │   │   ├── ocr/
│   │   │   │   ├── paddleocr_engine.py
│   │   │   │   └── easyocr_engine.py
│   │   │   ├── tts/
│   │   │   │   ├── piper_engine.py
│   │   │   │   └── coqui_engine.py
│   │   │   └── audio/
│   │   │       ├── diarization_engine.py     # pyannote.audio
│   │   │       └── denoise_engine.py         # noisereduce / demucs (separación voz/música)
│   │   ├── services/
│   │   │   ├── ffmpeg_service.py
│   │   │   ├── subtitle_service.py
│   │   │   ├── subtitle_splitter.py  # NUEVO: división inteligente de líneas
│   │   │   ├── chunking_service.py
│   │   │   └── cache_service.py      # NUEVO: caché incremental por hash de segmento
│   │   ├── queue/
│   │   │   ├── job_manager.py
│   │   │   └── worker.py
│   │   ├── models_registry/          # metadata de modelos descargables (JSON por motor)
│   │   └── db/
│   │       ├── models.py             # SQLite (proyectos, jobs, cache, backups)
│   │       └── session.py
│   ├── tests/
│   ├── requirements.txt
│   └── pyinstaller.spec
│
├── shared/
├── resources/
├── scripts/
├── electron-builder.yml
├── package.json
└── README.md
```

---

## 3. Tecnologías (adiciones sobre v1)

Se mantiene toda la tabla de v1. Se añaden:

| Categoría | Tecnología | Justificación |
|---|---|---|
| OCR | **PaddleOCR** (principal) | Mejor precisión general y buen soporte multilingüe (incluye CJK, útil para anime/manga). |
| OCR alterna | **EasyOCR** | Instalación más simple, buena opción como fallback o para hardware modesto. |
| TTS / doblaje | **Piper** (principal) | Rápido, ligero, corre bien en CPU — ideal como motor por defecto. |
| TTS alterna | **Coqui TTS** | Mejor calidad/naturalidad y soporte de clonación de voz, a costa de más recursos — motor "avanzado" opcional. |
| Separación voz/música | **Demucs** o **noisereduce** | Para limpiar el audio antes de transcribir y, a futuro, aislar voz para doblaje. |
| Arquitectura de motores | **Patrón Strategy + Registry propio** | Permite que cada motor sea un plugin intercambiable sin frameworks pesados de terceros. |

---

## 4. Diagrama de flujo de trabajo (actualizado con OCR y caché)

```
[Inicio]
   │
   ▼
[Nuevo/Abrir proyecto] → carga metadata + caché existente si aplica
   │
   ▼
[Importar video] → detecta duración/códec/FPS/idioma
   │
   ▼
[Extraer audio] (FFmpeg) → chunking (5-15 min)
   │
   ├──────────────┐
   ▼              ▼
[Transcripción]  [OCR] (opcional, si el usuario activa "texto en pantalla")
   │              │  → extrae frames periódicos → detecta y transcribe texto visible
   ▼              ▼
[Editor de transcripción]   [Revisión de OCR] (nueva pestaña)
   │              │
   └──────┬───────┘
          ▼
   [Cache Manager] → hashea cada segmento (audio+texto); solo lo NO cacheado avanza
          ▼
   [Traducción] (motor seleccionado, plugin) → aplica a transcripción y/o texto OCR
          ▼
   [Editor bilingüe]
          ▼
   [División inteligente de subtítulos] (IA: pausas + puntuación + CPL/CPS + contexto)
          ▼
   [Generador de subtítulos] → SRT/ASS/SSA/VTT/TXT/LRC
          ▼
   [Personalización visual]
          ▼
   [Vista previa]
          ▼
   [Exportación] → subtítulos y/o video incrustado
          ▼
   [Fin / Guardar proyecto + backup automático]
```

**Edición incremental:** si el usuario corrige una sola línea de la transcripción, el Cache Manager marca solo esa línea (y su traducción derivada) como "sucia"; al re-ejecutar traducción o regenerar subtítulos, únicamente esa línea se recalcula.

---

## 5. Sistema de caché inteligente (nuevo)

**Estrategia:** cachear por **unidad mínima = segmento** (una línea de transcripción con su rango de tiempo), no por video completo.

- Cada segmento se identifica por un hash de `(audio_chunk_hash, modelo_usado, parámetros)`.
- Tabla SQLite `segment_cache`:
  ```
  segment_id | video_id | source_hash | stage (transcription/translation/ocr) |
  engine_used | output | timestamp | dirty (bool)
  ```
- Si el usuario edita manualmente el texto de un segmento, ese segmento se marca `dirty=true` solo para las etapas **posteriores** (traducción, subtítulos), pero su transcripción ya no se vuelve a calcular (fue una edición humana, no del modelo).
- Si el usuario cambia el **modelo** de traducción, se invalida la caché de traducción de todos los segmentos (pero no la de transcripción/OCR, que son independientes).
- Beneficio directo: corregir una frase en un video de 2 horas ya traducido implica recalcular **una línea**, no las ~1000+ líneas del video.

---

## 6. División inteligente de subtítulos (nuevo)

Un servicio (`subtitle_splitter.py`) que combina reglas + señales del propio modelo de voz, en vez de cortar por longitud fija:

**Señales usadas:**
1. **Pausas detectadas por Whisper** (timestamps a nivel palabra, disponibles en Faster-Whisper) — un salto de silencio > umbral sugiere corte natural.
2. **Puntuación** — preferir cortar tras punto, coma, punto y coma antes que a mitad de una cláusula.
3. **Longitud de línea (CPL)** y **velocidad de lectura (CPS)** — límites configurables por el usuario (por defecto ~42 caracteres/línea, ~17 CPS).
4. **Contexto sintáctico simple** — evitar separar artículo+sustantivo, preposición+objeto, usando reglas ligeras de tokenización (no requiere un LLM completo, mantiene la app rápida y offline).

Este servicio corre tanto en la generación automática como está disponible como botón "re-dividir" en el editor, por si el usuario quiere aplicarlo tras editar texto manualmente.

---

## 7. Sistema de proyectos (ampliado)

Cada proyecto (`.sfproj`, en realidad una carpeta con manifest JSON + SQLite) guarda:

```
proyecto/
├── manifest.json          # metadata general, versión de la app, idiomas
├── media/
│   ├── video_original.mp4 (o referencia a ruta externa)
│   └── audio_extraido.wav
├── data.db                 # SQLite: transcripción, traducción, OCR, cache, historial
├── subtitles/
│   ├── original.srt
│   └── traducido.ass
├── config.json              # motores usados, parámetros, estilo visual
├── history/                 # snapshots para deshacer/rehacer a nivel de sesión
└── backups/
    ├── backup_2026-06-28_1900.zip
    └── backup_2026-06-29_1200.zip
```

- **Backups automáticos**: snapshot comprimido cada N minutos de edición activa o al cerrar el proyecto (configurable), reteniendo los últimos N backups (rotación).
- **Historial**: no solo undo/redo en memoria de la sesión actual, sino un registro persistente de qué se cambió y cuándo (útil en proyectos largos de varias sesiones).
- **Modelos usados**: se guarda qué motor/versión se usó para cada etapa, para que reabrir el proyecto en otra máquina (o tras actualizar un modelo) sea reproducible o al menos quede claro qué cambió.

---

## 8. Gestor de modelos IA (nueva pestaña)

Pantalla dedicada, separada de "Configuración", con una tabla/grid de tarjetas por motor (`EngineCard`):

| Columna | Contenido |
|---|---|
| Motor | Nombre + categoría (Voz / Traducción / OCR / TTS) |
| Estado | Descargado / No descargado / Descargando |
| Tamaño en disco | Peso real del modelo |
| Uso de GPU | Sí/No, y VRAM estimada requerida |
| Velocidad estimada | Resultado de un benchmark rápido opcional ("Probar velocidad") |
| Acciones | Descargar / Eliminar / Actualizar / Establecer como predeterminado |

**Funciones:**
- Botón global "Espacio total usado por modelos" con opción de limpiar los no usados en los últimos X días.
- "Probar velocidad": corre una inferencia corta de referencia (ej. 10s de audio, 1 imagen) y muestra tiempo real en el hardware del usuario — ayuda a decidir entre `medium` vs `large-v3` sin adivinar.
- Filtro por categoría y por "solo instalados".

Esta pantalla es, en la práctica, la cara visible del Plugin Registry del backend.

---

## 9. Diseño de interfaz (UI/UX) — cambios sobre v1

Se mantienen los principios de v1 (modo oscuro por defecto, progreso real en toda espera). Cambios:

- Nueva pestaña **OCR** entre Traducción y Generador de subtítulos: lista de "detecciones de texto en pantalla" con miniatura del frame, texto detectado, texto traducido, y checkbox para incluir/excluir cada detección de los subtítulos finales.
- Nueva pestaña **Gestor de modelos IA** (sección 8), accesible también desde el badge de estado en Home.
- En Importación/Transcripción, un selector explícito: **"¿Qué traducir?"** → Solo voz / Solo texto en pantalla / Ambos — controla si el pipeline de OCR se ejecuta.

---

## 10. Lista de dependencias (adiciones)

**Backend, añadir a `requirements.txt`:**
```
paddleocr
paddlepaddle          # o paddlepaddle-gpu según hardware
easyocr
piper-tts
TTS                    # Coqui TTS
demucs                 # opcional, separación voz/música
```

**Nota de instalación:** PaddleOCR/PaddlePaddle y Coqui TTS son pesados; se descargan **solo si el usuario activa OCR o TTS** desde el Gestor de modelos, no vienen precargados en el instalador base — esto mantiene el instalador inicial liviano, en línea con la idea de "la app solo descarga lo que necesita".

---

## 11. Plan de desarrollo por fases (reordenado según tu propuesta)

| # | Fase | Contenido | Duración aprox. |
|---|---|---|---|
| 1 | **Arquitectura base** | Scaffolding Electron+React+FastAPI, Plugin Registry (interfaces vacías), comunicación IPC↔HTTP/WS, detección GPU | 1-2 semanas |
| 2 | **Gestión de proyectos** | Crear/abrir/guardar proyecto, manifest.json, SQLite base, backups automáticos | 1-2 semanas |
| 3 | **Importación de videos** | Drag&drop, metadata (duración/códec/FPS), miniaturas, cola de importación | 1 semana |
| 4 | **FFmpeg** | Extracción de audio configurable, wrapper de servicio, manejo de errores de códecs | 1 semana |
| 5 | **Transcripción** | Plugin Faster-Whisper funcionando end-to-end, selección de modelo, timestamps a nivel palabra | 2-3 semanas |
| 6 | **Editor de transcripción** | Tabla editable, buscar/reemplazar, undo/redo, autoguardado | 2 semanas |
| 7 | **Traducción** | Plugins NLLB-200 + Argos, editor bilingüe, cache_service aplicado aquí primero | 2-3 semanas |
| 8 | **OCR** | Plugins PaddleOCR/EasyOCR, pestaña de revisión, integración con traducción | 2-3 semanas |
| 9 | **Generación de subtítulos** | pysubs2, subtitle_splitter.py (división inteligente), exportación multi-formato | 2 semanas |
| 10 | **Vista previa** | Reproductor con overlay sincronizado, timeline con zoom | 1-2 semanas |
| 11 | **Exportación** | Incrustación vía FFmpeg, selección códec/GPU/CPU | 1-2 semanas |
| 12 | **Procesamiento por lotes** | Cola persistente, pausar/reanudar/cancelar | 2 semanas |
| 13 | **Descarga de modelos / Gestor de modelos IA** | Pestaña completa (sección 8), verificación de integridad | 1-2 semanas |
| 14 | **Optimización para videos largos (2h+)** | Chunking definitivo, streaming de resultados, límites de RAM/hilos configurables | 2-3 semanas |
| 15 | **Funciones avanzadas** | TTS (Piper/Coqui), diarización, denoise/demucs, base para doblaje/clonación/sincronización labial a futuro | continuo, post-v1.0 |

> Cada fase entrega una app ejecutable y probable en sí misma, siguiendo tu criterio de "funcional antes de complejo". La estimación total ronda **5-6 meses** para llegar a una v1.0 estable con OCR y gestor de modelos incluidos (un poco más que v1 por el alcance ampliado, pero con menos riesgo de retrabajo).

---

## 12. Arquitectura preparada para funciones futuras

Gracias al Plugin Registry, estas funciones no requieren rediseño, solo nuevos plugins + nuevas pestañas:

- **Doblaje automático con IA**: nuevo `TTSEngine` + pipeline que reemplaza el audio original por el generado, respetando timestamps.
- **Clonación de voz**: variante de Coqui TTS (XTTS) que ya soporta esto — se añadiría como opción dentro del plugin TTS existente.
- **Sincronización labial**: módulo posterior que consume el video + audio doblado (fuera del alcance de v1, pero la arquitectura de "etapas independientes con caché" ya lo permite encajar como una etapa más).
- **Narraciones/generación de voz en off**: reutiliza el mismo `TTSEngine`.
- **Detección de múltiples hablantes**: `DiarizationEngine` (pyannote.audio) ya contemplado en `engines/audio/`.
- **Eliminación de ruido / separación música-voz**: `DenoiseEngine` (noisereduce/Demucs) ya contemplado, útil también como preprocesamiento antes de doblaje.

---

## Próximo paso

Con este plan v2 aprobado, empezaríamos por la **Fase 1 (Arquitectura base)**: scaffolding del proyecto con el Plugin Registry ya definido (aunque solo tenga un plugin real, Faster-Whisper, los demás como stubs), y la Fase 2 (gestión de proyectos), que es la base sobre la que todo lo demás se construye según tu orden propuesto.

¿Empezamos con el scaffolding (Fase 1) y código real del Plugin Registry + primer plugin (Faster-Whisper)?
