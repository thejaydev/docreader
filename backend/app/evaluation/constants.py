from enum import StrEnum


class RunState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


ACTIVE_STATES = (RunState.QUEUED, RunState.RUNNING)

MAX_LISTED_RUNS = 50
MAX_ID_LENGTH = 64

# Ollama's OpenAI endpoint keeps its default context of 4096 tokens and cuts off the rest
# without saying so, which would score an answer against passages the judge never saw.
MAX_JUDGED_PASSAGE_CHARACTERS = 8000

MAX_UPLOADED_SETS = 20
MAX_QUESTIONS_PER_SET = 50
MAX_TEXT_LENGTH = 2000
MAX_TITLE_LENGTH = 120
