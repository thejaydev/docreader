import { AnimatePresence } from "motion/react";
import { FileText, FolderMinus, Plus, RefreshCw, Trash2 } from "lucide-react";
import { useCallback, useState } from "react";

import { useToast } from "@/components/toast/toast";
import { useErrorToast } from "@/components/toast/useErrorToast";
import { Button } from "@/components/ui/button";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { RowMenu } from "@/components/ui/row-menu";
import type { RowMenuItem } from "@/components/ui/row-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { useReachEnd } from "@/lib/hooks/useReachEnd";

import { useProjectDocuments, useSourceAction } from "../hooks/useDocuments";
import type { SourceAction } from "../hooks/useDocuments";
import type { ProjectDocument } from "../schemas";
import { AddSourcesDialog } from "./AddSourcesDialog";
import { DeleteSourceDialog } from "./DeleteSourceDialog";
import { SourceStatus } from "./SourceStatus";

interface SourceRowProps {
  source: ProjectDocument;
  onAction: (action: SourceAction) => void;
  onDelete: () => void;
}

function SourceRow({ source, onAction, onDelete }: SourceRowProps) {
  const stale = source.index_status === "needs_reindex" || source.index_status === "failed";
  const items: RowMenuItem[] = [
    ...(stale
      ? [
          {
            label: "Re-index",
            icon: RefreshCw,
            onSelect: () => {
              onAction("reindex");
            },
          },
        ]
      : []),
    {
      label: "Remove from project",
      icon: FolderMinus,
      onSelect: () => {
        onAction("remove");
      },
    },
    { label: "Delete", icon: Trash2, onSelect: onDelete },
  ];
  return (
    <li className="flex items-start gap-3 border-2 border-foreground bg-card p-3">
      <FileText aria-hidden="true" className="mt-0.5 size-5 shrink-0" />
      <div className="min-w-0 flex-1 space-y-1">
        <p className="text-sm font-bold break-words">{source.name}</p>
        <p className="text-xs text-muted-foreground">
          {source.page_count === 1 ? "1 page" : `${source.page_count.toString()} pages`}
        </p>
        <SourceStatus source={source} />
      </div>
      <RowMenu label={`Options for ${source.name}`} items={items} />
    </li>
  );
}

/** The documents a project answers from, with adding, re-indexing and removing. */
export function ProjectSources({ projectId }: { projectId: string }) {
  const toasts = useToast();
  const sources = useProjectDocuments(projectId);
  const act = useSourceAction(projectId);
  const [adding, setAdding] = useState(false);
  const [deleting, setDeleting] = useState<ProjectDocument | null>(null);
  useErrorToast(sources.error, "sources-load-error");
  const { fetchNextPage, hasNextPage, isFetchingNextPage, isError } = sources;
  const loadMore = useCallback(() => {
    void fetchNextPage();
  }, [fetchNextPage]);
  const marker = useReachEnd(loadMore, hasNextPage && !isFetchingNextPage && !isError);
  const items = sources.data?.pages.flatMap((page) => page.items);

  async function perform(action: SourceAction, documentId: string) {
    try {
      await act.mutateAsync({ action, documentId });
    } catch (error) {
      toasts.show({
        id: "source-action-failed",
        kind: "error",
        ...describeRequestFailure(error),
      });
    }
  }

  const addButton = (
    <Button
      onClick={() => {
        setAdding(true);
      }}
    >
      <Plus aria-hidden="true" />
      Add sources
    </Button>
  );

  return (
    <div className="space-y-3">
      {sources.isPending && (
        <div role="status" aria-label="Loading sources" className="space-y-3">
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
        </div>
      )}
      {sources.isError && !sources.isFetching && (
        <LoadFailure
          message="Couldn't load the sources."
          onRetry={() => {
            void (items === undefined ? sources.refetch() : fetchNextPage());
          }}
        />
      )}
      {items?.length === 0 && (
        <div className="flex flex-col items-center gap-3 border-2 border-dashed border-foreground p-10 text-center">
          <p className="font-bold">Add sources to this project</p>
          <p className="text-sm text-muted-foreground">
            Upload PDFs for the project to search and answer from.
          </p>
          {addButton}
        </div>
      )}
      {items !== undefined && items.length > 0 && (
        <>
          <div className="flex justify-end">{addButton}</div>
          <ul className="space-y-3">
            {items.map((source) => (
              <SourceRow
                key={source.id}
                source={source}
                onAction={(action) => {
                  void perform(action, source.id);
                }}
                onDelete={() => {
                  setDeleting(source);
                }}
              />
            ))}
          </ul>
        </>
      )}
      {hasNextPage && (
        <div ref={marker}>
          <Button variant="link" size="sm" loading={isFetchingNextPage} onClick={loadMore}>
            Show more
          </Button>
        </div>
      )}
      <AnimatePresence>
        {adding && (
          <AddSourcesDialog
            key="add"
            projectId={projectId}
            onClose={() => {
              setAdding(false);
            }}
          />
        )}
        {deleting && (
          <DeleteSourceDialog
            key="delete"
            name={deleting.name}
            pending={act.isPending}
            onConfirm={async () => {
              await perform("delete", deleting.id);
              setDeleting(null);
            }}
            onClose={() => {
              setDeleting(null);
            }}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
