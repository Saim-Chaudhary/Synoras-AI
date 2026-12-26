"""Reusable checks that other endpoints plug in to protect themselves.

    @router.get("/something")
    def something(user: User = Depends(get_current_user)): ...        # any logged-in user

    @router.get("/admin/something")
    def admin_thing(admin: User = Depends(require_admin)): ...        # administrators only
"""

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import TokenClaims, TokenError, decode_token
from app.db.session import get_db
from app.models.user import RevokedToken, User

# Shows the "Authorize" button on /docs. auto_error=False so that WE answer a missing token
# with a clear 401 (FastAPI's own answer for "no token" has changed between versions).
bearer_scheme = HTTPBearer(
    auto_error=False,
    description="Paste the access_token you got from POST /auth/login (without the word Bearer).",
)


def unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=401, detail=message, headers={"WWW-Authenticate": "Bearer"}
    )


def get_current_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> tuple[User, TokenClaims]:
    """Read the token, find the user, and refuse everything that is not a valid live session."""
    if credentials is None:
        raise unauthorized("Not authenticated")
    try:
        claims = decode_token(credentials.credentials, settings)
    except TokenError:
        raise unauthorized("Invalid or expired token") from None

    user = db.get(User, claims.user_id)
    # Checked on every request, so deactivating an account stops its old tokens too.
    if user is None or user.status != "Active":
        raise unauthorized("Invalid or expired token")
    # "Log out of all devices" and a password change add 1 to token_version: older tokens end here.
    if claims.version != user.token_version:
        raise unauthorized("Invalid or expired token")
    # One device signed out: its token id is on the list until the token would have expired.
    if claims.jti and db.get(RevokedToken, claims.jti) is not None:
        raise unauthorized("Invalid or expired token")
    return user, claims


def get_current_user(session: tuple[User, TokenClaims] = Depends(get_current_session)) -> User:
    """The logged-in user (any endpoint that needs a login depends on this)."""
    return session[0]


def require_dev(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """The /dev test endpoints: not there at all unless DEV_ENDPOINTS_ENABLED=true, and then only
    for an administrator. The switch is checked first, so a closed server says nothing more."""
    if not settings.dev_endpoints_enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    return require_admin(get_current_session(credentials, db, settings)[0])


def require_admin(user: User = Depends(get_current_user)) -> User:
    """Only administrators pass. The role is read from the database on every request (the user row
    is loaded by get_current_session), never only from the token (SRS FR-25)."""
    if user.role != "Administrator":
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user
