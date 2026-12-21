import { Fragment } from "react";
import { AnimatePresence } from "motion/react";
import { ArrowLeft, FolderOpen, SearchCheck, Settings, Trash2 } from "lucide-react";
import { Tabs } from "radix-ui";
import { useState } from "react";
import type { ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { z } from "zod";

import { useErrorToast } from "@/components/toast/useErrorToast";
import { Button } from "@/components/ui/button";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { RowMenu } from "@/components/ui/row-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/errors";

import type { Strategy } from "@/lib/strategy";

import { useProject } from "../hooks/useProjects";
import { DeleteProjectDialog } from "./DeleteProjectDialog";
import { ProjectSettingsDialog } from "./ProjectSettingsDialog";

const TAB_CLASS =
  "min-h-11 border-2 border-foreground px-4 text-sm font-bold tracking-wider uppercase data-[state=active]:bg-foreground data-[state=active]:text-background";

function BackToDashboard() {
  return (
    <Button asChild variant="link" size="sm" className="self-start">
      <Link to="/">
        <ArrowLeft aria-hidden="true" />
        Dashboard
      </Link>
    </Button>
  );
}

function MissingProject() {
  return (
    <div className="flex flex-col gap-4">
      <p className="text-lg font-bold">This project doesn't exist.</p>
      <BackToDashboard />
    </div>
  );
}

interface ProjectDetailPageProps {
  /** What the tabs show; supplied by the route so features stay independent. */
  renderChats: (projectId: string) => ReactNode;
  renderSources: (projectId: string) => ReactNode;
  renderRetrieval: (projectId: string, strategy: Strategy, onClose: () => void) => ReactNode;
  onSettingsSaved?: () => void;
}

function LoadedProject({ projectId, ...props }: ProjectDetailPageProps & { projectId: string }) {
  const project = useProject(projectId);
  const [params, setParams] = useSearchParams();
  const [dialog, setDialog] = useState<"settings" | "delete" | "retrieval" | null>(null);
  const missing = project.error instanceof ApiError && project.error.status === 404;
  useErrorToast(missing ? null : project.error, "project-load-error");
  const tab = params.get("tab") === "sources" ? "sources" : "chats";
  const close = () => {
    setDialog(null);
  };

  if (missing) return <MissingProject />;
  if (project.isPending) {
    return (
      <div role="status" aria-label="Loading project" className="mx-auto max-w-3xl space-y-4">
        <Skeleton className="h-8 w-64 max-w-full" />
        <Skeleton className="h-40" />
      </div>
    );
  }
  if (!project.data) {
    return (
      <LoadFailure
        message="Couldn't load this project."
        onRetry={() => {
          void project.refetch();
        }}
      />
    );
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header className="space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <FolderOpen aria-hidden="true" className="size-6 shrink-0" />
          <h1 className="min-w-0 flex-1 text-2xl font-bold tracking-tight break-words uppercase">
            {project.data.name}
          </h1>
          <Button
            variant="secondary"
            onClick={() => {
              setDialog("settings");
            }}
          >
            <Settings aria-hidden="true" />
            Settings
          </Button>
          <RowMenu
            label="Project options"
            items={[
              {
                label: "Test retrieval",
                icon: SearchCheck,
                onSelect: () => {
                  setDialog("retrieval");
                },
              },
              {
                label: "Delete project",
                icon: Trash2,
                onSelect: () => {
                  setDialog("delete");
                },
              },
            ]}
          />
        </div>
        {project.data.description && (
          <p className="text-sm break-words whitespace-pre-wrap text-muted-foreground">
            {project.data.description}
          </p>
        )}
      </header>
      <Tabs.Root
        value={tab}
        onValueChange={(next) => {
          setParams(next === "chats" ? {} : { tab: next }, { replace: true });
        }}
      >
        <Tabs.List aria-label="Project sections" className="mb-6 flex gap-2">
          <Tabs.Trigger value="chats" className={TAB_CLASS}>
            Chats
          </Tabs.Trigger>
          <Tabs.Trigger value="sources" className={TAB_CLASS}>
            Sources
          </Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value="chats">{props.renderChats(projectId)}</Tabs.Content>
        <Tabs.Content value="sources">{props.renderSources(projectId)}</Tabs.Content>
      </Tabs.Root>
      <AnimatePresence>
        {dialog === "settings" && (
          <ProjectSettingsDialog
            key="settings"
            project={project.data}
            onClose={close}
            onSettingsSaved={props.onSettingsSaved}
          />
        )}
        {dialog === "delete" && (
          <DeleteProjectDialog key="delete" project={project.data} onClose={close} />
        )}
        {dialog === "retrieval" && (
          <Fragment key="retrieval">
            {props.renderRetrieval(projectId, project.data.default_strategy, close)}
          </Fragment>
        )}
      </AnimatePresence>
    </div>
  );
}

export function ProjectDetailPage(props: ProjectDetailPageProps) {
  const projectId = z.uuid().safeParse(useParams().projectId);
  if (!projectId.success) return <MissingProject />;
  return <LoadedProject key={projectId.data} projectId={projectId.data} {...props} />;
}
