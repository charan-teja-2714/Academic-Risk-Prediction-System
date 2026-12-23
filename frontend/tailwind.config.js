/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["'Inter'", "system-ui", "-apple-system", "sans-serif"],
        mono: ["'JetBrains Mono'", "ui-monospace", "monospace"],
      },
      colors: {
        navy: {
          50: "#EEF3F8",
          100: "#D9E3EE",
          600: "#1D4ED8",
          700: "#1E3A5F",
          800: "#152D4B",
          900: "#0F2747",
          950: "#0A1A30",
        },
      },
    },
  },
  plugins: [],
};
