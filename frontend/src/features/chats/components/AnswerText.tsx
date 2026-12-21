import { memo } from "react";
import Markdown from "react-markdown";
import type { Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import type { Source } from "../schemas";
import { CITATION_HREF, citesAny, remarkCitations } from "../utils/citations";
import { Citation } from "./Citation";

const BLOCK_STYLES = [
  "space-y-3 text-sm leading-relaxed break-words",
  "[&_h1]:text-lg [&_h1]:font-bold [&_h2]:text-base [&_h2]:font-bold [&_h3]:font-bold",
  "[&_ul]:list-disc [&_ul]:pl-6 [&_ol]:list-decimal [&_ol]:pl-6 [&_li]:my-1",
  "[&_pre]:overflow-x-auto [&_pre]:border-2 [&_pre]:border-foreground [&_pre]:p-3",
  "[&_th]:border [&_th]:border-foreground [&_th]:px-2 [&_th]:py-1 [&_th]:text-left",
  "[&_td]:border [&_td]:border-foreground [&_td]:px-2 [&_td]:py-1",
].join(" ");

interface AnswerTextProps {
  content: string;
  sources: Source[];
  /** Show the source numbers after an answer that never cited them. */
  listUncited: boolean;
}

/** Model output: Markdown with no raw HTML, images or outside links. */
export const AnswerText = memo(function AnswerText({
  content,
  sources,
  listUncited,
}: AnswerTextProps) {
  const byNumber = new Map(sources.map((source) => [source.number, source]));
  const known = new Set(byNumber.keys());
  const components: Components = {
    a: ({ href, children }) => {
      const cited = href?.startsWith(CITATION_HREF)
        ? byNumber.get(Number(href.slice(CITATION_HREF.length)))
        : undefined;
      return cited ? <Citation source={cited} /> : <>{children}</>;
    },
    table: ({ children }) => (
      <div className="overflow-x-auto">
        <table className="w-full border-collapse">{children}</table>
      </div>
    ),
  };

  return (
    <div className={BLOCK_STYLES}>
      <Markdown
        remarkPlugins={[remarkGfm, remarkCitations(known)]}
        components={components}
        disallowedElements={["img"]}
      >
        {content}
      </Markdown>
      {listUncited && sources.length > 0 && !citesAny(content, known) && (
        <p className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
          Sources searched:
          {sources.map((source) => (
            <Citation key={source.number} source={source} />
          ))}
        </p>
      )}
    </div>
  );
});
