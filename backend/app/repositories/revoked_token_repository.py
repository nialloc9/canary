from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RevokedToken


class RevokedTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, jti: str, expires_at: datetime) -> None:
        """Idempotent: revoking an already-revoked token is a no-op."""
        stmt = insert(RevokedToken).values(jti=jti, expires_at=expires_at).on_conflict_do_nothing()
        await self._session.execute(stmt)

    async def is_revoked(self, jti: str) -> bool:
        result = await self._session.execute(select(RevokedToken.jti).where(RevokedToken.jti == jti))
        return result.first() is not None
