/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Paleta base de la app - modo oscuro por defecto (ver plan v1, sección 5)
        surface: {
          DEFAULT: "#0f1115",
          raised: "#171a21",
          border: "#262a34",
        },
        accent: {
          DEFAULT: "#6366f1",
          hover: "#818cf8",
        },
      },
    },
  },
  plugins: [],
};
