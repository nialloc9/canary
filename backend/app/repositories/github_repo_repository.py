import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GitHubRepo


class GitHubRepoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_account_id(self, account_id: uuid.UUID) -> GitHubRepo | None:
        result = await self._session.execute(select(GitHubRepo).where(GitHubRepo.account_id == account_id))
        return result.scalar_one_or_none()

    async def add(
        self, *, account_id: uuid.UUID, name: str, html_url: str, default_branch: str
    ) -> GitHubRepo:
        repo = GitHubRepo(
            account_id=account_id, name=name, html_url=html_url, default_branch=default_branch, ready=False, actions_pushed=False
        )
        self._session.add(repo)
        await self._session.flush()
        return repo
