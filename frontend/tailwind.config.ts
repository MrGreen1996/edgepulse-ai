import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#090D16",
        surface: "#111827",
        borderSubtle: "#1E293B",
        emeraldAccent: "#10B981",
        crimsonAccent: "#EF4444",
        amberAccent: "#F59E0B",
        cyanAccent: "#06B6D4",
      },
      fontFamily: {
        sans: ["Vazirmatn", "Inter", "system-ui", "sans-serif"],
        en: ["Inter", "system-ui", "sans-serif"],
        fa: ["Vazirmatn", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
