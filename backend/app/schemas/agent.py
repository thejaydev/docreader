from pydantic import BaseModel, ConfigDict


class StepResponse(BaseModel):
    """One thing the agent did: what, with what, and what came of it."""

    model_config = ConfigDict(from_attributes=True)

    number: int
    action: str
    input: str
    result: str
    seconds: float
