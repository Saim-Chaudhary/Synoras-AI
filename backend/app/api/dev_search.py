"""Debug endpoint: plain vector search over your own documents (no model writes an answer).

Unlike the other /dev endpoints it NEEDS a login, because it returns the text of documents.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.rag.embeddings import EmbeddingError
from app.rag.search import search_chunks
from app.schemas.document import SearchHit, SearchRequest

router = APIRouter(prefix="/dev", tags=["dev (temporary)"])


@router.post("/search", response_model=list[SearchHit])
def search(
    body: SearchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        return search_chunks(db, user.user_id, body.query, body.top_k, settings)
    except EmbeddingError as error:
        raise HTTPException(status_code=503, detail=str(error)) from None
