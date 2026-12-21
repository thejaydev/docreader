import { z } from "zod";

import { apiRequest } from "@/lib/api/client";
import type { Strategy } from "@/lib/strategy";

import {
  projectPageSchema,
  projectSchema,
  projectSettingsSchema,
  settingDefaultsSchema,
} from "./schemas";
import type { ProjectSettings, SettingDefaults } from "./schemas";

export interface ProjectDetails {
  name: string;
  description: string;
  default_strategy?: Strategy;
}

export type SettingChanges = Partial<
  Pick<ProjectSettings, "chunk_size" | "chunk_overlap" | "top_k" | "temperature">
>;

function projectPath(id: string): string {
  return `/projects/${encodeURIComponent(id)}`;
}

export function listProjects(cursor: string | null, signal: AbortSignal) {
  const query = cursor === null ? "" : `?${new URLSearchParams({ cursor }).toString()}`;
  return apiRequest(`/projects${query}`, projectPageSchema, { signal });
}

export function getProject(id: string, signal: AbortSignal) {
  return apiRequest(projectPath(id), projectSchema, { signal });
}

export type NewProject = ProjectDetails & SettingDefaults["defaults"];

export function createProject(details: NewProject) {
  return apiRequest("/projects", projectSchema, { method: "POST", body: details });
}

export function updateProject(id: string, changes: Partial<ProjectDetails>) {
  return apiRequest(projectPath(id), projectSchema, { method: "PATCH", body: changes });
}

export function deleteProject(id: string) {
  return apiRequest(projectPath(id), z.undefined(), { method: "DELETE" });
}

export function getProjectSettings(id: string, signal: AbortSignal) {
  return apiRequest(`${projectPath(id)}/settings`, projectSettingsSchema, { signal });
}

export function updateProjectSettings(id: string, changes: SettingChanges) {
  return apiRequest(`${projectPath(id)}/settings`, projectSettingsSchema, {
    method: "PATCH",
    body: changes,
  });
}

export function getSettingDefaults(signal: AbortSignal) {
  return apiRequest("/settings/defaults", settingDefaultsSchema, { signal });
}
