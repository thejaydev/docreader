import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

export const server = setupServer(
  http.get("*/api/v1/projects", () => HttpResponse.json({ items: [], next_cursor: null })),
  http.get("*/api/v1/documents/limits", () => HttpResponse.json({ max_upload_mb: 20 })),
  http.get("*/api/v1/settings/defaults", () =>
    HttpResponse.json({
      defaults: { chunk_size: 800, chunk_overlap: 120, top_k: 4, temperature: 0.1 },
      limits: {
        chunk_size: { min: 200, max: 2000 },
        chunk_overlap: { min: 0, max_share_of_chunk_size: 0.5 },
        top_k: { min: 1, max: 10 },
        temperature: { min: 0, max: 1 },
      },
      strategies: ["simple", "hybrid"],
    }),
  ),
);
