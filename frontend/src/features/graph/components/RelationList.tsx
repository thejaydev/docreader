import { Button } from "@/components/ui/button";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { Skeleton } from "@/components/ui/skeleton";

import { useRelations } from "../hooks/useGraph";

/** What the finished graph holds, each relationship with the sentence it was read from. */
export function RelationList({ projectId }: { projectId: string }) {
  const relations = useRelations(projectId, true);
  if (relations.isPending) return <Skeleton className="h-24" />;
  if (relations.isError && relations.data === undefined) {
    return (
      <LoadFailure
        message="Couldn't load the relationships."
        onRetry={() => {
          void relations.refetch();
        }}
      />
    );
  }
  const items = relations.data.pages.flatMap((page) => page.items);
  return (
    <div className="space-y-2">
      <ul className="space-y-2">
        {items.map((item) => (
          <li key={item.id} className="space-y-0.5 border-2 border-input p-2 text-xs">
            <p className="font-bold break-words">
              {`${item.source_name} —${item.relation}→ ${item.target_name}`}
            </p>
            <p className="text-muted-foreground">{`${item.document_name} · page ${item.page.toString()}`}</p>
            <p className="break-words">{`“${item.quote}”`}</p>
          </li>
        ))}
      </ul>
      {relations.hasNextPage && (
        <Button
          variant="link"
          size="sm"
          loading={relations.isFetchingNextPage}
          onClick={() => {
            void relations.fetchNextPage();
          }}
        >
          Show more
        </Button>
      )}
    </div>
  );
}
