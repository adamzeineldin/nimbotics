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


class Pairing(BaseModel):
    """An engine asking to be connected to an account; `user_id` is set once a signed-in person approves (D125)."""

    model_config = ConfigDict(frozen=True)
    pairing_id: str
    challenge: str
    code: str
    expires_at: datetime
    user_id: str | None = None


class PairingRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    # SHA-256 (hex) of a secret only the engine holds; the token goes to whoever shows that secret.
    challenge: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class PairingStarted(BaseModel):
    model_config = ConfigDict(frozen=True)
    pairing_id: str
    code: str
    expires_at: datetime


class PairingView(BaseModel):
    """What the approving person's page shows."""

    model_config = ConfigDict(frozen=True)
    code: str
    expires_at: datetime
    approved: bool


class PairingClaim(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    verifier: Annotated[str, StringConstraints(min_length=32, max_length=200)]


class EnginePairing(BaseModel):
    """What the engine tells the Lab: where the person approves, and the code both sides show."""

    model_config = ConfigDict(frozen=True)
    pairing_id: str
    url: str
    code: str
    expires_at: datetime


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
    # True while a pairing started on this engine waits for the person's approval (D125).
    pending: bool = False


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
