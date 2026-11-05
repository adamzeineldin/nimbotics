"""The engine and the Library talking (DECISIONS.md D107): personal tokens, pulling public work, sharing it back."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

TOKEN_NAME_MAX = 60


class ApiToken(BaseModel):
    """What a person sees about one of their tokens. The secret is shown once, when it is made (NewToken)."""

    model_config = ConfigDict(frozen=True)
    token_id: str
    name: str
    created_at: datetime
    last_used_at: datetime | None = None


class NewToken(ApiToken):
    token: str


class NewTokenRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TOKEN_NAME_MAX)]


class TokenOwner(BaseModel):
    model_config = ConfigDict(frozen=True)
    name: str


class ImportResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    run_id: str
    skill_id: str


class ConnectRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    token: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class LinkStatus(BaseModel):
    model_config = ConfigDict(frozen=True)
    connected: bool
    user_name: str | None = None
    library_url: str


class SkippedSkill(BaseModel):
    model_config = ConfigDict(frozen=True)
    skill_id: str
    reason: str


class PullResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    library_url: str
    skills_added: int = 0
    skills_removed: int = 0
    runs_added: int = 0
    robots_added: list[str] = Field(default_factory=list)
    skipped: list[SkippedSkill] = Field(default_factory=list)


class ShareRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    skill_id: str = Field(min_length=1, max_length=96)


class ShareResult(BaseModel):
    """`shared`: what this request sent, ancestors first. Empty when everything was already on the Library."""

    model_config = ConfigDict(frozen=True)
    library_url: str
    shared: list[str] = Field(default_factory=list)
