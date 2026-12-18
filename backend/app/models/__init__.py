"""Import every model here so Base.metadata knows all the tables (Alembic reads it)."""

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
from app.models.user import User

__all__ = ["Chat", "Collection", "Document", "DocumentChunk", "GraphEntity", "GraphEntityChunk", "GraphExtractionLog", "GraphRelation", "GraphRelationChunk", "MessageRetrieval", "Memory", "MemoryConflict", "MemoryRecheck", "MemorySummaryText", "MemoryVersion", "Message", "MessageMemory", "Project", "ProjectChatDigest", "ProjectFact", "ProjectNote", "ProjectState", "ProjectSuggestion", "ProjectTrackingRun", "Subtask", "Task", "User"]
