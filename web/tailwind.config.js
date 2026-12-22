/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: "#D94E1F",
          dark: "#B83F16",
          soft: "#FFF3EE",
        },
        ink: "#18181B",
        muted: "#6B7280",
      },
      boxShadow: {
        card: "0 4px 20px rgba(24, 24, 27, 0.06)",
        cardHover: "0 12px 32px rgba(24, 24, 27, 0.11)",
        float: "0 16px 40px rgba(217, 78, 31, 0.25)",
      },
    },
  },
  plugins: [],
};
