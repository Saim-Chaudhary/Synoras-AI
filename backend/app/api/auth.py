"""Register, log in, log out, who am I, change name and password (SRS FR-1, FR-2)."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_session, get_current_user
from app.core.config import Settings, get_settings
from app.core.rate_limit import register_attempts
from app.core.security import TokenClaims, create_access_token, require_jwt_secret
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    NameChange,
    PasswordChange,
    PasswordReset,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
    UserResponse,
)
from app.services.auth_service import (
    AuthError,
    authenticate,
    change_password,
    end_all_sessions,
    end_session,
    register_user,
    rename_user,
    reset_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

STATUS_FOR_KIND = {
    "email_taken": 409,  # conflict: that email is already registered
    "weak_password": 422,  # the input is not acceptable
    "invalid_login": 401,  # wrong email, wrong password or deactivated: deliberately the same
    "locked": 423,  # the account is temporarily locked
    # Not 401 on purpose: the browser treats 401 as "your session ended" and logs the person out.
    "wrong_password": 400,
    "bad_reset_link": 400,
    "last_admin": 409,
}


def http_error(error: AuthError) -> HTTPException:
    headers = {"WWW-Authenticate": "Bearer"} if error.kind == "invalid_login" else None
    return HTTPException(
        status_code=STATUS_FOR_KIND[error.kind], detail=error.message, headers=headers
    )


@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(
    body: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RegisterResponse:
    """Create an account and log in (the token comes back with the new user)."""
    require_jwt_secret(settings)  # fail BEFORE creating an account we could not log in
    address = request.client.host if request.client else "unknown"
    limit = settings.register_limit_per_hour
    if limit and not register_attempts.allow(address, limit):
        raise HTTPException(status_code=429, detail="Too many new accounts from this network. Try again in an hour.")
    try:
        user = register_user(db, body.name, body.email, body.password)
    except AuthError as error:
        raise http_error(error) from None
    token = create_access_token(user.user_id, user.role, settings, version=user.token_version)
    return RegisterResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Check email and password and return an access token."""
    require_jwt_secret(settings)
    try:
        user = authenticate(db, body.email, body.password)
    except AuthError as error:
        raise http_error(error) from None
    return TokenResponse(access_token=create_access_token(user.user_id, user.role, settings, version=user.token_version))


@router.post("/reset-password", status_code=204)
def reset_my_password(body: PasswordReset, db: Session = Depends(get_db)) -> None:
    """Set a new password with the link an administrator made. No login needed."""
    try:
        reset_password(db, body.token, body.new_password)
    except AuthError as error:
        raise http_error(error) from None


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)) -> User:
    """Who am I? Needs a valid token: this is the example of a protected endpoint."""
    return user


@router.patch("/me", response_model=UserResponse)
def change_name(
    body: NameChange, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> User:
    """Change the display name. The email cannot be changed."""
    return rename_user(db, user, body.name)


@router.post("/logout", status_code=204)
def logout(
    session: tuple[User, TokenClaims] = Depends(get_current_session), db: Session = Depends(get_db)
) -> None:
    """End THIS session: the token in the request stops working at once, on the server too."""
    user, claims = session
    end_session(db, user, claims.jti, claims.expires_at)


@router.post("/logout-all", status_code=204)
def logout_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    """End every session of this user, including this one."""
    end_all_sessions(db, user)
    db.commit()


@router.post("/change-password", response_model=TokenResponse)
def change_my_password(
    body: PasswordChange,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Change the password. Every other session ends; this one gets a new token and stays in."""
    try:
        change_password(db, user, body.current_password, body.new_password)
    except AuthError as error:
        raise http_error(error) from None
    return TokenResponse(
        access_token=create_access_token(user.user_id, user.role, settings, version=user.token_version)
    )
