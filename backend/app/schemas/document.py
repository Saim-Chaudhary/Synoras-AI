"""What the document endpoints receive and send."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: int
    file_name: str
    file_type: str
    status: str  # Processing, Indexed or Failed
    failure_reason: str | None
    chunk_count: int
    embedded_count: int
    created_at: datetime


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
