import asyncio
import uuid
from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.cloud import AWS, AWSCredentials, GitHub, MonorepoBuilder, Repo
from app.models import AWSConnection, GitHubRepo, User, UserRole
from app.repositories import AWSConnectionRepository, GitHubRepoRepository
from app.security import CredentialCipher
from app.services.auth_service import PermissionDeniedError
from app.services.github_service import GitHubNotInitialisedError


class AWSNotConfiguredError(Exception):
    pass


class AWSService:
    def __init__(
        self,
        session: AsyncSession,
        connections: AWSConnectionRepository,
        github_repos: GitHubRepoRepository,
        cipher: CredentialCipher,
        github_factory: Callable[[], GitHub],
        builder: MonorepoBuilder,
    ) -> None:
        self._session = session
        self._connections = connections
        self._github_repos = github_repos
        self._cipher = cipher
        # Built on demand so a missing GitHub config surfaces as a handled error, not at wiring time.
        self._github_factory = github_factory
        self._builder = builder

    async def initialise(
        self, *, actor: User, region: str, credentials: AWSCredentials
    ) -> tuple[AWS, AWSConnection]:
        """Validate the keys, create the state bucket, configure the GitHub repo, store the keys.

        The keys and state-bucket details are written to the account's repo as Actions
        secrets/variables. On the *first* connection the AWS ``cloud/`` project is also pushed to
        the default branch; later calls (key rotation, region change) never touch repo files, so
        the customer's edits to ``cloud/`` are safe. Nothing is persisted unless AWS accepted the
        keys and GitHub accepted every change, so the DB and the repo never disagree.
        """
        if actor.role != UserRole.OWNER:
            raise PermissionDeniedError("Only account owners can connect AWS")
        repo_record = await self._github_repos.get_by_account_id(actor.account_id)
        if repo_record is None or not repo_record.ready:
            raise GitHubNotInitialisedError("Initialise GitHub before connecting AWS")

        first_connection = await self._connections.get_by_account_id(actor.account_id) is None

        aws = await asyncio.to_thread(AWS, credentials=credentials, region=region)
        connection = await self._connections.upsert(
            account_id=actor.account_id,
            region=region,
            aws_account_id=aws.aws_account_id,
            state_bucket=aws.state_bucket,
            encrypted_credentials=self._cipher.encrypt(credentials.to_json()),
        )
        try:
            await self._push_config(
                repo_record,
                aws,
                credentials,
                push_template=first_connection,
            )
        except Exception:
            await self._session.rollback()
            raise
        await self._session.commit()
        return aws, connection

    async def load(self, account_id: uuid.UUID) -> AWS:
        """Rebuild the AWS class for an account from its stored (decrypted) credentials."""
        connection = await self._connections.get_by_account_id(account_id)
        if connection is None:
            raise AWSNotConfiguredError("AWS has not been connected for this account")
        credentials = AWSCredentials.from_json(self._cipher.decrypt(connection.encrypted_credentials))
        return await asyncio.to_thread(AWS, credentials=credentials, region=connection.region)

    async def _push_config(
        self, record: GitHubRepo, aws: AWS, credentials: AWSCredentials, *, push_template: bool
    ) -> None:
        repo = Repo(record.name, record.html_url, record.default_branch)
        github = self._github_factory()
        try:
            await github.set_secret(repo, "AWS_ACCESS_KEY_ID", credentials.access_key_id)
            await github.set_secret(repo, "AWS_SECRET_ACCESS_KEY", credentials.secret_access_key)
            await github.set_secret(repo, "AWS_SESSION_TOKEN", credentials.session_token or "")
            await github.set_variable(repo, "AWS_REGION", aws.region)
            await github.set_variable(repo, "TF_STATE_BUCKET", aws.state_bucket)
            # No workflows here: those are pushed by POST /github/actions.
            if push_template:
                await github.push_files(repo, self._builder.cloud_files("aws"), "Add AWS cloud project")
        finally:
            await github.aclose()
