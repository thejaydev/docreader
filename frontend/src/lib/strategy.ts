import { z } from "zod";

export const strategySchema = z.enum(["simple", "hybrid", "hybrid_rerank", "agentic", "graph"]);

export type Strategy = z.infer<typeof strategySchema>;

export const STRATEGY_LABELS: Record<Strategy, string> = {
  simple: "Simple RAG",
  hybrid: "Hybrid RAG",
  hybrid_rerank: "Hybrid + Rerank",
  agentic: "Agentic RAG",
  graph: "Graph RAG",
};

export const STRATEGY_HINTS: Record<Strategy, string> = {
  simple: "Search by meaning.",
  hybrid: "Meaning and keyword search, merged. Better for names, codes and exact terms.",
  hybrid_rerank: "Hybrid search, then a second model puts the best passages first.",
  agentic:
    "Searches again with a reworded question when the first passages fall short. Answers take longer, and appear only after a check.",
  graph: "Follows links between the things the documents mention.",
};
