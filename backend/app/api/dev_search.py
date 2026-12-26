"""The old debug address of the document search. The page uses POST /documents/search now; this one
is off unless DEV_ENDPOINTS_ENABLED=true, and then needs an administrator (who searches only their
own documents)."""

from fastapi import APIRouter, Depends

from app.api.deps import require_dev
from app.api.documents import search_documents
from app.schemas.document import SearchHit

router = APIRouter(prefix="/dev", tags=["dev (temporary)"], dependencies=[Depends(require_dev)])

router.post("/search", response_model=list[SearchHit])(search_documents)
