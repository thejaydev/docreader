from pydantic import BaseModel, ConfigDict, Field


class StatsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    projects: int = Field(ge=0)
    documents: int = Field(ge=0)
    chat_sessions: int = Field(ge=0)


class AdminStatsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    users: int = Field(ge=0)
    active_users: int = Field(ge=0)
    admins: int = Field(ge=0)
    documents: int = Field(ge=0)
