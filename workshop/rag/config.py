"""Settings from the environment (.env), with the workshop defaults."""

import os
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"  # workshop/.env, wherever the code is run from


def load_environment() -> None:
    """Read workshop/.env (if it exists) into the environment."""
    load_dotenv(ENV_FILE)


load_environment()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
ANSWER_MODEL = os.getenv("ANSWER_MODEL", "llama3.2:3b")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "qwen2.5:7b")

# How close the best chunk must be (cosine distance, smaller = closer) before we use the document at all.
# Measured on the sample catalogue: real questions 0.23-0.62, greetings and off-topic 0.89-1.00. 0.75 sits in the gap.
# Another PDF or embedding model may need another value.
MAX_DISTANCE = float(os.getenv("MAX_DISTANCE", "0.75"))
