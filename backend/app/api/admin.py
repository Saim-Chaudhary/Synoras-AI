"""/admin: accounts and system monitoring, for administrators only (SRS FR-25, FR-26).

require_admin is on the whole router, so no endpoint here can be added without it. There is
deliberately no endpoint that returns a chat, memory, document, note or project (BR-25).
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.admin import monitoring, service
from app.api.deps import require_admin
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.admin import ActionOut, ResetLink, SystemStatus, UserPage, UserStatus

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

STATUS_FOR_KIND = {"not_found": 404, "self": 409, "last_admin": 409, "not_active": 409}


def http_error(error: service.AdminError) -> HTTPException:
    return HTTPException(status_code=STATUS_FOR_KIND[error.kind], detail=error.message)


@router.get("/users", response_model=UserPage)
def users(
    q: str = Query(default="", max_length=150),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    total, items = service.list_users(db, q, limit, offset)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.post("/users/{user_id}/deactivate", response_model=UserStatus)
def deactivate(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        user = service.deactivate(db, admin.user_id, user_id)
    except service.AdminError as error:
        db.rollback()
        raise http_error(error) from None
    return {"user_id": user.user_id, "status": user.status}


@router.post("/users/{user_id}/reactivate", response_model=UserStatus)
def reactivate(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        user = service.reactivate(db, admin.user_id, user_id)
    except service.AdminError as error:
        raise http_error(error) from None
    return {"user_id": user.user_id, "status": user.status}


@router.post("/users/{user_id}/reset-link", response_model=ResetLink)
def reset_link(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """A single-use password reset link, shown once."""
    try:
        return service.create_reset_link(db, admin.user_id, user_id, settings)
    except service.AdminError as error:
        raise http_error(error) from None


@router.get("/actions", response_model=list[ActionOut])
def actions(db: Session = Depends(get_db)):
    return service.recent_actions(db)


@router.get("/system", response_model=SystemStatus)
def system(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return monitoring.system_status(db, settings)
