import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SnowflakeConnection


class SnowflakeConnectionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_account_id(self, account_id: uuid.UUID) -> SnowflakeConnection | None:
        result = await self._session.execute(
            select(SnowflakeConnection).where(SnowflakeConnection.account_id == account_id)
        )
        return result.scalar_one_or_none()

    async def upsert(
        self,
        *,
        account_id: uuid.UUID,
        snowflake_account: str,
        username: str,
        role: str,
        warehouse: str,
        database: str,
        schema: str,
        encrypted_private_key: str,
    ) -> SnowflakeConnection:
        conn = await self.get_by_account_id(account_id)
        if conn is None:
            conn = SnowflakeConnection(account_id=account_id)
            self._session.add(conn)
        conn.snowflake_account = snowflake_account
        conn.username = username
        conn.role = role
        conn.warehouse = warehouse
        conn.database = database
        conn.schema = schema
        conn.encrypted_private_key = encrypted_private_key
        await self._session.flush()
        return conn
