import asyncio

import bcrypt


class PasswordHasher:
    """bcrypt hashing. Work runs in a thread so it doesn't block the event loop."""

    def __init__(self, rounds: int = 12) -> None:
        self._rounds = rounds
        # Verified against when a user doesn't exist, to keep login timing uniform.
        self._dummy_hash = bcrypt.hashpw(b"dummy", bcrypt.gensalt(rounds)).decode()

    async def hash(self, password: str) -> str:
        return await asyncio.to_thread(self._hash, password)

    async def verify(self, password: str, password_hash: str | None) -> bool:
        return await asyncio.to_thread(self._verify, password, password_hash or self._dummy_hash) and (
            password_hash is not None
        )

    def _hash(self, password: str) -> str:
        return bcrypt.hashpw(password.encode(), bcrypt.gensalt(self._rounds)).decode()

    @staticmethod
    def _verify(password: str, password_hash: str) -> bool:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
