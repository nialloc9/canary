import json
from dataclasses import asdict, dataclass

import snowflake.connector as sf_connector
from cryptography.hazmat.primitives import serialization
from snowflake.connector import errors as sf_errors


class SnowflakeError(Exception):
    pass


class InvalidSnowflakeCredentialsError(SnowflakeError):
    pass


@dataclass(frozen=True)
class SnowflakeCredentials:
    account: str  # account identifier, e.g. "myorg-myaccount"
    user: str
    private_key: str  # unencrypted PKCS8 PEM, as used by the dbt profile
    role: str
    warehouse: str
    database: str
    schema: str

    def as_env(self) -> dict[str, str]:
        """Names match the env vars read by the dbt profile in the warehouse template."""
        return {
            "SNOWFLAKE_ACCOUNT": self.account,
            "SNOWFLAKE_USER": self.user,
            "SNOWFLAKE_PRIVATE_KEY": self.private_key,
            "SNOWFLAKE_ROLE": self.role,
            "SNOWFLAKE_DATABASE": self.database,
            "SNOWFLAKE_WAREHOUSE": self.warehouse,
            "SNOWFLAKE_SCHEMA": self.schema,
        }

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str) -> "SnowflakeCredentials":
        return cls(**json.loads(raw))

    def __repr__(self) -> str:  # never leak the key into logs
        return f"SnowflakeCredentials(account={self.account!r}, user={self.user!r}, private_key='***')"


class Snowflake:
    """A customer's Snowflake account.

    Constructing it verifies the details by opening a key-pair authenticated connection
    with the given role and warehouse. The database and schema are deliberately not used
    to connect: Terraform creates them later, so they may not exist yet.
    """

    CONNECT_TIMEOUT = 20

    def __init__(self, *, credentials: SnowflakeCredentials) -> None:
        self.credentials = credentials
        self.account_locator = self._verify()

    def _verify(self) -> str:
        key = self._private_key_der(self.credentials.private_key)
        try:
            conn = sf_connector.connect(
                account=self.credentials.account,
                user=self.credentials.user,
                private_key=key,
                role=self.credentials.role,
                warehouse=self.credentials.warehouse,
                login_timeout=self.CONNECT_TIMEOUT,
                network_timeout=self.CONNECT_TIMEOUT,
            )
        except sf_errors.Error as exc:
            raise InvalidSnowflakeCredentialsError(
                f"Could not connect to Snowflake with the provided details: {exc.msg or exc}"
            ) from exc
        try:
            return conn.cursor().execute("SELECT CURRENT_ACCOUNT()").fetchone()[0]
        except sf_errors.Error as exc:
            raise SnowflakeError(f"Snowflake query failed: {exc.msg or exc}") from exc
        finally:
            conn.close()

    @staticmethod
    def _private_key_der(pem: str) -> bytes:
        try:
            key = serialization.load_pem_private_key(pem.encode(), password=None)
            return key.private_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        except (ValueError, TypeError) as exc:
            raise InvalidSnowflakeCredentialsError(
                "Private key must be an unencrypted PKCS8 PEM key"
            ) from exc
