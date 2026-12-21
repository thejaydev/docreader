import { AnimatePresence } from "motion/react";
import { Folder, FolderOpen, Pencil, Plus, Trash2 } from "lucide-react";
import { useCallback, useState } from "react";
import type { ReactNode } from "react";
import { NavLink, useMatch, useNavigate } from "react-router";

import { useErrorToast } from "@/components/toast/useErrorToast";
import { Button } from "@/components/ui/button";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { RowMenu } from "@/components/ui/row-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { useReachEnd } from "@/lib/hooks/useReachEnd";
import { cn } from "@/lib/utils";

import { useProjectList } from "../hooks/useProjects";
import type { Project } from "../schemas";
import { DeleteProjectDialog } from "./DeleteProjectDialog";
import { CreateProjectDialog, EditProjectDialog } from "./ProjectFormDialog";

const SKELETON_ROWS = 3;

type OpenDialog = { kind: "create" } | { kind: "edit" | "delete"; project: Project };

type RenderNested = (projectId: string) => ReactNode;

interface ProjectRowProps {
  project: Project;
  onNavigate?: () => void;
  onChoose: (dialog: OpenDialog) => void;
  renderNested?: RenderNested;
}

function ProjectRow({ project, onNavigate, onChoose, renderNested }: ProjectRowProps) {
  const open = useMatch(`/projects/${project.id}/*`) !== null;
  const onProjectPage = useMatch(`/projects/${project.id}`) !== null;
  return (
    <li>
      <div
        className={cn(
          "flex items-center gap-1 border-2",
          onProjectPage && "border-foreground bg-foreground text-background",
          open && !onProjectPage && "border-foreground font-bold",
          !open && "border-transparent hover:border-foreground",
        )}
      >
        <NavLink
          to={`/projects/${project.id}`}
          end
          onClick={onNavigate}
          title={project.name}
          className="flex min-h-10 min-w-0 flex-1 items-center gap-2 px-2 text-sm"
        >
          {open ? (
            <FolderOpen aria-hidden="true" className="size-4 shrink-0" />
          ) : (
            <Folder aria-hidden="true" className="size-4 shrink-0" />
          )}
          <span className="truncate">{project.name}</span>
        </NavLink>
        <RowMenu
          label={`Options for ${project.name}`}
          items={[
            {
              label: "Rename",
              icon: Pencil,
              onSelect: () => {
                onChoose({ kind: "edit", project });
              },
            },
            {
              label: "Delete",
              icon: Trash2,
              onSelect: () => {
                onChoose({ kind: "delete", project });
              },
            },
          ]}
        />
      </div>
      {open && renderNested?.(project.id)}
    </li>
  );
}

/** The sidebar's project folders, newest first, loading more as the list is scrolled. */
interface ProjectNavProps {
  onNavigate?: () => void;
  /** What sits under the open project; supplied by the shell. */
  renderNested?: RenderNested;
}

export function ProjectNav({ onNavigate, renderNested }: ProjectNavProps) {
  const projects = useProjectList();
  const navigate = useNavigate();
  const [dialog, setDialog] = useState<OpenDialog | null>(null);
  useErrorToast(projects.error, "projects-load-error");
  const { fetchNextPage, hasNextPage, isFetchingNextPage, isError } = projects;
  const loadMore = useCallback(() => {
    void fetchNextPage();
  }, [fetchNextPage]);
  // After a failed page, loading more waits for the user instead of retrying on every scroll.
  const marker = useReachEnd(loadMore, hasNextPage && !isFetchingNextPage && !isError);
  const items = projects.data?.pages.flatMap((page) => page.items);
  const close = () => {
    setDialog(null);
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2 pl-3">
        <h2 className="text-xs font-bold tracking-wider text-muted-foreground uppercase">
          Projects
        </h2>
        <Button
          variant="ghost"
          size="icon"
          aria-label="New project"
          title="New project"
          onClick={() => {
            setDialog({ kind: "create" });
          }}
        >
          <Plus aria-hidden="true" />
        </Button>
      </div>

      {projects.isPending && (
        <div role="status" aria-label="Loading projects" className="space-y-2">
          {Array.from({ length: SKELETON_ROWS }, (_, index) => (
            <Skeleton key={index} className="h-10" />
          ))}
        </div>
      )}

      {projects.isError && !projects.isFetching && (
        <LoadFailure
          message="Couldn't load your projects."
          onRetry={() => {
            void (items === undefined ? projects.refetch() : fetchNextPage());
          }}
        />
      )}

      {items?.length === 0 && <p className="px-3 text-xs text-muted-foreground">No projects yet</p>}

      {items !== undefined && items.length > 0 && (
        <ul className="space-y-1">
          {items.map((project) => (
            <ProjectRow
              key={project.id}
              project={project}
              onNavigate={onNavigate}
              onChoose={setDialog}
              renderNested={renderNested}
            />
          ))}
        </ul>
      )}

      {hasNextPage && (
        <div ref={marker}>
          <Button variant="link" size="sm" loading={isFetchingNextPage} onClick={loadMore}>
            Show more
          </Button>
        </div>
      )}

      <AnimatePresence>
        {dialog?.kind === "create" && (
          <CreateProjectDialog
            key="create"
            onClose={close}
            onCreated={(project) => {
              onNavigate?.();
              void navigate(`/projects/${project.id}`);
            }}
          />
        )}
        {dialog?.kind === "edit" && (
          <EditProjectDialog key="edit" project={dialog.project} onClose={close} />
        )}
        {dialog?.kind === "delete" && (
          <DeleteProjectDialog key="delete" project={dialog.project} onClose={close} />
        )}
      </AnimatePresence>
    </div>
  );
}
