import uuid

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import TimestampedEntity


class SnowflakeConnection(TimestampedEntity):
    """An account's Snowflake connection details. Only the private key is encrypted at rest."""

    __tablename__ = "snowflake_connections"

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), unique=True
    )
    snowflake_account: Mapped[str] = mapped_column(String(255))
    username: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(255))
    warehouse: Mapped[str] = mapped_column(String(255))
    database: Mapped[str] = mapped_column(String(255))
    schema: Mapped[str] = mapped_column(String(255))
    encrypted_private_key: Mapped[str] = mapped_column(Text)
