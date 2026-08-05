import vinext from "vinext";
import { defineConfig } from "vite";

// The dashboard is a standalone local web application. Its forecasting work
// is performed by dashboard_server.py on the same machine.
export default defineConfig({
  server: { host: "0.0.0.0" },
  plugins: [vinext()],
});
