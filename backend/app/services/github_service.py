import re

from sqlalchemy.ext.asyncio import AsyncSession

from app.cloud import GitHub, MonorepoBuilder, Repo
from app.models import GitHubRepo, User, UserRole
from app.repositories import (
    AccountRepository,
    AWSConnectionRepository,
    GitHubRepoRepository,
    SnowflakeConnectionRepository,
)
from app.services.auth_service import PermissionDeniedError


class GitHubAlreadyInitialisedError(Exception):
    pass


class GitHubNotInitialisedError(Exception):
    pass


class ActionsAlreadyPushedError(Exception):
    pass


class ConnectionsMissingError(Exception):
    pass


class GitHubService:
    def __init__(
        self,
        session: AsyncSession,
        accounts: AccountRepository,
        aws_connections: AWSConnectionRepository,
        snowflake_connections: SnowflakeConnectionRepository,
        repos: GitHubRepoRepository,
        github: GitHub,
        builder: MonorepoBuilder,
        app_name: str,
    ) -> None:
        self._session = session
        self._accounts = accounts
        self._aws = aws_connections
        self._snowflake = snowflake_connections
        self._repos = repos
        self._github = github
        self._builder = builder
        self._app_name = app_name

    async def initialise(self, *, actor: User) -> GitHubRepo:
        """Create the account's monorepo and push the templates.

        AWS and Snowflake secrets are added later, when those are connected.

        Resumable: if an earlier attempt created the repo but didn't finish, the remaining
        steps run again against that repo.
        """
        if actor.role != UserRole.OWNER:
            raise PermissionDeniedError("Only account owners can initialise GitHub")

        record = await self._repos.get_by_account_id(actor.account_id)
        if record is not None and record.ready:
            raise GitHubAlreadyInitialisedError("GitHub is already initialised for this account")

        if record is None:
            account = await self._accounts.get(actor.account_id)
            name = f"{self._app_name}-{self.slugify(account.domain)}"[:100]
            repo = await self._github.create_repo(name, f"Data platform for {account.name}")
            # Persist straight away so a failure below leaves a resumable record.
            record = await self._repos.add(
                account_id=actor.account_id,
                name=repo.name,
                html_url=repo.html_url,
                default_branch=repo.default_branch,
            )
            await self._session.commit()
        else:
            repo = Repo(record.name, record.html_url, record.default_branch)

        await self._github.push_files(repo, self._builder.base_files(), "Initial platform monorepo")

        record.ready = True
        await self._session.commit()
        return record

    async def publish_actions(self, *, actor: User) -> GitHubRepo:
        """Push the ``.github`` workflows that deploy cloud/ and warehouse/, once.

        Requires GitHub, AWS and Snowflake to be connected, because the workflows need their
        secrets. Refuses to run twice so it can never overwrite workflows the customer edited.
        """
        if actor.role != UserRole.OWNER:
            raise PermissionDeniedError("Only account owners can publish GitHub Actions")
        record = await self._repos.get_by_account_id(actor.account_id)
        if record is None or not record.ready:
            raise GitHubNotInitialisedError("Initialise GitHub first")
        if record.actions_pushed:
            raise ActionsAlreadyPushedError("GitHub Actions have already been published")

        missing = []
        if await self._aws.get_by_account_id(actor.account_id) is None:
            missing.append("AWS")
        if await self._snowflake.get_by_account_id(actor.account_id) is None:
            missing.append("Snowflake")
        if missing:
            raise ConnectionsMissingError(f"Connect {' and '.join(missing)} before publishing GitHub Actions")

        repo = Repo(record.name, record.html_url, record.default_branch)
        await self._github.push_files(repo, self._builder.github_actions_files(), "Add GitHub Actions workflows")
        record.actions_pushed = True
        await self._session.commit()
        return record

    @staticmethod
    def slugify(domain: str) -> str:
        return re.sub(r"[^a-z0-9]+", "-", domain.lower()).strip("-")
