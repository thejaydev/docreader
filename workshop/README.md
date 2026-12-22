# Workshop: a PDF chatbot with sources

Build a RAG chatbot step by step. The retrieval step has three versions; you swap them one by one.

## Folder map
```
workshop/
├── app.py                 Streamlit chatbot (run this)
├── rag/                   the pipeline, one file per step
│   ├── loader.py          1. read the PDF page by page
│   ├── chunker.py         2. cut pages into overlapping chunks
│   ├── embedder.py        3. text -> vector
│   ├── store.py           4. keep vectors in ChromaDB, find the closest
│   ├── keyword_index.py   4b. word -> chunks table (BM25), built once at indexing
│   ├── retriever.py       5. THE THREE FUNCTIONS: simple, hybrid, rerank
│   ├── pipeline.py        6. build the prompt, ask Ollama, cite sources
│   ├── chatbot.py         7. chatbot: rewrite follow-ups, retrieve, answer with memory
│   └── config.py          settings from .env
├── db/                    PostgreSQL: documents, conversations, messages
│   ├── schema.sql         the three tables
│   ├── setup.py           creates the database and tables (run once)
│   ├── connection.py      reads WORKSHOP_DATABASE_URL from .env
│   └── repository.py      every query the app uses
├── evaluation/
│   ├── evaluate.py        retrieval scores (no model needed)
│   └── ragas_eval.py      RAGAS scores (a judge model reads the answers)
├── docs/                  plain-language notes (keyword-search-bm25.md explains the BM25 maths)
├── data/
│   ├── catalogue.pdf      made-up 6-page catalogue
│   └── questions.json     15 questions (3 have no answer in the PDF)
├── chroma_db/             vectors (ChromaDB), created when you index a PDF, not committed
├── keyword_index/         word table for keyword search (one JSON per document), built when you index a PDF, not committed
├── requirements.txt
└── .env.example           copy to .env
```
Run every command below from inside `workshop/`.

## Setup
```
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env         # then fill WORKSHOP_DATABASE_URL (user, password, port from backend/.env)
docker compose up -d         # run in backend/: starts the PostgreSQL that DocReader uses
python -m db.setup           # creates a separate database 'workshop' and its tables
ollama pull llama3.2:3b      # writes the answers
ollama pull qwen2.5:7b       # judges the answers (RAGAS)
```
The first run downloads two small models: `all-MiniLM-L6-v2` (meaning) and `cross-encoder/ms-marco-MiniLM-L-6-v2` (reranker).

## Where data is saved
- **ChromaDB** (`chroma_db/`): the chunks and their vectors, each tagged with a document id.
- **Uploaded PDFs** (`uploads/<document id>.pdf`): the original file, kept so a document can be re-indexed. Git-ignored.
- **PostgreSQL** (database `workshop`): `documents` (name, status, chunk count), `conversations` and `messages` (question, rewritten question, answer, retrieval mode, source pages). Closing the browser loses nothing.

Built with: LangChain (text splitter, prompts, Ollama chat model), ChromaDB called directly for vectors, sentence-transformers for embeddings and reranking, psycopg for PostgreSQL.

## The chatbot app
```
streamlit run app.py
```
Upload a PDF (or leave empty for the sample), click **Index PDF**, pick a retrieval mode in the sidebar and chat.
The bot remembers the last 3 turns: ask "Who is responsible for Marine Biology?", then "And what does it require?".
Under a follow-up you see *Searched for: ...*, the question the bot rewrote before searching.
Greetings and questions the document cannot answer search nothing: the bot only uses the PDF when its closest chunk is within `MAX_DISTANCE` (default 0.75, set in `.env`).
Each source shows its semantic similarity to the question (1.0 = same meaning, near 0 = unrelated).
**Evaluate retrieval** (sidebar, Tools) works for any document: the sample catalogue uses its hand-written questions, any other PDF gets questions written by the model (saved in `eval_sets/`, so all retrievers face the same ones). Generated questions are easier than real ones, so read the scores as a quick health check.
Select a saved document and click **Re-index** to rebuild its chunks from the saved PDF.
Terminal version: `python -m rag.chatbot hybrid` (index a PDF first, see Step 1).

## Step 1: simple RAG (`simple_search`)
```
python -m rag.store data/catalogue.pdf "Who is responsible for Marine Biology?"
python -m rag.pipeline "Who is responsible for Marine Biology?" simple
python -m evaluation.evaluate data/catalogue.pdf data/questions.json simple
```
## Step 2: add hybrid search (`hybrid_search`)
Exact words (BM25) plus meaning, merged by rank. Same question, new mode:
```
python -m rag.pipeline "Who is responsible for Marine Biology?" hybrid
python -m evaluation.evaluate data/catalogue.pdf data/questions.json simple hybrid
```
## Step 3: add a reranker (`rerank_search`)
Hybrid finds 20 candidates, a cross-encoder re-reads each with the question and keeps the best 4.
```
python -m rag.pipeline "Who is responsible for Marine Biology?" rerank
python -m evaluation.evaluate data/catalogue.pdf data/questions.json
```
`python -m rag.retriever "your question"` prints what each of the three returns, side by side.

## Step 4: make it a chatbot
`rag/chatbot.py` rewrites a follow-up into a standalone question, retrieves with it, and answers with the recent conversation in the prompt. Try it in the app or with `python -m rag.chatbot hybrid`.

## Evaluate with RAGAS
Needs Ollama running. One question to try it, then the full set:
```
python -m evaluation.ragas_eval data/catalogue.pdf data/questions.json simple --limit=2
python -m evaluation.ragas_eval data/catalogue.pdf data/questions.json
```
Reading it: **precision** low = useful chunks buried in noise; **recall** low = needed text never arrived; **faithfulness** low = the model added things the sources do not say; **relevancy** low = the answer drifted from the question. The full run asks the models about 100 times, so expect several minutes.

Scores from 12 questions are a guide, not proof: change one thing, rerun, compare.
