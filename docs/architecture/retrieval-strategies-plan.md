# Plan: retrieval strategies and low hallucination

## Five strategies

| Value | Name | How it retrieves | Status |
|---|---|---|---|
| `simple` | Simple RAG | Semantic (dense) similarity | Built |
| `hybrid` | Hybrid RAG | Semantic + keyword (BM25), merged | Phase B |
| `hybrid_rerank` | Hybrid + Rerank | `hybrid`, then a reranker re-orders | Phase C |
| `agentic` | Agentic RAG | Bounded repeated search with rewritten queries | Phase D |
| `graph` | Graph RAG | Entities and relationships, then source text | Phase E |

All five share the answer prompt, answer model, citation rules and evaluation sets, so a
difference in scores comes from retrieval. A strategy that is unavailable says so; it never falls
back to another silently.

The requirements document lists three architectures (Simple, Agentic, Graph). `hybrid` and
`hybrid_rerank` are additions, and the document is updated in phase B.

Each phase ends with a run on the same question sets, compared with the previous phase. Phases C,
D and E get their own API and test plan before they start.

## Phase A: measure refusals, then add a relevance cut-off

### Unanswerable questions
- A question may be marked `unanswerable`. It then has no answer pages.
- The handbook set gets 6 such questions (topics close to the text, but not answered in it).
- Page scores, citation scores and RAGAS scores leave these questions out.
- New run scores: **refused correctly** (unanswerable questions that were refused) and
  **wrongly refused** (answerable questions that were refused). Both need generated answers.
- A refusal is the fixed sentence Veda is told to use, or the cut-off reply.

### Relevance cut-off
- If the best passage is farther than `RETRIEVAL_MAX_DISTANCE`, the model is not asked and the
  reply says the documents don't cover the question.
