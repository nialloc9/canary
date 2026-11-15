from collections.abc import AsyncIterator
from functools import lru_cache

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import User
from app.repositories import (
    AccountRepository,
    AWSConnectionRepository,
    GitHubRepoRepository,
    RevokedTokenRepository,
    SnowflakeConnectionRepository,
    UserRepository,
)
from app.security import CredentialCipher, JWTService, PasswordHasher
from app.cloud import GitHub, MonorepoBuilder
from app.services import (
    AuthService,
    AWSService,
    GitHubService,
    InvalidCredentialsError,
    SnowflakeService,
)
from config import config

_auth_config = config["security"]["auth"]
_jwt_service = JWTService(_auth_config["jwt_secret"], _auth_config["expires_in"])
_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)


@lru_cache
def get_credential_cipher() -> CredentialCipher:
    return CredentialCipher(config["security"]["encryption"]["key"])


def get_aws_service(
    session: AsyncSession = Depends(get_session),
    cipher: CredentialCipher = Depends(get_credential_cipher),
) -> AWSService:
    return AWSService(
        session,
        AWSConnectionRepository(session),
        GitHubRepoRepository(session),
        cipher,
        lambda: GitHub(token=config["github"]["token"], owner=config["github"]["owner"]),
        MonorepoBuilder(),
    )


def get_snowflake_service(
    session: AsyncSession = Depends(get_session),
    cipher: CredentialCipher = Depends(get_credential_cipher),
) -> SnowflakeService:
    return SnowflakeService(
        session,
        SnowflakeConnectionRepository(session),
        GitHubRepoRepository(session),
        cipher,
        lambda: GitHub(token=config["github"]["token"], owner=config["github"]["owner"]),
    )


async def get_github_service(
    session: AsyncSession = Depends(get_session),
) -> AsyncIterator[GitHubService]:
    github = GitHub(token=config["github"]["token"], owner=config["github"]["owner"])
    try:
        yield GitHubService(
            session,
            AccountRepository(session),
            AWSConnectionRepository(session),
            SnowflakeConnectionRepository(session),
            GitHubRepoRepository(session),
            github,
            MonorepoBuilder(),
            config["app_name"],
        )
    finally:
        await github.aclose()


def get_auth_service(session: AsyncSession = Depends(get_session)) -> AuthService:
    return AuthService(
        session,
        AccountRepository(session),
        UserRepository(session),
        RevokedTokenRepository(session),
        _hasher,
        _jwt_service,
    )


def get_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    if credentials is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials


async def get_current_user(
    token: str = Depends(get_bearer_token),
    auth: AuthService = Depends(get_auth_service),
) -> User:
    try:
        return await auth.user_from_token(token)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, str(exc), headers={"WWW-Authenticate": "Bearer"}
        ) from exc
