"""The Account page: "Your data" counts and deleting the account (SRS FR-2, BR-1)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.auth import http_error
from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import AccountDeletion, AccountOverview
from app.services import account_service
from app.services.auth_service import AuthError

router = APIRouter(prefix="/account", tags=["account"])


@router.get("/overview", response_model=AccountOverview)
def overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> AccountOverview:
    return account_service.overview(db, user)


@router.delete("", status_code=204)
def delete_account(
    body: AccountDeletion,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Delete the signed-in user and everything they own. There is no user id in the address: it is
    always the account of the token, so another user can never be deleted."""
    try:
        account_service.delete_account(db, user, body.password, settings)
    except AuthError as error:
        raise http_error(error) from None
