import { Save } from "lucide-react";
import { useId, useState } from "react";
import type { ReactNode, SubmitEvent } from "react";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { TextField } from "@/components/ui/TextField";
import { ApiError } from "@/lib/api/errors";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import type { Strategy } from "@/lib/strategy";

import type { ProjectDetails } from "../api";
import { useCreateProject, useSettingDefaults, useUpdateProject } from "../hooks/useProjects";
import type { Project } from "../schemas";
import { SettingInputs } from "./SettingInputs";
import { StrategyField } from "./StrategyField";
import { toSettings, toValues, validate } from "./settingsRules";
import type { Errors, Values } from "./settingsRules";

const MAX_NAME_LENGTH = 120;
const MAX_DESCRIPTION_LENGTH = 2000;
const NAME_TAKEN_MESSAGE = "You already have a project with that name.";

interface FormProps {
  title: string;
  description: string;
  submitLabel: string;
  initial: ProjectDetails;
  pending: boolean;
  /** Extra fields below the description. */
  children?: ReactNode;
  /** False while something the form needs is still missing. */
  ready?: boolean;
  /** Checks the extra fields, showing their errors; false stops the submit. */
  checkExtra?: () => boolean;
  onSubmit: (details: ProjectDetails) => Promise<void>;
  onClose: () => void;
}

export function ProjectForm(props: FormProps) {
  const toasts = useToast();
  const descriptionId = useId();
  const [name, setName] = useState(props.initial.name);
  const [description, setDescription] = useState(props.initial.description);
  const [nameError, setNameError] = useState<string>();

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (props.pending || props.ready === false) return;
    const details = { name: name.trim(), description: description.trim() };
    const extraPassed = props.checkExtra?.() ?? true;
    setNameError(details.name === "" ? "Enter a project name." : undefined);
    if (details.name === "" || !extraPassed) return;
    try {
      await props.onSubmit(details);
    } catch (error) {
      if (error instanceof ApiError && error.code === "project_name_taken") {
        setNameError(NAME_TAKEN_MESSAGE);
        return;
      }
      toasts.show({
        id: "project-save-failed",
        kind: "error",
        ...describeRequestFailure(error),
      });
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) props.onClose();
      }}
    >
      <DialogContent>
        <DialogTitle>{props.title}</DialogTitle>
        <DialogDescription>{props.description}</DialogDescription>
        <form
          noValidate
          onSubmit={(event) => {
            void handleSubmit(event);
          }}
          className="space-y-4"
        >
          <TextField
            label="Name"
            autoComplete="off"
            maxLength={MAX_NAME_LENGTH}
            value={name}
            error={nameError}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
          <div className="space-y-2">
            <Label htmlFor={descriptionId}>Description</Label>
            <textarea
              id={descriptionId}
              rows={4}
              maxLength={MAX_DESCRIPTION_LENGTH}
              value={description}
              onChange={(event) => {
                setDescription(event.target.value);
              }}
              className="w-full resize-y border-2 border-input bg-card px-3 py-2 text-base text-card-foreground outline-none"
            />
          </div>
          {props.children}
          <DialogFooter>
            <Button variant="ghost" onClick={props.onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={props.ready === false} loading={props.pending}>
              {!props.pending && <Save aria-hidden="true" />}
              {props.submitLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function CreateProjectDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated?: (project: Project) => void;
}) {
  const toasts = useToast();
  const create = useCreateProject();
  const rules = useSettingDefaults();
  // Only what the user typed is stored; everything else shows the server's default.
  const [typed, setTyped] = useState<Partial<Values>>({});
  const [strategy, setStrategy] = useState<Strategy>("simple");
  const [errors, setErrors] = useState<Errors>({});
  const values = rules.data && { ...toValues(rules.data.defaults), ...typed };
  return (
    <ProjectForm
      title="New project"
      description="A project holds its own documents, settings and chats."
      submitLabel="Create project"
      initial={{ name: "", description: "" }}
      pending={create.isPending}
      onClose={onClose}
      ready={values !== undefined}
      checkExtra={() => {
        if (!values) return false;
        const found = validate(values, rules.data);
        setErrors(found);
        return Object.keys(found).length === 0;
      }}
      onSubmit={async (details) => {
        if (!values) return;
        const project = await create.mutateAsync({
          ...details,
          ...toSettings(values),
          default_strategy: strategy,
        });
        toasts.show({
          id: "project-created",
          kind: "success",
          message: `Created ${details.name}.`,
        });
        onClose();
        onCreated?.(project);
      }}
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
      ) : rules.isError && !rules.isFetching ? (
        <LoadFailure
          message="Couldn't load the settings."
          onRetry={() => {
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

export function EditProjectDialog({ project, onClose }: { project: Project; onClose: () => void }) {
  const toasts = useToast();
  const update = useUpdateProject(project.id);
  return (
    <ProjectForm
      title="Edit project"
      description="Change the name or description."
      submitLabel="Save changes"
      initial={project}
      pending={update.isPending}
      onClose={onClose}
      onSubmit={async (details) => {
        const changes: Partial<ProjectDetails> = {};
        if (details.name !== project.name) changes.name = details.name;
        if (details.description !== project.description) changes.description = details.description;
        if (Object.keys(changes).length > 0) {
          await update.mutateAsync(changes);
          toasts.show({ id: "project-saved", kind: "success", message: "Project saved." });
        }
        onClose();
      }}
    />
  );
}
