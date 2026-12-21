# Workshop: a PDF question-answering bot with sources

Build it in three steps. Each step changes **one function** in `retriever.py`.

## Setup
```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # Ollama address and model names
ollama pull llama3.2:3b      # writes the answers
ollama pull qwen2.5:7b       # judges the answers (RAGAS)
```
The first run downloads two small models: `all-MiniLM-L6-v2` (meaning) and `cross-encoder/ms-marco-MiniLM-L-6-v2` (reranker).

## The pipeline, one file per idea
| File | Job |
|---|---|
| `loader.py` | read the PDF page by page |
| `chunker.py` | cut pages into overlapping chunks (800 / 120) |
| `embedder.py` | text to vector |
| `store.py` | keep vectors in ChromaDB, find the closest |
| `retriever.py` | **the three functions you change** |
| `pipeline.py` | retrieve, build the prompt, ask Ollama, show sources |
| `evaluate.py` | hit rate, MRR, precision, recall (no LLM) |
| `ragas_eval.py` | RAGAS: precision, recall, faithfulness, relevancy (LLM judge) |

Data: `data/catalogue.pdf` (a made-up 6-page catalogue) and `data/questions.json` (15 questions, 3 with no answer in the PDF).

## Or use the app
```
streamlit run app.py
```
Upload a PDF (or leave empty for the sample), click Index PDF, pick a mode in the sidebar and chat. Tick "Show all three side by side" to compare the modes on one question.

## Step 1: simple RAG (`simple_search`)
```
python store.py data/catalogue.pdf "Who is responsible for Marine Biology?"
python pipeline.py "Who is responsible for Marine Biology?" simple
python evaluate.py data/catalogue.pdf data/questions.json simple
```
## Step 2: add hybrid search (`hybrid_search`)
Exact words (BM25) plus meaning, merged by rank. Same question, new mode:
```
python pipeline.py "Who is responsible for Marine Biology?" hybrid
python evaluate.py data/catalogue.pdf data/questions.json simple hybrid
```
## Step 3: add a reranker (`rerank_search`)
Hybrid finds 20 candidates, a cross-encoder re-reads each with the question and keeps the best 4.
```
python pipeline.py "Who is responsible for Marine Biology?" rerank
python evaluate.py data/catalogue.pdf data/questions.json
```
`python retriever.py "your question"` prints what each of the three returns, side by side.

## Evaluate with RAGAS
Needs Ollama running. One question to try it, then the full set:
```
python ragas_eval.py data/catalogue.pdf data/questions.json simple --limit=2
python ragas_eval.py data/catalogue.pdf data/questions.json
```
Reading it: **precision** low = useful chunks buried in noise; **recall** low = needed text never arrived; **faithfulness** low = the model added things the sources do not say; **relevancy** low = the answer drifted from the question. The full run asks the models about 100 times, so expect several minutes.

Scores from 12 questions are a guide, not proof: change one thing, rerun, compare.
