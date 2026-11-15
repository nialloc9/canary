import uuid
import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.models import UserRole


def _bcrypt_safe(password: str) -> str:
    if len(password.encode()) > 72:
        raise ValueError("Password must be at most 72 bytes")
    return password


_DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def _valid_domain(domain: str) -> str:
    domain = domain.strip().lower()
    if not _DOMAIN_RE.match(domain):
        raise ValueError("Must be a valid domain name, e.g. example.com")
    return domain


Domain = Annotated[str, AfterValidator(_valid_domain)]
Password = Annotated[str, Field(min_length=8), AfterValidator(_bcrypt_safe)]


class AccountCreate(BaseModel):
    account_name: str = Field(min_length=1, max_length=255)
    domain: Domain
    email: EmailStr
    password: Password


class UserCreate(BaseModel):
    email: EmailStr
    password: Password
    role: UserRole = UserRole.MEMBER


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    email: EmailStr
    role: UserRole


class AccountCreated(TokenResponse):
    account_id: uuid.UUID
    domain: str
    user: UserRead
