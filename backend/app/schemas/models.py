from typing import Literal

from pydantic import BaseModel


class ModelStatus(BaseModel):
    role: Literal["answer", "judge", "embedding"]
    name: str
    ready: bool


class ModelsResponse(BaseModel):
    ollama_reachable: bool
    installed_ollama_models: list[str]
    models: list[ModelStatus]


class ConfigResponse(BaseModel):
    app_env: str
    answer_model: str
    judge_model: str
    embedding_model: str
    embedding_device: str
    max_request_bytes: int
    ollama_timeout_seconds: float
