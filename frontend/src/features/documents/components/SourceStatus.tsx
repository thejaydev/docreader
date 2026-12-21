import { Check, CircleAlert, Loader2, RefreshCw } from "lucide-react";

import type { ProjectDocument } from "../schemas";

const FAILURE_REASONS: Record<string, string> = {
  no_text: "no readable text. Scanned pages are not supported.",
  interrupted: "indexing was interrupted.",
  embedding_unavailable: "the embedding model is not installed on the server.",
  unreadable_pdf: "the PDF could not be read.",
};

export function SourceStatus({ source }: { source: ProjectDocument }) {
  const className = "flex items-center gap-1.5 text-xs";
  switch (source.index_status) {
    case "ready":
      return (
        <p className={className}>
          <Check aria-hidden="true" className="size-3.5" />
          Ready
        </p>
      );
    case "indexing":
      return (
        <p className={className}>
          <Loader2
            aria-hidden="true"
            className="size-3.5 animate-spin motion-reduce:animate-none"
          />
          {`Indexing ${(source.indexed_pages ?? 0).toString()} of ${source.page_count.toString()} pages`}
        </p>
      );
    case "needs_reindex":
      return (
        <p className={className}>
          <RefreshCw aria-hidden="true" className="size-3.5" />
          Needs re-index
        </p>
      );
    case "failed":
      return (
        <p className={`${className} text-destructive`}>
          <CircleAlert aria-hidden="true" className="size-3.5 shrink-0" />
          {`Failed: ${FAILURE_REASONS[source.error_code ?? ""] ?? "indexing did not finish."}`}
        </p>
      );
  }
}
