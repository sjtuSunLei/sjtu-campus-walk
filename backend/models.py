from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ChatNpcId = Literal[
    "senior_guide", "roommate", "library_assistant",
    "official_notice", "canteen_staff", "repair_worker",
]

class AnswerSource(BaseModel):
    entry_id: str
    source_id: str
    title: str
    publisher: str
    source_type: str
    url: str
    verified_at: str
    limitations: str
    kind: str
    scope: dict
    validity: dict
    attribution: str | None = None


class EvidenceClaim(BaseModel):
    text: str = Field(min_length=1, max_length=400)
    evidence_ids: list[str] = Field(min_length=1, max_length=12)


class UserProfile(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    nickname: str = Field(min_length=1, max_length=24)
    identity: Literal["student", "visitor", "staff"] = "student"
    college: str = Field(default="", max_length=60)
    major: str = Field(min_length=1, max_length=60)
    interests: str = Field(default="", max_length=120)
    concern: str = Field(default="", max_length=240)


class WorldContext(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    place: str = Field(min_length=1, max_length=40)
    activity: str = Field(min_length=1, max_length=80)
    game_day: int | None = Field(default=None, ge=1)
    game_minute: int | None = Field(default=None, ge=0, le=1439)

    @model_validator(mode="after")
    def complete_game_time(self):
        if (self.game_day is None) != (self.game_minute is None):
            raise ValueError("game_day and game_minute must be provided together")
        return self


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    session_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    npc_id: ChatNpcId
    message: str = Field(min_length=1, max_length=1000)
    profile: UserProfile
    world_context: WorldContext | None = None
    # Reuse on a failed delivery retry, so a lost response does not add another turn.
    request_id: str | None = Field(default=None, min_length=1, max_length=64)


class ChatResponse(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    session_id: str
    npc_id: ChatNpcId
    reply: str
    provider: Literal["openai_compatible"]
    grounded: bool = False
    answer_status: Literal["supported", "partial", "ungrounded"] = "ungrounded"
    sources: list[AnswerSource] = Field(default_factory=list)
    # Diagnostic provenance, never part of the character's spoken text.
    expression_path: Literal['agent_tools'] | None = None
    answer_type: Literal['agent_answer'] | None = None
    evidence_claims: list[EvidenceClaim] = Field(default_factory=list)
    # Character-authored memory is stored server-side and excluded from client payloads.
    agent_memory: str | None = Field(default=None, max_length=240, exclude=True)
    agent_memory_importance: int | None = Field(default=None, ge=1, le=10, exclude=True)
    agent_reflection: str | None = Field(default=None, max_length=300, exclude=True)
    agent_persona: dict[str, str] | None = Field(default=None, exclude=True)
