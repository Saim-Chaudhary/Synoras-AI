"""The shape of the data going in and out of the /chats endpoints."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.agent import TaskOut
from app.schemas.web import PlanOut, WebOut

# Same limit as the column. Spaces around the title are removed.
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]

MAX_MESSAGE_LENGTH = 8000


class ChatCreate(BaseModel):
    title: Title | None = None  # empty: the chat starts as "New chat" and gets a title from its first message


class ChatUpdate(BaseModel):
    """Rename a chat, pin or unpin it, or both."""

    title: Title | None = None
    pinned: bool | None = None

    @model_validator(mode="after")
    def something(self):
        if self.title is None and self.pinned is None:
            raise ValueError("Send a title or pinned.")
        return self


class ProjectRef(BaseModel):
    """Which project a chat belongs to (shown in the chat's header)."""

    project_id: int
    title: str


class ChatOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chat_id: int
    project_id: int | None = None  # empty for a personal chat
    title: str
    pinned: bool = False
    created_at: datetime
    updated_at: datetime


class RoutingOut(BaseModel):
    """How a reply was routed: shown as the small note under the reply (for the evaluation)."""

    complexity: str
    tier: str
    model: str
    seconds: float
    estimated_cost_usd: float | None
    note: str | None


class SourceOut(BaseModel):
    number: int
    document_id: int
    chunk_id: int | None = None
    file_name: str
    page_no: int | None
    cited: bool  # the answer refers to it


class RetrievalOut(BaseModel):
    """What a reply from the knowledge base used."""

    mode: str  # "graph", "similarity" or "none"
    entity_count: int
    relation_count: int
    sources: list[SourceOut]


class UsedMemoryOut(BaseModel):
    memory_id: int
    text: str


class MessageOut(BaseModel):
    message_id: int
    sender: Literal["user", "assistant"]
    text: str
    model_used: str | None
    created_at: datetime
    routing: RoutingOut | None = None  # only for replies
    retrieval: RetrievalOut | None = None  # only for knowledge base replies
    memories_used: list[UsedMemoryOut] = []  # the memories the model was given for this reply
    task: TaskOut | None = None  # only for answers made in Task mode
    web: WebOut | None = None  # only for answers that searched the web (or tried to)
    plan: PlanOut | None = None  # only for plan answers: the tasks behind "Create project"


class ChatDetail(ChatOut):
    project: ProjectRef | None = None
    messages: list[MessageOut]


# The largest number an id column can hold. A scope is only used once the reply is already
# streaming, too late for a clean error, so a larger number is refused here (BUG-05).
Id = Annotated[int, Field(ge=1, le=2_147_483_647)]


class KnowledgeScope(BaseModel):
    """Which documents an answer may use."""

    mode: Literal["all", "collection", "documents", "project"]
    collection_id: Id | None = None
    document_ids: list[Id] = Field(default=[], max_length=200)

    @model_validator(mode="after")
    def complete(self):
        if self.mode == "collection" and self.collection_id is None:
            raise ValueError("Say which collection.")
        if self.mode == "documents" and not self.document_ids:
            raise ValueError("Choose at least one document.")
        return self


class SendMessage(BaseModel):
    """What the user wants to do in a chat.

    send        add `text` as a new message and answer it
    regenerate  throw away the last reply and answer the last message again (no text needed)
    edit        replace the text of the last user message with `text`, throw away what came
                after it, and answer it again
    """

    action: Literal["send", "regenerate", "edit"] = "send"
    text: str | None = Field(default=None, max_length=MAX_MESSAGE_LENGTH)
    use_knowledge: bool = False  # answer from the knowledge base (all documents)
    scope: KnowledgeScope | None = None  # or only from these; it switches the knowledge base on
    web: bool = False  # search the web for this message (ignored when web search is not set up)
    task_mode: bool = False  # answer with the multi-agent task (planner, researcher, reviewer, responder)
