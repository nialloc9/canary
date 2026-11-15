from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account, User, UserRole
from app.repositories import AccountRepository, RevokedTokenRepository, UserRepository
from app.security import InvalidTokenError, JWTService, PasswordHasher, TokenClaims


class AuthError(Exception):
    pass


class EmailAlreadyRegisteredError(AuthError):
    pass


class DomainAlreadyRegisteredError(AuthError):
    pass


class InvalidCredentialsError(AuthError):
    pass


class PermissionDeniedError(AuthError):
    pass


@dataclass(frozen=True)
class IssuedToken:
    access_token: str
    expires_in: int


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        accounts: AccountRepository,
        users: UserRepository,
        revoked_tokens: RevokedTokenRepository,
        hasher: PasswordHasher,
        jwt_service: JWTService,
    ) -> None:
        self._session = session
        self._accounts = accounts
        self._users = users
        self._revoked = revoked_tokens
        self._hasher = hasher
        self._jwt = jwt_service

    async def create_account(
        self, *, account_name: str, domain: str, email: str, password: str
    ) -> tuple[Account, User, IssuedToken]:
        """Create an account together with its first (owner) user."""
        password_hash = await self._hasher.hash(password)
        try:
            account = await self._accounts.add(account_name, domain.lower())
        except IntegrityError as exc:
            await self._session.rollback()
            raise DomainAlreadyRegisteredError("Domain is already registered") from exc
        user = await self._add_user(account.id, email, password_hash, UserRole.OWNER)
        return account, user, self._issue(user)

    async def create_user(
        self, *, actor: User, email: str, password: str, role: UserRole
    ) -> User:
        """Create a user inside the actor's account. Owners only."""
        if actor.role != UserRole.OWNER:
            raise PermissionDeniedError("Only account owners can create users")
        password_hash = await self._hasher.hash(password)
        return await self._add_user(actor.account_id, email, password_hash, role)

    async def authenticate(self, *, email: str, password: str) -> IssuedToken:
        user = await self._users.get_by_email(email.lower())
        valid = await self._hasher.verify(password, user.password_hash if user else None)
        if user is None or not valid or not user.is_active:
            raise InvalidCredentialsError("Incorrect email or password")
        return self._issue(user)

    async def reauthenticate(self, token: str) -> IssuedToken:
        """Exchange a still-valid token for a fresh one."""
        user = await self.user_from_token(token)
        return self._issue(user)

    async def logout(self, token: str) -> None:
        """Revoke the token so it can no longer be used or reauthenticated."""
        claims = await self._claims_from_token(token)
        await self._revoked.add(claims.jti, claims.expires_at)
        await self._session.commit()

    async def user_from_token(self, token: str) -> User:
        claims = await self._claims_from_token(token)
        user = await self._users.get_by_id(claims.user_id)
        if user is None or not user.is_active or user.account_id != claims.account_id:
            raise InvalidCredentialsError("Invalid or expired token")
        return user

    async def _claims_from_token(self, token: str) -> TokenClaims:
        try:
            claims = self._jwt.decode(token)
        except InvalidTokenError as exc:
            raise InvalidCredentialsError(str(exc)) from exc
        if await self._revoked.is_revoked(claims.jti):
            raise InvalidCredentialsError("Token has been revoked")
        return claims

    async def _add_user(self, account_id, email: str, password_hash: str, role: UserRole) -> User:
        try:
            user = await self._users.add(
                account_id=account_id, email=email.lower(), password_hash=password_hash, role=role
            )
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise EmailAlreadyRegisteredError("Email is already registered") from exc
        return user

    def _issue(self, user: User) -> IssuedToken:
        return IssuedToken(
            access_token=self._jwt.issue(user.id, user.account_id),
            expires_in=self._jwt.expires_in,
        )
