import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import "@/styles/index.css";

import { App } from "@/app/App";
import { createBrowserAppRouter } from "@/app/router";
import { StartupError } from "@/app/StartupError";
import { ConfigError, getEnv } from "@/lib/config/env";

const container = document.getElementById("root");
if (!container) throw new Error("Missing #root element in index.html.");
const root = createRoot(container);

try {
  getEnv();
  root.render(
    <StrictMode>
      <App router={createBrowserAppRouter()} />
    </StrictMode>,
  );
} catch (error) {
  if (!(error instanceof ConfigError)) throw error;
  root.render(<StartupError message={error.message} />);
}
