import { useState } from "react";

import { useToast } from "@/components/toast/toast";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/errors";

import type { ProjectDetails, SettingChanges } from "../api";
import {
  useProjectSettings,
  useSettingDefaults,
  useUpdateProject,
  useUpdateSettings,
} from "../hooks/useProjects";
import type { Project } from "../schemas";
import { ProjectForm } from "./ProjectFormDialog";
import { SettingInputs } from "./SettingInputs";
import { StrategyField } from "./StrategyField";
import { FIELDS, toSettings, toValues, validate } from "./settingsRules";
import type { Errors, Values } from "./settingsRules";

interface ProjectSettingsDialogProps {
  project: Project;
  onClose: () => void;
  onSettingsSaved?: () => void;
}

/** Name, description and retrieval settings of a project, saved together. */
export function ProjectSettingsDialog(props: ProjectSettingsDialogProps) {
  const { project, onClose } = props;
  const toasts = useToast();
  const settings = useProjectSettings(project.id);
  const rules = useSettingDefaults();
  const updateProject = useUpdateProject(project.id);
  const updateSettings = useUpdateSettings(project.id);
  // Only what the user typed is stored; everything else shows what is saved.
  const [typed, setTyped] = useState<Partial<Values>>({});
  const [errors, setErrors] = useState<Errors>({});
  const [strategy, setStrategy] = useState(project.default_strategy);
  const values = settings.data && rules.data && { ...toValues(settings.data), ...typed };
  const failed = (settings.isError && !settings.isFetching) || (rules.isError && !rules.isFetching);

  async function save(details: ProjectDetails) {
    if (!values) return;
    const detailChanges: Partial<ProjectDetails> = {};
    if (details.name !== project.name) detailChanges.name = details.name;
    if (details.description !== project.description) {
      detailChanges.description = details.description;
    }
    if (strategy !== project.default_strategy) detailChanges.default_strategy = strategy;
    const next = toSettings(values, settings.data);
    const settingChanges: SettingChanges = {};
    for (const { name } of FIELDS) {
      if (next[name] !== settings.data[name]) settingChanges[name] = next[name];
    }

    const detailsChanged = Object.keys(detailChanges).length > 0;
    const settingsChanged = Object.keys(settingChanges).length > 0;
    if (detailsChanged) await updateProject.mutateAsync(detailChanges);
    if (settingsChanged) {
      try {
        await updateSettings.mutateAsync(settingChanges);
      } catch (error) {
        if (!(error instanceof ApiError && error.code === "invalid_settings")) throw error;
        setErrors({ chunk_overlap: error.message });
        return;
      }
      props.onSettingsSaved?.();
    }
    if (detailsChanged || settingsChanged) {
      toasts.show({ id: "project-saved", kind: "success", message: "Project saved." });
    }
    onClose();
  }

  return (
    <ProjectForm
      title="Project settings"
      description="Changing chunk size or overlap means sources must be indexed again."
      submitLabel="Save changes"
      initial={project}
      pending={updateProject.isPending || updateSettings.isPending}
      onClose={onClose}
      ready={values !== undefined}
      checkExtra={() => {
        if (!values) return false;
        const found = validate(values, rules.data);
        setErrors(found);
        return Object.keys(found).length === 0;
      }}
      onSubmit={save}
    >
      {values ? (
        <>
          <StrategyField value={strategy} onChange={setStrategy} />
          <SettingInputs
            values={values}
            errors={errors}
            onChange={(name, value) => {
              setTyped((current) => ({ ...current, [name]: value }));
            }}
          />
        </>
      ) : failed ? (
        <LoadFailure
          message="Couldn't load the settings."
          onRetry={() => {
            void settings.refetch();
            void rules.refetch();
          }}
        />
      ) : (
        <div role="status" aria-label="Loading settings" className="space-y-4">
          <Skeleton className="h-11" />
          <Skeleton className="h-11" />
        </div>
      )}
    </ProjectForm>
  );
}
