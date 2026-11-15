import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.cloud import (
    AWSCredentials,
    AWSProvisioningError,
    GitHubAuthError,
    GitHubError,
    GitHubNotConfiguredError,
    InvalidAWSCredentialsError,
    StateBucketTakenError,
)
from app.dependencies import get_aws_service, get_current_user
from app.models import User
from app.schemas import AWSInit, AWSStateBackend
from app.security import CredentialCipherError
from app.services import AWSService, GitHubNotInitialisedError, PermissionDeniedError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/aws", tags=["aws"])


@router.post("/init", response_model=AWSStateBackend)
async def init_aws(
    body: AWSInit,
    actor: User = Depends(get_current_user),
    service: AWSService = Depends(get_aws_service),
):
    """Connect the account's AWS keys and create its Terraform state bucket.

    The keys are verified with AWS, the keys and state-bucket details are written to the
    account's GitHub repo (Actions secrets and variables), then the keys are stored encrypted.
    Requires GitHub to be initialised first. Safe to call again to rotate keys.
    """
    credentials = AWSCredentials(
        access_key_id=body.access_key_id,
        secret_access_key=body.secret_access_key.get_secret_value(),
        session_token=body.session_token.get_secret_value() if body.session_token else None,
    )
    try:
        aws, connection = await service.initialise(
            actor=actor, region=body.region, credentials=credentials
        )
    except PermissionDeniedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except GitHubNotInitialisedError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except InvalidAWSCredentialsError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except StateBucketTakenError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except AWSProvisioningError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    except (GitHubNotConfiguredError, GitHubAuthError) as exc:
        logger.exception("GitHub misconfigured")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Server misconfigured") from exc
    except GitHubError as exc:
        logger.exception("Updating GitHub secrets failed")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not update GitHub secrets") from exc
    except CredentialCipherError as exc:
        logger.exception("Credential encryption misconfigured")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Server misconfigured") from exc
    return AWSStateBackend(
        region=connection.region,
        aws_account_id=connection.aws_account_id,
        state_bucket=connection.state_bucket,
        backend_config=aws.backend_config(),
    )
