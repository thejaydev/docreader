"""STEP 10 - EVALUATE THE WHOLE PIPELINE WITH RAGAS.

evaluate.py only checks pages. RAGAS goes further: a second, stronger model (the "judge", qwen2.5:7b)
READS each answer with its sources and gives scores from 0 to 1.

Retrieval:  context_precision  are the useful chunks ranked first?
            context_recall     was everything needed found?
Generation: faithfulness       is every claim backed by the sources?
            response_relevancy does the answer address the question?

Needs Ollama running. It is slow (about 100 model calls), so try a small run first:
  python -m evaluation.ragas_eval data/catalogue.pdf data/questions.json simple --limit=2
Any other document you indexed in the app (its questions are generated once, see evaluation/generate.py):
  python -m evaluation.ragas_eval --document=4 simple --limit=2
"""

import asyncio
import os
import sys

from openai import AsyncOpenAI
from ragas.embeddings.base import BaseRagasEmbedding
from ragas.llms import llm_factory
from ragas.metrics import collections as metrics

from evaluation.evaluate import answerable
from evaluation.generate import generate_cases, load_cases
from rag.config import JUDGE_MODEL, OLLAMA_URL
from rag.embedder import embed
from rag.pipeline import ask
from rag.retriever import RETRIEVERS
from rag.store import DEFAULT_DOCUMENT, index_pdf

os.environ["RAGAS_DO_NOT_TRACK"] = "true"
NAMES = ["context_precision", "context_recall", "faithfulness", "response_relevancy"]


class MiniLMEmbeddings(BaseRagasEmbedding):
    """response_relevancy compares meanings, so RAGAS needs an embedding model; we give it our own."""

    def embed_text(self, text: str, **kwargs) -> list[float]:
        return embed([text])[0]

    async def aembed_text(self, text: str, **kwargs) -> list[float]:
        return self.embed_text(text)


async def score_one(llm, question: str, reference: str, answer: str, contexts: list[str]) -> dict[str, float]:
    # Each metric needs different inputs; this is the part of RAGAS you configure.
    calls = {
        "context_precision": metrics.ContextPrecision(llm=llm).ascore(
            user_input=question, reference=reference, retrieved_contexts=contexts),
        "context_recall": metrics.ContextRecall(llm=llm).ascore(
            user_input=question, reference=reference, retrieved_contexts=contexts),
        "faithfulness": metrics.Faithfulness(llm=llm).ascore(
            user_input=question, response=answer, retrieved_contexts=contexts),
        "response_relevancy": metrics.AnswerRelevancy(llm=llm, embeddings=MiniLMEmbeddings()).ascore(
            user_input=question, response=answer),
    }
    scores = {}
    for name, call in calls.items():  # one at a time: a single local judge model does all the work
        scores[name] = float((await call).value)
    return scores


async def run(
    cases: list[dict], mode: str, limit: int | None, document_id: str = DEFAULT_DOCUMENT, on_progress=None
) -> tuple[dict[str, float], list[dict]]:
    """Score `mode` on the cases. Returns (the average of each metric, one row of scores per question)."""
    cases = cases[:limit]
    rows = []
    async with AsyncOpenAI(base_url=OLLAMA_URL + "/v1", api_key="ollama", timeout=300) as client:
        llm = llm_factory(JUDGE_MODEL, provider="openai", client=client, temperature=0, max_tokens=2048)
        for number, case in enumerate(cases, start=1):
            # 1) run OUR pipeline with this retriever, 2) let the judge score what it produced
            answer, hits = ask(case["question"], mode=mode, document_id=document_id)
            contexts = []
            for hit in hits:
                contexts.append(hit["text"])
            scores = await score_one(llm, case["question"], case["reference"], answer, contexts)
            rows.append({"id": case["id"], "question": case["question"], "answer": answer, **scores})
            print(f"  {number:2}/{len(cases)} {case['id']}  " + "  ".join(f"{s:.2f}" for s in scores.values()))
            if on_progress:
                on_progress(number, len(cases))
    averages = {}
    for name in NAMES:
        total = 0.0
        for row in rows:
            total += row[name]
        averages[name] = total / len(rows)
    return averages, rows


if __name__ == "__main__":
    flags = []  # words that start with "--", like --limit=2
    args = []  # everything else
    for word in sys.argv[1:]:
        if word.startswith("--"):
            flags.append(word)
        else:
            args.append(word)

    limit = None
    document = None
    for flag in flags:
        if flag.startswith("--limit="):
            limit = int(flag.split("=")[1])
        if flag.startswith("--document="):
            document = flag.split("=")[1]

    if document:  # a document already indexed in the app: use (or make) its generated questions
        cases = load_cases(document)
        if cases is None:
            cases = generate_cases(document)
        modes = args
    else:  # the sample catalogue with the hand-written questions
        index_pdf(args[0])
        document = DEFAULT_DOCUMENT
        cases = answerable(args[1])
        modes = args[2:]

    valid_modes = []
    for mode in modes:
        if mode in RETRIEVERS:
            valid_modes.append(mode)
    if not valid_modes:
        valid_modes = list(RETRIEVERS)

    header = f"{'mode':8} "
    for name in NAMES:
        header += f"{name:>19} "
    print(header)
    for mode in valid_modes:
        averages, _ = asyncio.run(run(cases, mode, limit, document))
        line = f"{mode:8} "
        for name in NAMES:
            line += f"{averages[name]:19.2f} "
        print(line)
