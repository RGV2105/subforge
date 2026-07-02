# SubForge — Fases 1 a 7: hasta Traducción y editor bilingüe

Electron + React + TypeScript + Tailwind en el frontend, FastAPI + Plugin
Registry en el backend.

---

## Qué incluye esta entrega

### Fases 1-6 (resumen)
Plugin Registry, proyectos con backups, importación de video, extracción
de audio, transcripción con Faster-Whisper, editor de transcripción
completo (edición, unir/dividir, buscar/reemplazar, deshacer/rehacer,
corrector ortográfico) — todo esto ya lo confirmaste funcionando.

### Fase 7 — Traducción (nuevo)
- **NLLB-200 (600M, distilled)** integrado como motor real de traducción
  en el Plugin Registry — vas a verlo en Home junto a los 6 de Whisper
  (7 motores en total ahora).
- **Cache Manager simplificado** (plan v2, sección 5): traducir un video
  por defecto **solo traduce los segmentos nuevos o editados** desde la
  última traducción (`translation_dirty`), no todo el video de nuevo.
  Verifiqué esto explícitamente: edité una sola línea de un video de 2
  segmentos ya traducido, volví a traducir, y **solo se re-tradujo esa
  línea** — la otra quedó intacta.
- **Editor bilingüe**: en el editor de transcripción (Fase 6), ahora hay
  un botón de "traducción" (ícono de globo) en la barra superior que
  muestra una segunda columna editable con el texto traducido, lado a
  lado con el original — se activa automáticamente si el video ya tiene
  alguna traducción. Editar la traducción a mano la marca como
  "correcta" (ya no se re-traduce); editar el original la marca como
  pendiente de actualizar.
- **Panel de traducción** en cada tarjeta de video (junto a los de audio
  y transcripción): elige idioma de destino, traduce, progreso en vivo,
  e indicador "Traducido a en (8/10)" mostrando cuántos segmentos están
  al día.

**Nota sobre alcance**: el plan original menciona varios motores de
traducción (NLLB-200, M2M100, Argos Translate, MarianMT). Esta fase
implementa **NLLB-200 real y completo** (el motor "principal" según el
plan, por su cobertura de idiomas). Argos Translate maneja sus modelos
por *par de idiomas* en vez de un peso único descargable — es
arquitectónicamente distinto al patrón "un motor, un peso" que usa el
Gestor de modelos IA, así que lo dejo para una fase de refinamiento
posterior en vez de integrarlo a medias. La arquitectura de plugins ya
está lista para recibirlo cuando corresponda: es un archivo nuevo en
`engines/translation/` más una línea de registro, sin tocar nada más.

**Ya validado en este entorno:**
- ✅ 7 motores registrados correctamente (6 Whisper + 1 NLLB-200).
- ✅ Flujo completo: transcribir → traducir → verificar que el video y
  el manifest del proyecto reflejan el idioma de destino y el conteo de
  segmentos traducidos.
- ✅ Cache Manager confirmado con una prueba específica: solo se
  re-traduce lo que cambió, no el video completo.
- ✅ Frontend compila sin errores y build de producción exitoso.
- ✅ Probé con un servidor real corriendo (no solo pruebas internas),
  incluyendo la respuesta completa de la API con los campos nuevos.

**Pendiente de probar en tu máquina**: la descarga real de NLLB-200
(pesa ~2.4GB, va a tardar varios minutos) y una traducción real — como
con Whisper, este sandbox no tiene acceso a Hugging Face para bajar
pesos, así que validé toda la tubería con datos simulados en el límite
exacto donde entra la inferencia real.

---

## ⚠️ Instalación: dependencias nuevas y pesadas

Esta fase agrega `transformers`, `sentencepiece` y **`torch`** a
`requirements.txt` — son necesarias para NLLB-200. `torch` es grande
(la build CPU de pip pesa varios cientos de MB) y puede tardar bastante
en instalar/descargar. Es normal que `scripts\install.bat` tarde más
esta vez.

1. Reemplaza la carpeta del proyecto con el contenido de este zip.
2. `scripts\install.bat` — dale tiempo, en esta fase instala bastante
   más que antes.
3. `scripts\start.bat`.
4. En Home vas a ver 7 tarjetas de motores; descarga NLLB-200 cuando
   quieras traducir (aparte de al menos un modelo Whisper para
   transcribir, si no lo hiciste ya).

---

## Cómo probar el flujo completo

1. En Home, descarga "NLLB-200 (600M, distilled)" — la descarga es
   grande, dale tiempo.
2. Entra a "corto", en la tarjeta de tu video ya transcrito vas a ver un
   nuevo panel "Traducir" debajo del de transcripción.
3. Elige el idioma de destino (ej. Inglés) y dale a "Traducir".
4. Al terminar, vas a ver "Traducido a en (N/N)".
5. Click en "Editar" para abrir el editor, y en el ícono de globo en la
   barra superior para mostrar la columna de traducción al lado del
   original.
6. Corrige alguna línea del original y guarda — deberías ver que al
   volver al panel de traducción en la tarjeta, ahora dice algo como
   "Traducido a en (N-1/N)" reflejando que una línea quedó pendiente.
   Dale a "Actualizar" y solo esa línea se vuelve a traducir.

---

## Estructura relevante de esta entrega

```
subforge/backend/app/
├── engines/translation/nllb_engine.py   # NUEVO — motor real NLLB-200
├── engines/registry.py                   # + registro de NLLB-200 (actualizado)
├── services/
│   ├── history_service.py                # NUEVO — historial compartido
│   ├── translation_service.py            # NUEVO — Cache Manager de traducción
│   └── transcription_service.py          # + soporte text_translated en save_segments
└── api/translation.py                     # NUEVO

subforge/src/
├── components/
│   ├── TranslationPanel.tsx               # NUEVO
│   ├── SegmentEditorRow.tsx                # + segunda columna bilingüe (actualizado)
│   └── VideoCard.tsx                       # + TranslationPanel (actualizado)
└── pages/TranscriptionEditor.tsx           # + toggle de traducción, autosave bilingüe
```

## Próximos pasos (Fase 8 del plan: OCR)

- Extracción periódica de frames del video.
- PaddleOCR/EasyOCR como nuevos plugins del registry (categoría OCR, ya
  definida en `engines/base.py` desde la Fase 1).
- Pestaña de revisión de texto detectado en pantalla, con traducción
  opcional reutilizando el mismo NLLB-200 de esta fase.
