import uuid

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import TimestampedEntity


class AWSConnection(TimestampedEntity):
    """An account's AWS credentials (encrypted at rest) and its Terraform state bucket."""

    __tablename__ = "aws_connections"

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), unique=True
    )
    region: Mapped[str] = mapped_column(String(32))
    aws_account_id: Mapped[str] = mapped_column(String(12))
    state_bucket: Mapped[str] = mapped_column(String(63))
    encrypted_credentials: Mapped[str] = mapped_column(Text)
