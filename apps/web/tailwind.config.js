export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        yc: {
          ink: "#17332d",
          muted: "#5b706a",
          mint: "#e8f5ee",
          lime: "#d9f36a",
          cream: "#fbfaf5",
          line: "#dce8e1",
        },
        brand: {
          50: "#eff8f1",
          100: "#e8f5ee",
          400: "#2e9676",
          500: "#1e8063",
          600: "#176b55",
          700: "#176b55",
          800: "#104c3e",
          900: "#17332d",
        },
      },
    },
  },
  plugins: [],
};
