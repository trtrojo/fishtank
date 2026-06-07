/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
// Build output is committed into the Python package's static dir so the app
// runs node-free. base must match the FastAPI /static mount.
export default defineConfig({
    plugins: [react()],
    base: "/static/",
    build: {
        outDir: "../junior_sysadmin/static",
        emptyOutDir: true,
    },
    server: {
        port: 5173,
        proxy: {
            // One rule covers REST, the console WebSocket, and screenshots.
            "/api": { target: "http://127.0.0.1:8765", changeOrigin: true, ws: true },
        },
    },
    test: {
        globals: true,
        environment: "jsdom",
        setupFiles: "./vitest.setup.ts",
    },
});
