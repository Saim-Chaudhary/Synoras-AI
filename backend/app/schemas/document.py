"""What the document endpoints receive and send."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: int
    collection_id: int | None  # None = Unsorted
    file_name: str
    file_type: str
    status: str  # Processing, Indexed or Failed
    failure_reason: str | None
    chunk_count: int
    embedded_count: int
    graph_status: str | None  # Pending, Extracting, Ready, Failed, or empty (not started)
    graph_error: str | None
    extracted_count: int = 0  # chunks the graph has read
    entity_count: int = 0
    relation_count: int = 0
    created_at: datetime


class DocumentMove(BaseModel):
    collection_id: int | None  # required; null means Unsorted


class EntityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    entity_id: int
    name: str
    entity_type: str
    description: str


class RelationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    relation_id: int
    source_entity_id: int
    target_entity_id: int
    relation_type: str


class DocumentGraph(BaseModel):
    entities: list[EntityOut]
    relations: list[RelationOut]


class GraphNode(EntityOut):
    documents: list[str]  # file names the entity comes from


class UserGraph(BaseModel):
    entities: list[GraphNode]
    relations: list[RelationOut]
    total_entities: int


class SearchRequest(BaseModel):
    query: str = Field(max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)

    @field_validator("query")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Write something to search for.")
        return value.strip()


class SearchHit(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_id: int
    document_id: int
    file_name: str
    page_no: int | None
    text: str
    score: float
