# Guest lecture deck: RAG and Vector Databases (full plan, version 2)

## Principles
- Black and white terminal look, IBM Plex Mono, same frame as the three finished slides (cover, presenter, index).
- One message per slide, large text, readable from the back of a lab.
- Every topic answers in this order: What, Why, When to use, How to use, Pros and cons.
- Assumed shape (confirm): two slides per core topic (What, Why, When, then How, Pros and cons); compare-style topics use one comparison slide plus one "when to use which" slide.
- Every number comes from our own recorded runs, labelled with set, settings and date. No invented figures.
- Facts about other products (vector databases, alternatives) are checked against current documentation before they go on a slide.
- Speaker notes on every slide: timing, and whether it is live code or a prepared result.

## Slide list (about 32 slides)
- Done: cover, presenter, index.
- Part 1, Introduction and setup: what goes wrong without RAG, the three stages, RAG types, RAG alternatives, when each is useful, environment check.
- Part 2, Ingestion: topics PDF loading and Chunking.
- Part 3, Embeddings: topic Embeddings (and how to choose a model).
- Part 4, Vector databases: topic ChromaDB with cosine similarity and top-K, plus the vector databases available and how to choose.
- Part 5, Pipeline: topics Prompt templates, Local LLM (Ollama), LangChain orchestration.
- Part 6, Testing and evaluation: topic Evaluation, plus the observation table exercise.
- Part 7, Wrap-up: what to consider when building a RAG pipeline (checklist), future scope, summary, Q and A.

## New: RAG types (Part 1)
- Types covered, each with What, Why, When to use, How, Pros and cons: Simple (dense search only), Hybrid (dense plus keyword), Hybrid with reranking, Agentic (plan, search, check, retry), Graph (entities and relations).
- Visual: one small flow diagram per type on a shared template, so differences are visible at a glance.
- "When each is useful" slide: question kind to best type, for example single fact, wording mismatch, many similar passages, multi-step question, relationship across documents.
- Evidence slide from our runs: precision, recall and F1 for Simple, Hybrid and Graph; honest note that Graph did poorly on single-fact questions.

## New: RAG alternatives (Part 1)
- Alternatives to compare: plain prompting, long-context (paste everything), fine-tuning, keyword or full-text search only, SQL or tool and API calls, knowledge-graph queries, vectorless page-index retrieval.
- For each: What, Why you might choose it, When it beats RAG, Pros and cons.
- Visual: one decision flow ("does the answer change often? is it private? is it too long to paste?") ending in a recommended approach.

## New: vector databases available (Part 4)
- Candidates to cover: ChromaDB (our lab choice), FAISS, pgvector (Postgres), Qdrant, Weaviate, Milvus, Pinecone, and search engines with vector support such as Elasticsearch or OpenSearch.
- Comparison criteria: runs locally or hosted, scale, metadata filtering, hybrid search support, ease of setup, cost, licence.
- Visual: comparison grid, then a "which one for which situation" slide (workshop, prototype, production on existing Postgres, large scale).
- Facts verified against each product's current documentation before building the slide.

## New: what to consider when building a RAG pipeline (Part 7, plus short pointers in earlier parts)
- Data: quality of the source, scanned or empty pages, duplicates, permissions, how often it changes and re-indexing.
- Chunking and metadata: size, overlap, page numbers kept for citations.
- Embeddings: model choice, language support (including Gujarati and Hindi), keeping one model for index and query.
- Retrieval: top-K, score thresholds, filters, hybrid search, reranking.
- Generation: grounding prompt, saying "not found" when evidence is missing, citations, temperature.
- Evaluation: a fixed question set, retrieval metrics and answer checks, tracked after every change.
- Safety: prompt injection from documents, personal data, access control per user.
- Operations: latency, cost, logging without document contents, monitoring, failures and retries.
- Visual: one checklist slide per group of four items, a final one-page summary checklist as a handout.

## Visual for each core topic
- RAG: before and after answer to the same question, one grounded with a page citation.
- Three stages: one horizontal pipeline of three boxes with arrows.
- PDF loading: a PDF page beside the extracted text with page numbers kept.
- Chunking: a strip of text cut into overlapping blocks, 800 characters with 120 overlap.
- Embeddings: a two-dimensional picture of sentences as points; real MiniLM similarity pairs (related about 0.59 to 0.66, unrelated 0.39 or less).
- ChromaDB: one stored record (vector, text, page metadata) and a top-K list with distances.
- Prompt templates: the prompt split into labelled blocks with the citation rule highlighted.
- Ollama: a local box with model names, no cloud arrow.
- LangChain: the chain as code beside the same steps as boxes.
- Evaluation: the observation table template and a results table from our runs.

## Open decisions for you
- Confirm two slides per core topic, and the roughly 32 slide total.
- Keep all topics, or merge LangChain into the pipeline topic.
- Which alternatives and vector databases matter most to your students.
- Session length (two or four hours) to set live code versus prepared slides.
- LinkedIn address for the presenter slide.
- English only?
