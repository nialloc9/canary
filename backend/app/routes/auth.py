from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import get_auth_service, get_bearer_token, get_current_user
from app.models import User
from app.schemas import (
    AccountCreate,
    AccountCreated,
    LoginRequest,
    TokenResponse,
    UserCreate,
    UserRead,
)
from app.services import (
    AuthService,
    DomainAlreadyRegisteredError,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    PermissionDeniedError,
)

router = APIRouter(prefix="/auth", tags=["auth"])

_UNAUTHORIZED = {"WWW-Authenticate": "Bearer"}


@router.post("/accounts", response_model=AccountCreated, status_code=status.HTTP_201_CREATED)
async def create_account(body: AccountCreate, auth: AuthService = Depends(get_auth_service)):
    """Create an account and its first (owner) user; returns a token for that user."""
    try:
        account, user, token = await auth.create_account(
            account_name=body.account_name, domain=body.domain, email=body.email, password=body.password
        )
    except (DomainAlreadyRegisteredError, EmailAlreadyRegisteredError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return AccountCreated(
        account_id=account.id,
        domain=account.domain,
        user=UserRead.model_validate(user),
        access_token=token.access_token,
        expires_in=token.expires_in,
    )


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(
    body: UserCreate,
    actor: User = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
):
    """Create a user in the caller's account. Requires an owner token."""
    try:
        user = await auth.create_user(
            actor=actor, email=body.email, password=body.password, role=body.role
        )
    except PermissionDeniedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return UserRead.model_validate(user)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, auth: AuthService = Depends(get_auth_service)):
    try:
        token = await auth.authenticate(email=body.email, password=body.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc), headers=_UNAUTHORIZED) from exc
    return TokenResponse(access_token=token.access_token, expires_in=token.expires_in)


@router.post("/reauth", response_model=TokenResponse)
async def reauth(
    token: str = Depends(get_bearer_token), auth: AuthService = Depends(get_auth_service)
):
    """Exchange a still-valid bearer token for a fresh one with a new expiry."""
    try:
        issued = await auth.reauthenticate(token)
    except InvalidCredentialsError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc), headers=_UNAUTHORIZED) from exc
    return TokenResponse(access_token=issued.access_token, expires_in=issued.expires_in)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    token: str = Depends(get_bearer_token), auth: AuthService = Depends(get_auth_service)
):
    """Revoke the presented token. Other tokens for the same user stay valid."""
    try:
        await auth.logout(token)
    except InvalidCredentialsError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc), headers=_UNAUTHORIZED) from exc
