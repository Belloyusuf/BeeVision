/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    // Django templates
    "./beevision/templates/**/*.html",
    // Any JS files that might contain Tailwind classes
    "./beevision/static/js/**/*.js",
  ],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        // BeeVision brand colours
        brand: {
          50:  "#fffbeb",
          100: "#fef3c7",
          200: "#fde68a",
          300: "#fcd34d",
          400: "#fbbf24",
          500: "#f59e0b",   // primary brand — amber-500
          600: "#d97706",
          700: "#b45309",
          800: "#92400e",
          900: "#78350f",
          950: "#451a03",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "sans-serif",
        ],
        mono: [
          "JetBrains Mono",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "monospace",
        ],
      },
      screens: {
        // Standard breakpoints; can be extended per design requirements
        xs: "480px",
      },
    },
  },
  plugins: [
    // require("@tailwindcss/forms"),        // add when form styling is needed
    // require("@tailwindcss/typography"),    // add for prose content areas
  ],
};
