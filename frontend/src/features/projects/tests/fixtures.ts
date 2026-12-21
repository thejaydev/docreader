import type { Project, ProjectSettings, SettingDefaults } from "../schemas";

export function makeProject(overrides: Partial<Project> = {}): Project {
  return {
    id: "c2a7e4b1-93d5-4f68-8a1c-5e0b7d2f9a34",
    name: "Monsoon Rainfall Study",
    description: "Rainfall reports from 1990 to 2025.",
    default_strategy: "simple",
    created_at: "2026-12-18T09:14:22Z",
    updated_at: "2026-12-19T08:02:41Z",
    ...overrides,
  };
}

export const coastal = makeProject({
  id: "d3b8f5c2-a4e6-4079-9b2d-6f1c8e3a0b45",
  name: "Coastal Erosion Survey",
  description: "",
});

export const settings: ProjectSettings = {
  chunk_size: 800,
  chunk_overlap: 120,
  top_k: 4,
  temperature: 0.1,
  settings_version: 1,
  updated_at: "2026-12-19T08:02:41Z",
};

export const defaults: SettingDefaults = {
  defaults: { chunk_size: 800, chunk_overlap: 120, top_k: 4, temperature: 0.1 },
  limits: {
    chunk_size: { min: 200, max: 2000 },
    chunk_overlap: { min: 0, max_share_of_chunk_size: 0.5 },
    top_k: { min: 1, max: 10 },
    temperature: { min: 0, max: 1 },
  },
  strategies: ["simple"],
};

export function errorBody(code: string, message: string, field?: string) {
  return {
    code,
    message,
    trace_id: "b7e2",
    ...(field && { field_errors: [{ field, message }] }),
  };
}
