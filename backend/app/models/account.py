from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampedEntity


class Account(TimestampedEntity):
    __tablename__ = "accounts"

    name: Mapped[str] = mapped_column(String(255))
    domain: Mapped[str] = mapped_column(String(253), unique=True, index=True)

    users: Mapped[list["User"]] = relationship(back_populates="account")  # noqa: F821
