"""STEP 9a - MAKE TEST QUESTIONS FOR ANY PDF.

The hand-written data/questions.json only fits the sample catalogue. For any other document we let the
model write the questions: it reads one chunk and writes a question that chunk answers, plus the short answer.
The chunk's page is then the "correct page" that the retrievers are scored against.

The set is saved in eval_sets/<document id>.json so every retriever is scored on the SAME questions.
Be aware of the trade-off: questions written from a chunk tend to be easier than real users' questions
(they often reuse the chunk's own words), so treat the scores as a quick health check, not a final grade.

Run it:  python -m evaluation.generate 4 8      (document id 4, 8 questions)
"""

import json
import re
import sys
from pathlib import Path

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama

from rag.config import ANSWER_MODEL, OLLAMA_URL
from rag.store import open_collection

EVAL_DIR = Path(__file__).resolve().parent.parent / "eval_sets"  # git-ignored
MIN_CHUNK_CHARS = 200  # very short chunks (page numbers, headings) make poor questions
BAD_WORDS = re.compile(r"\b(passage|the text|this text|the document|the excerpt|according to the)\b", re.I)

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You write test questions for a document search system. Read the passage and write ONE question that "
            "the passage answers, and its short answer.\n"
            "- The question must make sense on its own: name the specific subject (a person, course, product, rule). "
            "Never write 'the passage', 'the text' or 'the document'.\n"
            "- The answer must come only from the passage, in one sentence.\n"
            'Reply as JSON: {{"question": "...", "answer": "..."}}',
        ),
        ("human", "Passage:\n{passage}"),
    ]
)
chain = PROMPT | ChatOllama(model=ANSWER_MODEL, base_url=OLLAMA_URL, temperature=0, format="json") | JsonOutputParser()


def set_path(document_id: str) -> Path:
    """Where this document's test questions are saved."""
    return EVAL_DIR / f"{document_id}.json"


def load_cases(document_id: str) -> list[dict] | None:
    """The saved test questions, or None if none were generated yet."""
    path = set_path(document_id)
    if not path.is_file():
        return None
    return json.loads(path.read_text())["cases"]


def pick_chunks(document_id: str, count: int) -> list[dict]:
    """Choose `count` chunks spread evenly over the document (first to last page), skipping very short ones."""
    stored = open_collection().get(where={"document_id": document_id}, include=["documents", "metadatas"])
    chunks = []
    for i in range(len(stored["documents"])):
        text = stored["documents"][i]
        if len(text) >= MIN_CHUNK_CHARS:
            chunks.append({"page": stored["metadatas"][i]["page"], "text": text})
    chunks.sort(key=lambda chunk: chunk["page"])
    if len(chunks) <= count:
        return chunks
    chosen = []
    for index in range(count):
        chosen.append(chunks[int(index * len(chunks) / count)])
    return chosen


def generate_cases(document_id: str, count: int = 8) -> list[dict]:
    """Write `count` test questions for one indexed document and save them. Slow: one model call per question."""
    cases = []
    for chunk in pick_chunks(document_id, count):
        try:
            made = chain.invoke({"passage": chunk["text"]})
            question, answer = str(made["question"]).strip(), str(made["answer"]).strip()
        except (KeyError, TypeError, ValueError):  # the model did not return the JSON we asked for: skip this chunk
            continue
        if not question.endswith("?") or not answer or BAD_WORDS.search(question):
            continue  # a question that cannot stand alone would be unfair to the retriever
        cases.append(
            {"id": f"g{len(cases) + 1:02}", "question": question, "reference": answer, "reference_pages": [chunk["page"]]}
        )
    EVAL_DIR.mkdir(exist_ok=True)
    set_path(document_id).write_text(json.dumps({"document_id": document_id, "cases": cases}, indent=2))
    return cases


if __name__ == "__main__":
    for case in generate_cases(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 8):
        print(f"page {case['reference_pages'][0]}  {case['question']}\n         -> {case['reference']}")
