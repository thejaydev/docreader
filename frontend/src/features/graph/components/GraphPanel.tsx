import { CircleAlert, Network, TriangleAlert } from "lucide-react";
import { useState } from "react";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { Skeleton } from "@/components/ui/skeleton";
import { describeRequestFailure } from "@/lib/api/failureMessage";

import { useGraphStatus, useStartGraphBuild } from "../hooks/useGraph";
import type { GraphBuild, GraphStatus } from "../schemas";
import { RelationList } from "./RelationList";

function leftOut(build: GraphBuild): string {
  const parts = [
    [build.dropped_type, "unknown type"],
    [build.dropped_ends, "end not listed"],
    [build.dropped_quote, "quote not found"],
    [build.unreadable, "unreadable"],
  ] as const;
  const found = parts
    .filter(([count]) => count > 0)
    .map(([count, why]) => `${count.toString()} ${why}`);
  return found.length === 0 ? "Nothing was left out." : `Left out: ${found.join(", ")}`;
}

function Progress({ build }: { build: GraphBuild }) {
  return (
    <div className="space-y-2">
      <p className="text-sm">{`Reading passage ${build.chunk_done.toString()} of ${build.chunk_total.toString()}`}</p>
      <div
        role="progressbar"
        aria-label="Graph build"
        aria-valuemin={0}
        aria-valuemax={build.chunk_total}
        aria-valuenow={build.chunk_done}
        className="h-4 border-2 border-foreground"
      >
        <div
          className="h-full bg-foreground"
          style={{
            width: `${build.chunk_total === 0 ? 0 : (build.chunk_done / build.chunk_total) * 100}%`,
          }}
        />
      </div>
      <p className="text-xs text-muted-foreground">
        You can leave this page. The build keeps going.
      </p>
    </div>
  );
}

function Finished({ build }: { build: GraphBuild }) {
  return (
    <div className="space-y-1 text-sm">
      <p>
        {`${build.chunk_total.toString()} passages read · ${build.entity_count.toString()} entities · ${build.relation_count.toString()} relationships · ${build.model}`}
      </p>
      <p className="text-xs text-muted-foreground">{leftOut(build)}</p>
    </div>
  );
}

function Body({ status }: { status: GraphStatus }) {
  const { build } = status;
  if (build === null || status.status === "none") {
    return (
      <p className="text-sm text-muted-foreground">
        Reads every ready source and lists how things connect: what requires what, who is
        responsible for what. Graph RAG answers from it. Takes about 4 seconds per passage.
      </p>
    );
  }
  if (status.status === "queued" || status.status === "running") return <Progress build={build} />;
  if (status.status === "failed") {
    return (
      <div className="space-y-1 text-sm">
        <p className="flex items-start gap-1.5 text-destructive">
          <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          {build.error_message ?? "The build failed. Try again."}
        </p>
        {status.usable && <p className="text-xs">The last finished graph is still used.</p>}
      </div>
    );
  }
  return <Finished build={build} />;
}

function heading(status: GraphStatus): string {
  switch (status.status) {
    case "none":
      return "Not built";
    case "queued":
    case "running":
      return "Building…";
    case "failed":
      return "Build failed";
    case "ready":
      return "Ready";
  }
}

function actionLabel(status: GraphStatus): string {
  if (status.status === "none") return "Build graph";
  if (status.status === "queued" || status.status === "running") return "Building…";
  if (status.status === "failed") return "Try again";
  return "Rebuild";
}

/** The project's knowledge graph for Graph RAG: build it, watch it build, see what it holds. */
export function GraphPanel({ projectId }: { projectId: string }) {
  const toasts = useToast();
  const graph = useGraphStatus(projectId);
  const start = useStartGraphBuild(projectId);
  const [listing, setListing] = useState(false);

  async function build() {
    try {
      await start.mutateAsync();
    } catch (error) {
      toasts.show({ id: "graph-build-failed", kind: "error", ...describeRequestFailure(error) });
    }
  }

  if (graph.isPending) {
    return (
      <div role="status" aria-label="Loading knowledge graph">
        <Skeleton className="h-32" />
      </div>
    );
  }
  if (graph.isError) {
    return (
      <LoadFailure
        message="Couldn't load the knowledge graph."
        onRetry={() => {
          void graph.refetch();
        }}
      />
    );
  }
  const status = graph.data;
  const busy = status.status === "queued" || status.status === "running";
  return (
    <section
      aria-label="Knowledge graph"
      className="space-y-3 border-2 border-foreground bg-card p-4"
    >
      <h3 className="flex items-center gap-2 text-sm font-bold uppercase">
        <Network aria-hidden="true" className="size-4" />
        {`Knowledge graph · ${heading(status)}`}
      </h3>
      <Body status={status} />
      {status.out_of_date && status.usable && !busy && (
        <p className="flex items-center gap-1.5 border-2 border-dashed border-foreground p-2 text-xs">
          <TriangleAlert aria-hidden="true" className="size-4 shrink-0" />
          Sources changed since this graph was built. Rebuild to include them.
        </p>
      )}
      {status.usable && (
        <div className="space-y-2">
          <Button
            variant="link"
            size="sm"
            aria-expanded={listing}
            onClick={() => {
              setListing(!listing);
            }}
          >
            {listing ? "Hide relationships" : "Show relationships"}
          </Button>
          {listing && <RelationList projectId={projectId} />}
        </div>
      )}
      <Button
        variant={status.status === "ready" && !status.out_of_date ? "secondary" : "default"}
        disabled={busy}
        loading={start.isPending}
        onClick={() => {
          void build();
        }}
      >
        {actionLabel(status)}
      </Button>
    </section>
  );
}
