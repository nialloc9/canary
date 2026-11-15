import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AWSConnection


class AWSConnectionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_account_id(self, account_id: uuid.UUID) -> AWSConnection | None:
        result = await self._session.execute(
            select(AWSConnection).where(AWSConnection.account_id == account_id)
        )
        return result.scalar_one_or_none()

    async def upsert(
        self,
        *,
        account_id: uuid.UUID,
        region: str,
        aws_account_id: str,
        state_bucket: str,
        encrypted_credentials: str,
    ) -> AWSConnection:
        conn = await self.get_by_account_id(account_id)
        if conn is None:
            conn = AWSConnection(account_id=account_id)
            self._session.add(conn)
        conn.region = region
        conn.aws_account_id = aws_account_id
        conn.state_bucket = state_bucket
        conn.encrypted_credentials = encrypted_credentials
        await self._session.flush()
        return conn
