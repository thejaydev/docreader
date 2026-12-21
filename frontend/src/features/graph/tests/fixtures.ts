import type { GraphBuild, GraphStatus } from "../schemas";

export function makeBuild(overrides: Partial<GraphBuild> = {}): GraphBuild {
  return {
    id: "d4c1a7e2-5b3f-4c98-a216-7e0f9b8d3c51",
    state: "ready",
    model: "qwen2.5:7b",
    chunk_total: 52,
    chunk_done: 52,
    entity_count: 31,
    relation_count: 44,
    dropped_type: 2,
    dropped_ends: 3,
    dropped_quote: 1,
    unreadable: 1,
    error_code: null,
    error_message: null,
    created_at: "2026-12-20T09:30:00Z",
    finished_at: "2026-12-20T09:34:10Z",
    ...overrides,
  };
}

export function makeStatus(overrides: Partial<GraphStatus> = {}): GraphStatus {
  return { status: "ready", usable: true, out_of_date: false, build: makeBuild(), ...overrides };
}

export const notBuilt = makeStatus({ status: "none", usable: false, build: null });

export interface RelationFixture {
  id: string;
  source_name: string;
  source_type: string;
  relation: string;
  target_name: string;
  target_type: string;
  document_id: string;
  document_name: string;
  page: number;
  quote: string;
}

export function makeRelation(overrides: Partial<RelationFixture> = {}): RelationFixture {
  return {
    id: "7f3e1a90-2c4b-4d68-9e15-b0a8c6d2f413",
    source_name: "Coastal Ecology",
    source_type: "course",
    relation: "requires",
    target_name: "Marine Biology",
    target_type: "course",
    document_id: "a1f4c9d2-6b3e-4a87-9c15-8e2d0f7b4a61",
    document_name: "course-catalogue.pdf",
    page: 2,
    quote: "Coastal Ecology requires Marine Biology.",
    ...overrides,
  };
}
