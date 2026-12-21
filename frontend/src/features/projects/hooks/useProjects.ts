import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createProject,
  deleteProject,
  getProject,
  getProjectSettings,
  getSettingDefaults,
  listProjects,
  updateProject,
  updateProjectSettings,
} from "../api";
import type { ProjectDetails, SettingChanges } from "../api";

const LIST_KEY = ["projects", "list"] as const;
const detailKey = (id: string) => ["projects", "detail", id] as const;
const settingsKey = (id: string) => ["projects", "settings", id] as const;

export function useProjectList() {
  return useInfiniteQuery({
    queryKey: LIST_KEY,
    queryFn: ({ pageParam, signal }) => listProjects(pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
}

export function useProject(id: string) {
  return useQuery({ queryKey: detailKey(id), queryFn: ({ signal }) => getProject(id, signal) });
}

export function useProjectSettings(id: string) {
  return useQuery({
    queryKey: settingsKey(id),
    queryFn: ({ signal }) => getProjectSettings(id, signal),
  });
}

export function useSettingDefaults() {
  return useQuery({
    queryKey: ["projects", "defaults"],
    queryFn: ({ signal }) => getSettingDefaults(signal),
  });
}

export function useCreateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createProject,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LIST_KEY }),
  });
}

export function useUpdateProject(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (changes: Partial<ProjectDetails>) => updateProject(id, changes),
    onSuccess: (project) => {
      queryClient.setQueryData(detailKey(id), project);
      return queryClient.invalidateQueries({ queryKey: LIST_KEY });
    },
  });
}

export function useDeleteProject(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => deleteProject(id),
    // Only the list is refetched: asking for the deleted project again would just answer 404.
    onSuccess: () => queryClient.resetQueries({ queryKey: LIST_KEY }),
  });
}

export function useUpdateSettings(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (changes: SettingChanges) => updateProjectSettings(id, changes),
    onSuccess: (settings) => {
      queryClient.setQueryData(settingsKey(id), settings);
    },
  });
}
