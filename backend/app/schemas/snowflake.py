import re

from pydantic import BaseModel, Field, SecretStr, field_validator

_ACCOUNT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,254}$")
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]{0,254}$")


class SnowflakeInit(BaseModel):
    account: str = Field(description="Account identifier, e.g. myorg-myaccount")
    user: str = Field(min_length=1, max_length=255, pattern=r"^\S+$")
    private_key: SecretStr = Field(description="Unencrypted PKCS8 PEM private key (key-pair auth)")
    role: str
    warehouse: str
    database: str
    schema_: str = Field(validation_alias="schema")

    @field_validator("account")
    @classmethod
    def _valid_account(cls, v: str) -> str:
        v = v.strip()
        if not _ACCOUNT_RE.match(v):
            raise ValueError("Must be a Snowflake account identifier such as myorg-myaccount")
        return v

    @field_validator("role", "warehouse", "database", "schema_")
    @classmethod
    def _valid_identifier(cls, v: str) -> str:
        v = v.strip()
        if not _IDENT_RE.match(v):
            raise ValueError("Must be an unquoted Snowflake identifier (letters, digits, _ or $)")
        return v

    @field_validator("private_key")
    @classmethod
    def _looks_like_pem(cls, v: SecretStr) -> SecretStr:
        if "BEGIN PRIVATE KEY" not in v.get_secret_value():
            raise ValueError("Must be an unencrypted PKCS8 PEM key (-----BEGIN PRIVATE KEY-----)")
        return v


class SnowflakeConnectionRead(BaseModel):
    account: str
    user: str
    role: str
    warehouse: str
    database: str
    schema_: str = Field(serialization_alias="schema")
