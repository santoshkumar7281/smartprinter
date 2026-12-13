/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          50: "#F1F5F9",
          100: "#E2E8F0",
          200: "#CBD5E1",
          600: "#334155",
          700: "#1E293B",
          800: "#131C31",
          900: "#0B1324",
          950: "#070C18",
        },
        brand: {
          50: "#EFF6FF",
          100: "#DBEAFE",
          200: "#BFDBFE",
          500: "#3B82F6",
          600: "#2563EB",
          700: "#1D4ED8",
          800: "#1E40AF",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
      },
      boxShadow: {
        soft: "0 4px 24px -6px rgba(11, 19, 36, 0.08)",
        card: "0 1px 3px rgba(11, 19, 36, 0.05), 0 10px 24px -10px rgba(11, 19, 36, 0.08)",
      },
    },
  },
  plugins: [],
};
