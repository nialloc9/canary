from cryptography.fernet import Fernet, InvalidToken


class CredentialCipherError(Exception):
    pass


class CredentialCipher:
    """Symmetric encryption (Fernet) for secrets stored in the database."""

    def __init__(self, key: str | None) -> None:
        if not key:
            raise CredentialCipherError("ENCRYPTION__KEY is not configured")
        try:
            self._fernet = Fernet(key.encode())
        except ValueError as exc:
            raise CredentialCipherError("ENCRYPTION__KEY is not a valid Fernet key") from exc

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode()).decode()
        except InvalidToken as exc:
            raise CredentialCipherError("Could not decrypt stored credentials") from exc
