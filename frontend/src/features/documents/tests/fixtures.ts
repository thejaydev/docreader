import type { ProjectDocument } from "../schemas";

export function makeDocument(overrides: Partial<ProjectDocument> = {}): ProjectDocument {
  return {
    id: "a1f4c9d2-6b3e-4a87-9c15-8e2d0f7b4a61",
    name: "monsoon-2025.pdf",
    size_bytes: 482_113,
    page_count: 12,
    created_at: "2026-12-19T10:11:00Z",
    status: "ready",
    index_status: "ready",
    indexed_pages: null,
    error_code: null,
    job_id: null,
    ...overrides,
  };
}

export const scanned = makeDocument({
  id: "b2e5d0c3-7c4f-4b98-8d26-9f3e1a8c5b72",
  name: "old-gazette-scan.pdf",
  status: "failed",
  index_status: "failed",
  error_code: "no_text",
});
