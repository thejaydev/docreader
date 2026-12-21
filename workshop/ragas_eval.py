"""Step 8: score the whole pipeline with RAGAS. A local judge model reads each answer and its sources.

Retrieval:  context_precision (useful chunks ranked first?)   context_recall (everything needed found?)
Generation: faithfulness (answer backed by the sources?)      response_relevancy (answers the question?)
"""

import asyncio
import json
import os
import sys

from openai import AsyncOpenAI
from ragas.embeddings.base import BaseRagasEmbedding
from ragas.llms import llm_factory
from ragas.metrics import collections as metrics

from config import JUDGE_MODEL, OLLAMA_URL
from embedder import embed
from pipeline import ask
from retriever import RETRIEVERS
from store import index_pdf

os.environ["RAGAS_DO_NOT_TRACK"] = "true"
NAMES = ["context_precision", "context_recall", "faithfulness", "response_relevancy"]


class MiniLMEmbeddings(BaseRagasEmbedding):
    """RAGAS needs embeddings for response_relevancy; reuse our own model."""

    def embed_text(self, text: str, **kwargs) -> list[float]:
        return embed([text])[0]

    async def aembed_text(self, text: str, **kwargs) -> list[float]:
        return self.embed_text(text)


async def score_one(llm, question: str, reference: str, answer: str, contexts: list[str]) -> dict[str, float]:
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
    for name, call in calls.items():  # one at a time: a single local model does all the judging
        scores[name] = float((await call).value)
    return scores


async def run(questions_path: str, mode: str, limit: int | None) -> dict[str, float]:
    cases = [c for c in json.load(open(questions_path))["cases"] if c["reference_pages"]][:limit]
    totals = dict.fromkeys(NAMES, 0.0)
    async with AsyncOpenAI(base_url=OLLAMA_URL + "/v1", api_key="ollama", timeout=300) as client:
        llm = llm_factory(JUDGE_MODEL, provider="openai", client=client, temperature=0, max_tokens=2048)
        for number, case in enumerate(cases, start=1):
            answer, hits = ask(case["question"], mode=mode)
            scores = await score_one(llm, case["question"], case["reference"], answer, [h["text"] for h in hits])
            print(f"  {number:2}/{len(cases)} {case['id']}  " + "  ".join(f"{s:.2f}" for s in scores.values()))
            for name in NAMES:
                totals[name] += scores[name]
    return {name: total / len(cases) for name, total in totals.items()}


if __name__ == "__main__":
    pdf, questions = sys.argv[1], sys.argv[2]
    modes = [m for m in sys.argv[3:] if m in RETRIEVERS] or list(RETRIEVERS)
    limit = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--limit=")), None)
    index_pdf(pdf)
    print(f"{'mode':8} " + " ".join(f"{n:>19}" for n in NAMES))
    for mode in modes:
        averages = asyncio.run(run(questions, mode, limit))
        print(f"{mode:8} " + " ".join(f"{averages[n]:19.2f}" for n in NAMES))
