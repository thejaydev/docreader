import { fileURLToPath } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

const TEST_API_BASE_PATH = "/api/v1";

export default defineConfig(({ command, mode }) => {
  const backendOrigin = loadEnv(mode, process.cwd(), "").BACKEND_ORIGIN;
  const serving = command === "serve" && !process.env.VITEST;
  if (serving && !backendOrigin) {
    throw new Error(
      "BACKEND_ORIGIN is not set. Copy .env.example to .env and set it to where the API runs.",
    );
  }
  const proxy = backendOrigin ? { "/api": { target: backendOrigin } } : undefined;

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
    },
    server: { port: 5173, strictPort: true, proxy },
    preview: { port: 4173, strictPort: true, proxy },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      include: ["src/**/*.test.{ts,tsx}"],
      restoreMocks: true,
      env: { VITE_API_BASE_PATH: TEST_API_BASE_PATH },
    },
  };
});
