"""What the /graph endpoints receive and send."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GraphNode(BaseModel):
    entity_id: int
    name: str
    entity_type: str
    description: str
    importance: float
    documents: list[str]  # file names the entity comes from


class GraphEdge(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    relation_id: int
    source_entity_id: int
    target_entity_id: int
    relation_type: str
    linked: bool  # guessed by the cross-piece pass


class DocumentNode(BaseModel):
    document_id: int
    name: str


class Mention(BaseModel):
    document_id: int
    entity_id: int
    count: int  # chunks of the document that mention the entity


class UserGraph(BaseModel):
    entities: list[GraphNode]
    relations: list[GraphEdge]
    total_entities: int  # in the chosen documents
    total_relations: int
    matching_entities: int  # after the filters: "showing len(entities) of this"
    truncated: bool
    max_nodes: int
    documents: list[DocumentNode]  # only with include_documents
    mentions: list[Mention]


class DocumentMentions(BaseModel):
    document_id: int
    file_name: str
    count: int


class Connection(BaseModel):
    entity_id: int
    name: str
    entity_type: str
    relation_type: str
    direction: str  # "out" or "in"
    linked: bool


class EntitySource(BaseModel):
    chunk_id: int
    document_id: int
    file_name: str
    page_no: int | None
    text: str


class EntityDetail(GraphNode):
    mentions: list[DocumentMentions]
    connections: list[Connection]
    sources: list[EntitySource]


class EntityMatch(BaseModel):
    entity_id: int
    name: str
    entity_type: str


class FocusRequest(BaseModel):
    entity_ids: list[int] = Field(default=[], max_length=200)
    chunk_ids: list[int] = Field(default=[], max_length=50)


class FocusGraph(BaseModel):
    entities: list[GraphNode]
    relations: list[GraphEdge]
    used_entity_ids: list[int]  # the rest only connect them
    truncated: bool


class Health(BaseModel):
    entities: int
    relations: int
    unconnected: int
    suspected_duplicates: int | None  # None: not asked for, or too large to check
    last_built: datetime | None


class DocumentHealth(Health):
    document_id: int


class CollectionHealth(Health):
    collection_id: int


class GraphHealthReport(BaseModel):
    overall: Health
    documents: list[DocumentHealth]
    collections: list[CollectionHealth]
    unsorted: Health


class Removed(BaseModel):
    removed: int