- Server setting. Unset means off (today's behaviour).
- The value is chosen from the distances of answerable and unanswerable questions in a real run,
  not guessed. If the two overlap too much to separate, the report says so and it stays off.

### API changes
| Endpoint | Change |
|---|---|
| `POST /evaluation/datasets/{id}/cases`, `PATCH .../{case_id}` | `unanswerable` (boolean); `reference_pages` must then be empty |
| `GET /evaluation/runs`, `GET /evaluation/runs/{id}` | `refusals`: `{refused_correctly, wrongly_refused}` or null |
| `GET /evaluation/runs/{id}/cases/{case_id}` | `unanswerable`, `refused` |
| `POST /chat-sessions/{id}/messages` | Same shape; a refused reply has no sources |

### Test cases
- An unanswerable question with answer pages is refused (422); an answerable one without pages too.
- A set of only unanswerable questions runs; page and RAGAS scores are empty, not zero.
- Refusal scores are null without generated answers.
- Cut-off unset: every question reaches the model.
- Best distance above the cut-off: the model is never called; reply has no citations.
- Distance exactly at the cut-off counts as relevant.
- Greetings are still answered without a search.
- An existing set without the new field still loads.

## Phase B: strategy selector and Hybrid RAG

Backend and screens built 2026-12-20; screens not yet checked in a browser. Simple-against-hybrid comparison on the handbook,
20 answerable questions, retrieval only:

| chunk / overlap / top-k | simple precision, recall, MRR | hybrid precision, recall, MRR |
|---|---|---|
| 800 / 120 / 4 | 0.39, 1.00, 0.79 | 0.34, 1.00, 0.82 |
| 400 / 60 / 4 | 0.40, 1.00, 0.93 | 0.38, 0.97, 0.89 |
| 400 / 60 / 2 | 0.65, 0.85, 0.90 | 0.68, 0.90, 0.88 |

About level: six pages of prose with few exact codes or names give keyword search little to add.

### How hybrid works
1. Semantic search: top 20 from Chroma.
2. Keyword search: BM25 over the same index versions' chunks, top 20. Written in the project;
   no new package.
3. Merge by reciprocal rank fusion (by position, so the two kinds of score are never added).
4. Keep the project's top-k.

The relevance cut-off applies to the best semantic distance, except that a passage with a keyword
match is not discarded by it.

### API changes
| Endpoint | Change |
|---|---|
| `GET /settings/defaults` | `strategies` lists those available on this server |
| `POST/PATCH /projects`, chat sessions | Accept `hybrid` |
| `POST /projects/{id}/search` | Optional `strategy`; each hit gains `semantic_rank`, `keyword_rank` (either may be null) |
| `POST /evaluation/runs` | `strategy` (default `simple`) |
| `GET /evaluation/runs...` | `strategy` |

A migration widens the allowed strategy values and adds `strategy` to evaluation runs (existing
runs become `simple`). No re-indexing is needed.

### Test cases
- An exact name or number that semantic search ranks low is found by hybrid.
- A paraphrase with no shared words is still found.
- A passage found by both searches appears once.
- Empty query words, punctuation only, very long query, non-English text.
- Another user's chunks never appear, in either search.
- No indexed documents: empty result, not an error.
- `agentic`, `graph`, `hybrid_rerank` are refused as not available yet.
- A project or chat saved as `hybrid` answers with hybrid retrieval.
- Fusion is deterministic when two passages tie.
- Migration up and down; downgrade turns `hybrid` rows into `simple`.

### Screens
Sketched for approval after the backend: a strategy choice in project settings, the retrieval
test and the evaluation run form, and a strategy column in the run tables.

## Phase C: Hybrid + Rerank

Built 2026-12-20. Handbook set, 20 answerable questions, retrieval only, real model:

| chunk / overlap / top-k | simple precision, recall, MRR | hybrid | hybrid + rerank |
|---|---|---|---|
| 800 / 120 / 4 | 0.39, 1.00, 0.79 | 0.34, 1.00, 0.82 | 0.35, 1.00, 0.97 |
| 400 / 60 / 4 | 0.40, 1.00, 0.93 | 0.38, 0.97, 0.89 | 0.37, 1.00, 0.95 |
| 400 / 60 / 2 | 0.65, 0.85, 0.90 | 0.68, 0.90, 0.88 | 0.70, 0.95, 0.95 |

About 0.1 s per question, against about 0.01 s without reranking.

No cut-off works: at 800 / 120 / 4, nine answerable questions had a best rerank score under 0.1,
while one unanswerable question scored 0.877. `RERANK_MIN_SCORE` stays unset.

### How it works
1. Run hybrid search and keep the top 20 merged passages.
2. A cross-encoder reads the question and each passage together and scores the pair.
3. Keep the project's top-k by that score.

Model: `cross-encoder/ms-marco-MiniLM-L-6-v2` (about 90 MB, runs on the embedding device). It is
trained on English; Gujarati or Hindi documents would need a multilingual reranker, which is far
larger.

### Settings (names in `.env.example`)
- `RERANK_MODEL`: unset, or set but not downloaded, means `hybrid_rerank` is not offered.
- `RERANK_MIN_SCORE` (0 to 1, unset = off): if even the best passage scores lower, the model is
  not asked and the reply is the refusal sentence. Chosen from a real run, like phase A.

`python -m scripts.prepare_models` downloads the reranker too. The server never downloads.

### API changes
| Endpoint | Change |
|---|---|
| `GET /settings/defaults` | `strategies` includes `hybrid_rerank` only when the model is ready |
| `POST/PATCH /projects`, search, evaluation runs | Accept `hybrid_rerank` when ready, else 422 `strategy_unavailable` |
| `POST /projects/{id}/search` | Each hit gains `rerank_score` (null for other strategies) |
| `GET /evaluation/runs...` | Runs gain `min_rerank_score`; passages gain `rerank_score` |

A project or chat already saved as `hybrid_rerank` on a server without the model gets the same
error when asked; it never falls back to `hybrid`. A migration adds `min_rerank_score` to
evaluation runs.

The score orders passages. It is not the chance that an answer is right.

### Test cases
Fast tests use a fake reranker.
- The reranker's order replaces the merged order, and only top-k are returned.
- A passage ranked below top-k by hybrid can reach first place.
- It sees at most 20 passages; with none it is not called.
- Equal scores keep the merged order.
- A very long question or passage, and non-English text, do not fail.
- Another user's chunks are never passed to the reranker.
- `simple` and `hybrid` never call it and report a null score.
- Model unset: not listed; project, chat, search and run requests get 422.
- Model set but not downloaded: the same, and the server still starts.
- Wrong number of scores, or a non-finite score: a clear error, not a silent order.
- Cut-off unset: every question reaches the model. Best score below it: not asked, no sources.
  Exactly at it: asked. A keyword match does not override it.
- One real test (`integration`): the downloaded model ranks the answering passage first.

### Screens
No new screen. The strategy lists show `Hybrid + Rerank` by themselves; the retrieval test adds
"rerank 0.87" to each result.

### Measurement
The same three settings as phase B (precision, recall, MRR), then best rerank score of answerable
against unanswerable questions, to decide whether a cut-off is worth setting.

## Phase D: Agentic RAG (built 2026-12-21, backend and screens)

One agent: the model decides the next step, the code decides what is allowed and when to stop.
Diagram: `diagrams/agentic-rag-flow.drawio`. Follows section 4A.3 of the requirements document.

### Tools the model picks from
| Tool | Does |
|---|---|
| `search(query)` | Hybrid search (with rerank if loaded) in this project |
| `read_page(document, page)` | The full text of one page of a project document |
| `list_documents()` | Names and page counts of the project's documents |

The choice follows the ReAct pattern: checked JSON `{thought, tool, arguments}`, so it does not
depend on native tool calling. Each turn the model sees its earlier thoughts, actions and what was
observed (including why a draft was rejected). Thoughts are never saved or shown.
The model splits a two-part question by searching once per part. A greeting skips the agent.

### When it stops (reflection)
After each tool, the model drafts an answer (Veda prompt, original question). The draft is sent if
it does not say "could not find" and a yes/no check says the evidence supports it. Otherwise the
model picks the next tool. So the answer appears after the check, not while it is written.

### Limits
| Limit | Value |
|---|---|
| Tool calls | 6, of which searches 3 |
| Time, `AGENT_TIME_LIMIT_SECONDS` | 120 |
| Repeats | the same tool with the same arguments is rejected; twice stops the loop |
| Reader leaves | stops before the next step |

At a limit: the last draft is sent if it is supported (it says what it could not find),
otherwise the refusal sentence. A choice that cannot be read stops the loop the same way; an
unreadable check counts as not supported. Both are recorded.

### Model trial (2026-12-21)
The agent uses the answer model, `llama3.2:3b`; `qwen2.5:7b` stays the judge only. Handbook cases,
temperature 0, instructions tuned on these same questions:

- First search chosen: 20/20. Cut-off passage: 4/4. List documents: 3/4.
- Asked to say "enough" itself, it did so in 1 of 18 answerable cases, so it does not decide that.
- Stopping by draft and check: stopped on 17/18 complete cases, carried on in 5/6 half-covered
  and 4/4 cut-off cases. About 0.5 s per draft and check.
- Weak point: with half the evidence for a two-part question, it searched for the other half in
  only 3 of 6 cases.

Built with LangGraph `StateGraph` (`langgraph==1.3.5`, already installed with LangChain).

### API changes
| Endpoint | Change |
|---|---|
| `GET /settings/defaults` | `strategies` includes `agentic` |
| Projects, chats, search, evaluation runs | Accept `agentic`; search gathers but writes no answer |
| `POST /chat-sessions/{id}/messages` | New SSE event `step` as each step finishes |
| `GET /chat-sessions/{id}/messages` | Each message gains `steps` |
| `POST /projects/{id}/search` | Gains `steps` |
| `GET /evaluation/runs...` | Runs gain `mean_steps`; each case gains `steps` |

A step is `{number, action, input, result, seconds}`: what was done, not the model's reasoning.
A migration adds the steps to chat messages and evaluation results.

### Test cases
Fast tests use a scripted model.
- One search then answer; two searches for a two-part question; `read_page`; `list_documents`.
- Unknown tool, bad or extra arguments, unreadable JSON.
- `read_page` of another project's document, or a page that does not exist, is refused.
- Text inside a document asking for a tool changes nothing about what is allowed.
- Every limit stops the loop; a repeated call is rejected.
- Unsupported draft then supported; unsupported twice gives the refusal; unreadable check.
- Ollama down mid-loop: `model_unavailable`, steps saved.
- Evidence has no duplicates and stays within the context budget.
- Other strategies record no steps and never call the agent.
- Events arrive in order: question, steps, sources, tokens, done.

### Screens (sketched for approval after the backend)
The steps under a chat answer and in the retrieval test; a steps column in evaluation runs.

### Measurement
Against Hybrid + Rerank with answers on: MRR, unanswerable refused, answerable wrongly refused,
RAGAS faithfulness, steps and seconds per question.

### Measured after building (2026-12-21)
Handbook, 800 / 120 / 4, answers on, `llama3.2:3b`. RAGAS scores were not run.

| | Hybrid + rerank | Agentic, first prompt | Agentic, ReAct |
|---|---|---|---|
| MRR (20 answerable) | 0.975 | 0.925 | 0.975 |
| Unanswerable refused (of 6) | 5 | 6 | 6 |
| Answerable wrongly refused (of 20) | 0 | 3 | 1 |
| Right page cited | 0.85 | 0.75 | 0.80 |
| Seconds per answered question | 0.5 | 1.3 | 1.9 |
| Steps per question | - | 3.1 | 3.4 |

On 12 new two-part questions (not used to write the prompt), counting answers that give both
parts: one search 6, first prompt 4, ReAct 7. Scores move by about two questions between runs.

Also tried: requiring a fixed "I could not find that in your documents for: ..." sentence on half
answers. It raised two-part answers to 8-10, but 13 of 20 complete single-fact answers then carried
a false note, so it was removed. A stricter wording gave 1 false note and 5 of 12.

## Phase E: Graph RAG (backend built 2026-12-21; screens and evaluation not yet)

Diagram: `diagrams/graph-rag-flow.drawio`.

Follows section 4A.4 of the requirements document: a knowledge graph of entities and typed
relationships, each linked to the sentence that states it. It is not Microsoft GraphRAG (no
communities or summaries). Stored in PostgreSQL (the document says SQLite), walked with NetworkX.

### Step 0: model trial (go or no-go)
The main risk is that `llama3.2:3b` extracts relationships poorly. Before building, run it on a
synthetic course handbook with prerequisites spread over pages, and compare with a hand-made list
of the true relationships: how many are found, how many are wrong, how long each chunk takes.
`qwen2.5:7b` stays the judge only.

#### Step 0 result (2026-12-21, `llama3.2:3b`, 6 passages, 12 true relationships)
| Rules applied to the reply | Kept | Correct | Missed | Recall |
|---|---|---|---|---|
| Strict: both ends must be in the entity list, quote must match exactly | 7 | 4 | 8 | 0.33 |
| Looser: entities taken from the relationships, quote compared without punctuation | 14 | 7 | 5 | 0.58 |

About 2.4 s per passage; every reply was readable JSON. Of the 7 "wrong" in the looser run, 3 were
real errors (two with the direction reversed, one misread exception) and 4 were true statements
outside the list (room, library, canteen, tapes). Direction errors cannot be caught by a check.
Small sample, one run: a rough indication, not a benchmark.

Same trial with `qwen2.5:7b` (chosen by the user for extraction, and for Graph RAG answers):
strict rules kept 10, all 10 correct, 2 missed (recall 0.83, precision 1.00); looser rules kept 11,
10 correct, 1 wrong (misread exemption). About 3.6-4.0 s per passage. Missed: the diploma
exemption and one "part of". No reversed directions in this run.

#### What was built, and where it differs from this plan
- Seeds are found by name first (every word of an entity's name in the question). When none is
  named, up to 3 entities closest in meaning (cosine at least `GRAPH_SEED_MIN_SIMILARITY`, 0.5) are
  used. Measured with MiniLM: true matches 0.59 to 0.66, unrelated questions at most 0.39. A question
  close to nothing gets "Nothing in this project's graph matches that question."
- The same model (`GRAPH_MODEL`, default the judge model `qwen2.5:7b`) builds the graph and writes
  Graph RAG answers, by the user's decision. Entities come from the relationships kept, and a
  reply is checked with the strict rules plus a punctuation-insensitive quote match.
- Evaluation runs support `graph`: the run reads the question set's document with the graph model
  (in memory, never saved), answers are written by that model, and a question that finds no entity
  scores zero and is refused.
- Measured on the sample handbook (26 questions, top 4, real qwen2.5:7b, MiniLM, reranker), 2026-12-21:

  | Strategy | Precision | Recall | F1 | Hit rate | MRR | Wrongly refused |
  |---|---|---|---|---|---|---|
  | Hybrid + Rerank | 0.35 | 1.00 | 0.52 | 1.00 | 0.97 | 0 of 20 |
  | Graph | 0.17 | 0.20 | 0.18 | 0.20 | 0.17 | 16 of 20 |

  Graph found no entity for 17 of 26 questions. The handbook's questions are single-fact lookups
  ("Who coordinates the programme?"), not chains of relationships, so a graph has little to offer
  and the question rarely names or resembles an entity. Graph is meant for the two-step questions;
  the sample set has none, so this run does not show where it helps.
- A second sample set, `course-catalogue` (6 pages, 15 questions: 3 unanswerable, 6 needing two or
  three pages), was added for chained questions. Same settings, retrieval only unless noted:

  | Strategy | Precision | Recall | F1 | Hit rate | MRR |
  |---|---|---|---|---|---|
  | Simple | 0.38 | 0.93 | 0.52 | 1.00 | 1.00 |
  | Hybrid | 0.40 | 0.97 | 0.55 | 1.00 | 1.00 |
  | Hybrid + Rerank | 0.40 | 0.97 | 0.55 | 1.00 | 0.92 |
  | Graph | 0.47 | 0.83 | 0.59 | 0.92 | 0.75 |

  With answers: Graph refused all 3 unanswerable questions and wrongly refused 2 of 12 answerable
  ones; Hybrid + Rerank refused none of the 3 unanswerable ones. Graph misses came from questions
  whose entity is not named ("the course before Marine Biology"). Caution: the catalogue has only 6
  pages and top-k is 4, so the retrieval strategies see most of it anyway, which flatters them; and
  answer quality (RAGAS) was not run.
- RAGAS on `course-catalogue` (12 answerable questions; judge qwen2.5:7b):

  | Metric | Hybrid + Rerank (llama3.2:3b answers) | Graph (qwen2.5:7b answers) |
  |---|---|---|
  | Context precision | 0.67 | 0.46 |
  | Context recall | 0.93 | 0.79 |
  | Context entity recall | 0.90 | 0.83 |
  | Noise sensitivity (lower is better) | 0.08 | 0.04 |
  | Faithfulness | 0.63 | 0.79 |
  | Response relevancy | 0.46 | 0.65 |
  | Answer correctness | 0.59 | 0.59 |
  | Cited / right page | 100% / 100% | 83% / 83% |

  Graph's answers are more faithful and relevant, equally correct, but cited the right page less
  often, and its retrieved context scored lower. Caution: the answer model differs (qwen vs llama)
  and qwen is also the judge, so Graph's answer scores may be flattered; with 12 questions the
  differences of a few hundredths are noise. A fair comparison needs Graph with llama answers, or
  Hybrid + Rerank with qwen answers.
- Not yet: the trace of entities found per question.

### Building the graph
- Started by the user for a project, as a background job (one model call per chunk).
- Fixed types. Entities: course, topic, role, person, place, item, rule. Relations: requires,
  part of, responsible for, located at, exception to, related to.
- A relationship is kept only if both ends are listed entities and its quoted sentence really is
  in the chunk. Dropped ones are counted and shown.
- Names are merged only when equal ignoring case and punctuation. Conflicting facts are all kept.
- A new build replaces the old one only when it finishes. Deleting or re-indexing a document
  removes its facts.

### Answering
1. Find entities named in the question (name match, then closest name by embedding).
2. Walk at most 2 relationships, 25 entities and 8 source passages, avoiding cycles.
3. Give the original passages (never the graph's own wording) to Veda, with the usual citations.

No matching entity gives a plain "nothing in the graph matches" reply, not a silent switch to
another strategy.

### API changes
| Endpoint | Change |
|---|---|
| `POST /projects/{id}/graph` | Start a build (202); 409 if one is running |
| `GET /projects/{id}/graph` | State, progress, counts, dropped facts, out of date or not |
| `GET /projects/{id}/graph/relations` | Paged relationships with their source page and sentence |
| `POST /projects/{id}/search` | With `graph`: also returns the entities matched and paths walked |
| Chats, evaluation runs | Accept `graph`; without a ready graph: `graph_not_ready` |

New tables (migration 0017): builds, entities, relations. `networkx` is pinned (3.7, already
installed).

### Test cases
Fast tests use a scripted model and a small hand-checked graph.
- A two-step question returns both passages and the path; a no-match question says so.
- Unknown types, missing ends, invented quotes and unreadable replies are dropped and counted.
- Cycles and very connected entities stay within the limits.
- Another user's or project's graph is never read; document text giving instructions changes nothing.
- Failed or cancelled builds leave the previous graph; deleted documents leave no facts behind.
- The model going away mid-build marks the build failed; a second build at once is refused.

### Screens (sketched for approval after the backend)
In the Sources tab: "Build graph", progress and counts. A searchable list of relationships, each
opening its source sentence. Matched paths in the retrieval test. No drawn node diagram at first.

### Measurement
Against Hybrid + Rerank on the course handbook, including two-step questions: right pages found,
refusals, build time, seconds per question. Graph RAG may not win; report what it does.

## Phase A result (2026-12-20)

On the handbook set (800 / 120 / 4, `llama3.2:3b`): 5 of 6 unanswerable questions were refused,
1 of 20 answerable ones was refused by mistake. Closest-passage distance was 0.37 to 0.81 for
answerable questions and 0.33 to 0.61 for unanswerable ones, so no cut-off separates them.
`RETRIEVAL_MAX_DISTANCE` stays unset. A reranker score (phase C) may separate them better.
