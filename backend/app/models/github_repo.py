import uuid

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import TimestampedEntity


class GitHubRepo(TimestampedEntity):
    """The monorepo created for an account in Pensieve's GitHub."""

    __tablename__ = "github_repos"

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), unique=True
    )
    name: Mapped[str] = mapped_column(String(100))
    html_url: Mapped[str] = mapped_column(String(512))
    default_branch: Mapped[str] = mapped_column(String(255))
    # False while setup (push, secrets, variables) is incomplete, so a failed init can be retried.
    ready: Mapped[bool] = mapped_column(Boolean, default=False)
    # True once the .github workflows have been pushed via POST /github/actions.
    actions_pushed: Mapped[bool] = mapped_column(Boolean, default=False)
