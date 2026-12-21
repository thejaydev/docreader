"""Settings from the environment (.env), with the workshop defaults."""

import os

from dotenv import load_dotenv

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
ANSWER_MODEL = os.getenv("ANSWER_MODEL", "llama3.2:3b")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "qwen2.5:7b")
