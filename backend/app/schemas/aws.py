import re

from pydantic import BaseModel, Field, SecretStr, field_validator

_REGION_RE = re.compile(r"^[a-z]{2}(-[a-z]+)+-\d$")


class AWSInit(BaseModel):
    region: str
    access_key_id: str = Field(min_length=16, max_length=128)
    secret_access_key: SecretStr = Field(min_length=16)
    session_token: SecretStr | None = None

    @field_validator("region")
    @classmethod
    def _valid_region(cls, region: str) -> str:
        region = region.strip().lower()
        if not _REGION_RE.match(region):
            raise ValueError("Must be an AWS region such as eu-west-1")
        return region


class AWSStateBackend(BaseModel):
    region: str
    aws_account_id: str
    state_bucket: str
    backend_config: dict[str, str | bool]
