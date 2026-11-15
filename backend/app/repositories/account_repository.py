import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account


class AccountRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, account_id: uuid.UUID) -> Account | None:
        return await self._session.get(Account, account_id)

    async def add(self, name: str, domain: str) -> Account:
        account = Account(name=name, domain=domain)
        self._session.add(account)
        await self._session.flush()
        return account
