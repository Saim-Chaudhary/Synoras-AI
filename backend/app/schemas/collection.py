"""What the collection endpoints receive and send."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class CollectionCreate(BaseModel):
    name: Name
    description: Description = ""


class CollectionUpdate(BaseModel):
    name: Name | None = None
    description: Description | None = None


class CollectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    collection_id: int
    name: str
    description: str
    created_at: datetime


class GraphHealth(BaseModel):
    ready: int  # documents whose graph is ready
    working: int  # still indexing or building
    failed: int
    entities: int
    relations: int


class Summary(BaseModel):
    document_count: int
    graph: GraphHealth


class CollectionSummary(CollectionOut, Summary):
    pass


class CollectionList(BaseModel):
    collections: list[CollectionSummary]
    unsorted: Summary
    total_documents: int
    max_documents: int
    max_per_collection: int
    max_upload_mb: int
