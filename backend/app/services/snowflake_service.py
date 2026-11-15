import asyncio
import uuid
from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.cloud import GitHub, Repo, Snowflake, SnowflakeCredentials
from app.models import GitHubRepo, SnowflakeConnection, User, UserRole
from app.repositories import GitHubRepoRepository, SnowflakeConnectionRepository
from app.security import CredentialCipher
from app.services.auth_service import PermissionDeniedError
from app.services.github_service import GitHubNotInitialisedError


class SnowflakeNotConfiguredError(Exception):
    pass


class SnowflakeService:
    def __init__(
        self,
        session: AsyncSession,
        connections: SnowflakeConnectionRepository,
        github_repos: GitHubRepoRepository,
        cipher: CredentialCipher,
        github_factory: Callable[[], GitHub],
    ) -> None:
        self._session = session
        self._connections = connections
        self._github_repos = github_repos
        self._cipher = cipher
        # Built on demand so a missing GitHub config surfaces as a handled error, not at wiring time.
        self._github_factory = github_factory

    async def initialise(
        self, *, actor: User, credentials: SnowflakeCredentials
    ) -> SnowflakeConnection:
        """Verify the details, push them to the account's GitHub repo as Actions secrets, store them.

        Nothing is persisted unless Snowflake accepted the details and every secret reached
        GitHub, so the DB and the repo never disagree. Calling again replaces the secrets.
        """
        if actor.role != UserRole.OWNER:
            raise PermissionDeniedError("Only account owners can connect Snowflake")
        repo_record = await self._github_repos.get_by_account_id(actor.account_id)
        if repo_record is None or not repo_record.ready:
            raise GitHubNotInitialisedError("Initialise GitHub before connecting Snowflake")

        await asyncio.to_thread(Snowflake, credentials=credentials)
        connection = await self._connections.upsert(
            account_id=actor.account_id,
            snowflake_account=credentials.account,
            username=credentials.user,
            role=credentials.role,
            warehouse=credentials.warehouse,
            database=credentials.database,
            schema=credentials.schema,
            encrypted_private_key=self._cipher.encrypt(credentials.private_key),
        )
        try:
            await self._push_secrets(repo_record, credentials)
        except Exception:
            await self._session.rollback()
            raise
        await self._session.commit()
        return connection

    async def _push_secrets(self, record: GitHubRepo, credentials: SnowflakeCredentials) -> None:
        repo = Repo(record.name, record.html_url, record.default_branch)
        github = self._github_factory()
        try:
            for name, value in credentials.as_env().items():
                await github.set_secret(repo, name, value)
        finally:
            await github.aclose()

    async def load(self, account_id: uuid.UUID) -> Snowflake:
        """Rebuild the Snowflake class for an account from its stored (decrypted) details."""
        c = await self._connections.get_by_account_id(account_id)
        if c is None:
            raise SnowflakeNotConfiguredError("Snowflake has not been connected for this account")
        credentials = SnowflakeCredentials(
            account=c.snowflake_account,
            user=c.username,
            private_key=self._cipher.decrypt(c.encrypted_private_key),
            role=c.role,
            warehouse=c.warehouse,
            database=c.database,
            schema=c.schema,
        )
        return await asyncio.to_thread(Snowflake, credentials=credentials)
