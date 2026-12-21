"""What the answer model is told, read from the files in `app/prompts`.

Those files are fixed text. The sources and the question change every time, so they are put
together here; document text is data and never goes into the instructions.
"""

import re
from pathlib import Path

from app.services.search import SearchHit

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


def _load(name: str) -> str:
    # Read once at import, so a missing file stops the server at startup.
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8").strip()


SYSTEM_PROMPT = _load("veda_system_prompt")
SMALL_TALK_PROMPT = _load("small_talk_system")
TITLE_PROMPT = _load("chat_title_system")
AGENT_CHOOSE_PROMPT = _load("agent_choose_system")
AGENT_CHECK_PROMPT = _load("agent_check_system")
GRAPH_EXTRACT_PROMPT = _load("graph_extract_system")

# Veda is told to say exactly this, and the app says it itself when nothing is close enough.
REFUSAL_ANSWER = "I could not find that in your documents."
_REFUSAL = re.compile(r"(could not|couldn't) find that in your documents", re.IGNORECASE)
_CITATION = re.compile(r"\[\s*\d+")


def is_refusal(answer: str) -> bool:
    """Said it could not find it, and claimed nothing from a source."""
    return bool(_REFUSAL.search(answer)) and not _CITATION.search(answer)


def clean_title(reply: str, max_length: int) -> str:
    """The first line of the model's reply without labels, quotes or markup; empty if unusable."""
    first_line = next((line for line in reply.splitlines() if line.strip()), "")
    printable = "".join(character for character in first_line if character.isprintable())
    title = " ".join(printable.split()).removeprefix("Title:")
    return title.strip(" \"'*#`.:-")[:max_length].strip()


def question_with_sources(question: str, hits: list[SearchHit]) -> str:
    sources = "\n\n".join(
        f"[{number}] {hit.document_name}, page {hit.page}:\n{hit.text}"
        for number, hit in enumerate(hits, start=1)
    )
    return f"<sources>\n{sources}\n</sources>\n\nQuestion: {question}"
