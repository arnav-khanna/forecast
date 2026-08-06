import vinext from "vinext";
import { defineConfig } from "vite";

// The dashboard is a standalone local web application. Its forecasting work
// is performed by dashboard_server.py on the same machine.
export default defineConfig({
  // Permit ngrok's generated public tunnel hostnames without accepting
  // arbitrary Host headers. This keeps the dashboard reachable after a
  // temporary tunnel is restarted with a different ngrok subdomain.
  server: {
    host: "0.0.0.0",
    allowedHosts: [".ngrok-free.app"],
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8090",
        changeOrigin: true,
      },
    },
  },
  plugins: [vinext()],
});
