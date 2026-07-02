export {};

declare global {
  interface Window {
    /**
     * Puente hacia el proceso principal de Electron, expuesto por
     * `electron/preload.ts`. Solo existe cuando la app corre dentro de
     * Electron — al correr en un navegador normal (`npx vite` sin
     * Electron) `window.subforge` será `undefined`, y los componentes
     * que dependen de él deben degradar con elegancia (feature detection).
     */
    subforge?: {
      platform: string;
      backendPort: number;
      getPathForFile: (file: File) => string;
      selectVideoFiles: () => Promise<string[]>;
    };
  }
}
