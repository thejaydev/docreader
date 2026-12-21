/** Matches [1] and [1, 2] in an answer. */
const CITATION = /\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]/g;

export const CITATION_HREF = "#source-";

interface MarkdownNode {
  type: string;
  value?: string;
  url?: string;
  children?: MarkdownNode[];
}

const numbersIn = (group: string) => group.split(",").map((part) => Number(part.trim()));

export function citesAny(content: string, known: ReadonlySet<number>): boolean {
  return [...content.matchAll(CITATION)].some((match) =>
    numbersIn(match[1] ?? "").some((number) => known.has(number)),
  );
}

function splitText(text: string, known: ReadonlySet<number>): MarkdownNode[] {
  const nodes: MarkdownNode[] = [];
  let copied = 0;
  for (const match of text.matchAll(CITATION)) {
    const numbers = numbersIn(match[1] ?? "");
    // A number with no source behind it stays as the model wrote it.
    if (!numbers.every((number) => known.has(number))) continue;
    nodes.push({ type: "text", value: text.slice(copied, match.index) });
    for (const number of numbers) {
      nodes.push({
        type: "link",
        url: `${CITATION_HREF}${String(number)}`,
        children: [{ type: "text", value: String(number) }],
      });
    }
    copied = match.index + match[0].length;
  }
  nodes.push({ type: "text", value: text.slice(copied) });
  return nodes;
}

function visit(node: MarkdownNode, known: ReadonlySet<number>) {
  if (!node.children || node.type === "link") return;
  node.children = node.children.flatMap((child) => {
    if (child.type === "text") return splitText(child.value ?? "", known);
    visit(child, known);
    return [child];
  });
}

/** A remark plugin that turns citation numbers in plain text into citation links. */
export function remarkCitations(known: ReadonlySet<number>) {
  return () => (tree: MarkdownNode) => {
    visit(tree, known);
  };
}
