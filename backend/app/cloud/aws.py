import json
from dataclasses import asdict, dataclass

import boto3
from botocore.exceptions import BotoCoreError, ClientError

_BAD_CREDENTIAL_CODES = {
    "InvalidClientTokenId",
    "SignatureDoesNotMatch",
    "ExpiredToken",
    "AuthFailure",
    "UnrecognizedClientException",
}


class AWSError(Exception):
    pass


class InvalidAWSCredentialsError(AWSError):
    pass


class StateBucketTakenError(AWSError):
    pass


class AWSProvisioningError(AWSError):
    pass


@dataclass(frozen=True)
class AWSCredentials:
    access_key_id: str
    secret_access_key: str
    session_token: str | None = None

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str) -> "AWSCredentials":
        return cls(**json.loads(raw))

    def __repr__(self) -> str:  # never leak secrets into logs
        return "AWSCredentials(access_key_id=%r, secret_access_key='***')" % self.access_key_id


class AWS:
    """A customer's AWS account.

    Constructing it verifies the credentials and ensures the Terraform remote-state
    bucket exists. Every step is idempotent, so constructing it repeatedly is safe.
    Locking uses S3-native lockfiles (Terraform >= 1.10), so no DynamoDB table is needed.
    """

    def __init__(self, *, credentials: AWSCredentials, region: str) -> None:
        self.region = region
        self._session = boto3.Session(
            aws_access_key_id=credentials.access_key_id,
            aws_secret_access_key=credentials.secret_access_key,
            aws_session_token=credentials.session_token,
            region_name=region,
        )
        self.aws_account_id = self._verify_identity()
        self.state_bucket = f"pensieve-tfstate-{self.aws_account_id}-{region}"
        self._ensure_state_bucket()

    def backend_config(self) -> dict[str, str | bool]:
        """Values for a Terraform ``backend "s3"`` block (add ``key`` per stack)."""
        return {
            "bucket": self.state_bucket,
            "region": self.region,
            "encrypt": True,
            "use_lockfile": True,
        }

    def _verify_identity(self) -> str:
        try:
            return self._session.client("sts").get_caller_identity()["Account"]
        except ClientError as exc:
            if exc.response["Error"]["Code"] in _BAD_CREDENTIAL_CODES:
                raise InvalidAWSCredentialsError("AWS credentials were rejected") from exc
            raise AWSProvisioningError(f"Could not verify AWS credentials: {self._code(exc)}") from exc
        except BotoCoreError as exc:
            raise AWSProvisioningError(f"Could not reach AWS: {exc}") from exc

    def _ensure_state_bucket(self) -> None:
        s3 = self._session.client("s3")
        bucket = self.state_bucket
        try:
            create_args: dict = {"Bucket": bucket}
            if self.region != "us-east-1":  # us-east-1 rejects an explicit LocationConstraint
                create_args["CreateBucketConfiguration"] = {"LocationConstraint": self.region}
            try:
                s3.create_bucket(**create_args)
            except ClientError as exc:
                code = self._code(exc)
                if code == "BucketAlreadyExists":
                    raise StateBucketTakenError(f"Bucket {bucket} is owned by another AWS account") from exc
                if code != "BucketAlreadyOwnedByYou":
                    raise

            # Versioning is required for safe state history and S3 lockfiles.
            s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
            s3.put_bucket_encryption(
                Bucket=bucket,
                ServerSideEncryptionConfiguration={
                    "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
                },
            )
            s3.put_public_access_block(
                Bucket=bucket,
                PublicAccessBlockConfiguration={
                    "BlockPublicAcls": True,
                    "IgnorePublicAcls": True,
                    "BlockPublicPolicy": True,
                    "RestrictPublicBuckets": True,
                },
            )
            s3.put_bucket_policy(Bucket=bucket, Policy=json.dumps(self._tls_only_policy(bucket)))
        except ClientError as exc:
            raise AWSProvisioningError(f"Could not set up state bucket: {self._code(exc)}") from exc
        except BotoCoreError as exc:
            raise AWSProvisioningError(f"Could not reach AWS: {exc}") from exc

    @staticmethod
    def _tls_only_policy(bucket: str) -> dict:
        return {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Sid": "DenyInsecureTransport",
                    "Effect": "Deny",
                    "Principal": "*",
                    "Action": "s3:*",
                    "Resource": [f"arn:aws:s3:::{bucket}", f"arn:aws:s3:::{bucket}/*"],
                    "Condition": {"Bool": {"aws:SecureTransport": "false"}},
                }
            ],
        }

    @staticmethod
    def _code(exc: ClientError) -> str:
        return exc.response.get("Error", {}).get("Code", "Unknown")
