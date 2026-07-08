# SubForge — Fase 14 + mejora: traducción automática opcional en OCR

Electron + React + TypeScript + Tailwind en el frontend, FastAPI + Plugin
Registry en el backend.

---

## Qué incluye esta entrega

### Fases 1-14 (resumen)
Todo lo confirmado hasta la Fase 14 (optimización para videos largos con
chunking y reensamblado de timestamps) — sin cambios respecto al zip
anterior.

### Mejora — Traducción automática opcional en OCR (nuevo, a pedido)
Ya existía (desde la Fase 8) la posibilidad de traducir el texto
detectado por OCR desde la página de revisión, con un botón "Traducir
todo" manual y aparte. Lo que pediste es integrarlo directamente en el
momento de analizar el video, como una opción — y eso es lo que agregué:

- En el panel **"Detectar texto en pantalla"** de cada video, ahora hay
  un checkbox **"Traducir automáticamente el texto detectado"**, con un
  selector de idioma de destino que aparece al activarlo.
- Es **completamente opcional**: si no lo marcás, el OCR funciona
  exactamente igual que antes (solo texto original). Si lo marcás, al
  terminar de detectar el texto, automáticamente se traduce todo de una
  sola vez, sin tener que ir después a la página de revisión a hacerlo
  a mano.
- **Fallo suave**: si la traducción no se puede aplicar (por ejemplo, no
  descargaste el motor de traducción), las detecciones OCR igual quedan
  guardadas — no se pierde el trabajo ya hecho. Se muestra un aviso
  explicando qué pasó, en vez de hacer fallar todo el análisis.
- El checkbox aparece deshabilitado (con una nota explicando por qué) si
  todavía no descargaste ningún motor de traducción en Home.

**Ya validado en este entorno:**
- ✅ **Caso exitoso**: OCR + traducción automática en la misma corrida —
  cada detección queda con su texto original y su traducción juntos.
- ✅ **Caso de fallo suave**: probé específicamente con el motor de
  traducción "no descargado" — confirmé que el job igual termina como
  "completado" (no como error), las detecciones OCR se conservan
  intactas, y el resultado incluye un mensaje claro de por qué no se
  tradujo.
- ✅ **Compatibilidad hacia atrás**: un pedido de OCR sin especificar
  traducción (como lo hacía el frontend antes de este cambio) sigue
  funcionando exactamente igual.
- ✅ Frontend compila sin errores y build de producción exitoso.

**Pendiente de probar en tu máquina**: usar la opción con un motor de
traducción real descargado y confirmar que el texto detectado y su
traducción se ven bien juntos en la página de revisión.

---

## Instalación / actualización

No hay dependencias nuevas. `scripts\install.bat` no debería tardar nada.

1. Reemplaza la carpeta del proyecto con el contenido de este zip.
2. `scripts\start.bat`.
3. En el panel de OCR de cualquier video, vas a ver el nuevo checkbox de
   traducción automática al desplegar las opciones.

---

## Cómo probar el flujo completo

1. Asegurate de tener descargado un motor OCR (ej. EasyOCR) y uno de
   traducción (ej. NLLB-200) en Home.
2. En un video, click en "Detectar texto en pantalla" para desplegar las
   opciones.
3. Marcá "Traducir automáticamente el texto detectado" y elegí el
   idioma de destino.
4. Click en "Analizar video" — el progreso va a mostrar primero el
   análisis de frames, y al final un paso extra de traducción.
5. Click en "Revisar" para ver cada detección con su texto original y,
   debajo, su traducción en cursiva.

---

## Estructura relevante de esta entrega

```
subforge/backend/app/
├── services/ocr_service.py   # + translate_to opcional en run_ocr(), fallo suave (actualizado)
└── api/ocr.py                 # + campos de traducción en RunOcrRequest (actualizado)

subforge/src/
├── components/OcrPanel.tsx    # + checkbox de traducción automática (actualizado)
└── components/VideoCard.tsx   # + pasa downloadedTranslationModels a OcrPanel (actualizado)
```

## Próximos pasos (Fase 15 del plan: Funciones avanzadas)

- Diarización (separar quién habla cuándo) con pyannote.audio.
- Reducción de ruido antes de transcribir.
- Base para doblaje automático con TTS (Piper/Coqui).
