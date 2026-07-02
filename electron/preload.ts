/**
 * Preload script: puente seguro entre el proceso principal (Node) y el
 * renderer (React), usando contextBridge para no exponer Node.js
 * directamente al contenido web por seguridad.
 */
import { contextBridge, ipcRenderer, webUtils } from "electron";

contextBridge.exposeInMainWorld("subforge", {
  platform: process.platform,
  backendPort: 8756,

  /**
   * Devuelve la ruta absoluta en disco de un File del navegador (por
   * ejemplo, arrastrado y soltado). Necesario porque en Electron con
   * contextIsolation el objeto File no expone .path directamente; hay
   * que pasarlo por webUtils desde el proceso con privilegios.
   */
  getPathForFile: (file: File): string => webUtils.getPathForFile(file),

  /** Abre el diálogo nativo de "Abrir archivo" filtrado a videos. */
  selectVideoFiles: (): Promise<string[]> => ipcRenderer.invoke("dialog:selectVideos"),
});
