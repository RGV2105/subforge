/**
 * Proceso principal de Electron.
 *
 * Responsabilidades:
 *  1. Lanzar el backend Python (FastAPI) como subproceso al arrancar.
 *  2. Esperar a que /api/health responda antes de mostrar la ventana,
 *     para no mostrar una UI que aún no tiene con quién hablar.
 *  3. Crear la ventana principal cargando el build de React (o el dev
 *     server de Vite en desarrollo).
 *  4. Apagar limpiamente el backend cuando se cierra la app.
 */
import { app, BrowserWindow, dialog, ipcMain } from "electron";
import { spawn, ChildProcessWithoutNullStreams } from "child_process";
import path from "path";

const VIDEO_EXTENSIONS = ["mp4", "mkv", "avi", "mov", "webm", "flv", "m4v"];

const isDev = process.env.NODE_ENV === "development";
const BACKEND_PORT = 8756;
const BACKEND_HEALTH_URL = `http://127.0.0.1:${BACKEND_PORT}/api/health`;

let backendProcess: ChildProcessWithoutNullStreams | null = null;
let mainWindow: BrowserWindow | null = null;

function startBackend(): void {
  if (isDev) {
    // En desarrollo, el backend se corre aparte con `npm run dev:backend`
    // (o manualmente con uvicorn) para poder ver sus logs e iterar rápido.
    console.log("[electron] modo desarrollo: se asume que el backend ya corre por separado.");
    return;
  }

  // En producción, el backend viene empaquetado con PyInstaller como un
  // ejecutable independiente dentro de resources/python-runtime/.
  const backendExecutable = path.join(
    process.resourcesPath,
    "python-runtime",
    process.platform === "win32" ? "subforge-backend.exe" : "subforge-backend"
  );

  backendProcess = spawn(backendExecutable, [], { stdio: "pipe" });
  backendProcess.stdout.on("data", (chunk) => console.log(`[backend] ${chunk}`));
  backendProcess.stderr.on("data", (chunk) => console.error(`[backend:err] ${chunk}`));
  backendProcess.on("exit", (code) => console.log(`[backend] terminó con código ${code}`));
}

async function waitForBackend(maxAttempts = 120, delayMs = 1000): Promise<boolean> {
  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    try {
      const res = await fetch(BACKEND_HEALTH_URL);
      if (res.ok) return true;
    } catch {
      // el backend aún no está listo, seguimos esperando
    }
    await new Promise((resolve) => setTimeout(resolve, delayMs));
  }
  return false;
}

async function createWindow(): Promise<void> {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1024,
    minHeight: 700,
    backgroundColor: "#0f1115", // evita el flash blanco al abrir (modo oscuro por defecto)
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  const ready = await waitForBackend();
  if (!ready) {
    console.error("[electron] el backend no respondió a tiempo. Se continúa de todas formas.");
  }

  if (isDev) {
    await mainWindow.loadURL("http://localhost:5173");
    mainWindow.webContents.openDevTools();
  } else {
    await mainWindow.loadFile(path.join(__dirname, "../dist/index.html"));
  }
}

app.whenReady().then(() => {
  startBackend();
  createWindow();

  // Diálogo nativo de selección de archivos (Fase 3: Importación de
  // videos). Devuelve rutas absolutas del sistema de archivos, que el
  // backend Python puede leer directamente sin necesidad de subir el
  // archivo por HTTP (los videos pueden pesar varios GB).
  ipcMain.handle("dialog:selectVideos", async () => {
    if (!mainWindow) return [];
    const result = await dialog.showOpenDialog(mainWindow, {
      title: "Seleccionar videos",
      properties: ["openFile", "multiSelections"],
      filters: [{ name: "Videos", extensions: VIDEO_EXTENSIONS }],
    });
    return result.canceled ? [] : result.filePaths;
  });

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (backendProcess) backendProcess.kill();
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  if (backendProcess) backendProcess.kill();
});
