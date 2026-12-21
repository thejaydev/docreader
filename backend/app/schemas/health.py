from typing import Literal

from pydantic import BaseModel

CheckStatus = Literal["pass", "warn", "fail"]
ReadyStatus = Literal["ready", "degraded", "not_ready"]


class LiveResponse(BaseModel):
    status: Literal["ok"]


class HealthCheck(BaseModel):
    name: str
    status: CheckStatus
    detail: str
    remediation: str | None = None


class ReadyResponse(BaseModel):
    status: ReadyStatus
    checks: list[HealthCheck]
