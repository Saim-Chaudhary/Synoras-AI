"""Request and response shapes of /memories (FR-5 to FR-10)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MemoryType = Literal["stable", "slow", "fast"]


class MemoryOut(BaseModel):
    memory_id: int
    text: str
    type: MemoryType
    category: str
    status: Literal["active", "needs_check", "archived"]
    confidence: float = Field(description="0 to 1, computed from the last confirmation (show it as a percentage)")
    days_until_check: float | None = Field(description="Days left before it needs a check; 0 = needs a check now; empty = archived")
    last_confirmed_at: datetime
    created_at: datetime
    updated_at: datetime
    source_chat_id: int | None
    source_message_id: int | None


class MemoryCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    type: MemoryType = "slow"
    category: str = Field(default="general", max_length=50)


class MemoryUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=2000)
    type: MemoryType | None = None
    category: str | None = Field(default=None, max_length=50)
    status: Literal["active", "archived"] | None = None


class DeleteAll(BaseModel):
    confirm: bool = False


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version_id: int
    memory_id: int
    text: str
    type: MemoryType
    changed_at: datetime
    reason: str


class ConflictOut(BaseModel):
    conflict_id: int
    existing_memory_id: int
    existing_text: str
    new_text: str
    new_type: MemoryType
    new_category: str
    status: Literal["pending", "resolved"]
    resolution: Literal["keep_old", "use_new", "keep_both"] | None
    created_at: datetime
    resolved_at: datetime | None


class ResolveBody(BaseModel):
    resolution: Literal["keep_old", "use_new", "keep_both"]


class MemorySetting(BaseModel):
    memory_enabled: bool


class MemorySettingUpdate(BaseModel):
    enabled: bool


class MemorySummary(BaseModel):
    active: int
    needs_check: int
    archived: int
    pending_conflicts: int


class SavedMemory(BaseModel):
    memory_id: int
    text: str


class NewConflict(BaseModel):
    conflict_id: int
    existing_memory_id: int
    new_text: str


class MemoryActivity(BaseModel):
    """What the background job made from one message (empty while it has not finished)."""

    saved: list[SavedMemory]
    conflicts: list[NewConflict]


class CategoryCount(BaseModel):
    category: str
    count: int


class BulkAction(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)
    action: Literal["archive", "delete"]


class SummaryText(BaseModel):
    """The paragraph on the Memory page. text is only set in the state "ready"."""

    state: Literal["off", "too_few", "unavailable", "ready", "updating", "waiting"]
    text: str | None
    generated_at: datetime | None
    memory_count: int
    newer: bool = Field(description="Memories were added since it was written")
