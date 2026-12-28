"""Import every model here so Base.metadata knows all the tables (Alembic reads it)."""

from app.models.admin import AdminAction, ErrorEvent, JobRun, PasswordResetToken
from app.models.agent import AgentRun, AgentStep
from app.models.chat import Chat, Message, Subtask
from app.models.collection import Collection
from app.models.document import Document, DocumentChunk
from app.models.graph import (
    GraphEntity,
    GraphEntityChunk,
    GraphExtractionLog,
    GraphRelation,
    GraphRelationChunk,
)
from app.models.memory import Memory, MemoryConflict, MemoryRecheck, MemorySummaryText, MemoryVersion, MessageMemory
from app.models.project import Project, ProjectNote, Task
from app.models.retrieval import MessageRetrieval
from app.models.tracking import ProjectChatDigest, ProjectFact, ProjectState, ProjectSuggestion, ProjectTrackingRun
from app.models.user import LoginThrottle, RevokedToken, User
from app.models.web import MessageExtra, WebSearch

__all__ = [
    "AdminAction",
    "ErrorEvent",
    "JobRun",
    "PasswordResetToken",
    "AgentRun",
    "AgentStep",
    "Chat",
    "Collection",
    "Document",
    "DocumentChunk",
    "GraphEntity",
    "GraphEntityChunk",
    "GraphExtractionLog",
    "GraphRelation",
    "GraphRelationChunk",
    "LoginThrottle",
    "MessageRetrieval",
    "Memory",
    "MemoryConflict",
    "MemoryRecheck",
    "MemorySummaryText",
    "MemoryVersion",
    "Message",
    "MessageMemory",
    "Project",
    "ProjectChatDigest",
    "ProjectFact",
    "ProjectNote",
    "ProjectState",
    "ProjectSuggestion",
    "ProjectTrackingRun",
    "RevokedToken",
    "Subtask",
    "Task",
    "User",
    "MessageExtra",
    "WebSearch",
]
