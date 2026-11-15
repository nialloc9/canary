import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.cloud import (
    GitHubAuthError,
    GitHubError,
    GitHubNotConfiguredError,
    InvalidSnowflakeCredentialsError,
    SnowflakeCredentials,
    SnowflakeError,
)
from app.dependencies import get_current_user, get_snowflake_service
from app.models import User
from app.schemas import SnowflakeConnectionRead, SnowflakeInit
from app.security import CredentialCipherError
from app.services import GitHubNotInitialisedError, PermissionDeniedError, SnowflakeService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/snowflake", tags=["snowflake"])


@router.post("/init", response_model=SnowflakeConnectionRead)
async def init_snowflake(
    body: SnowflakeInit,
    actor: User = Depends(get_current_user),
    service: SnowflakeService = Depends(get_snowflake_service),
):
    """Connect the account's Snowflake.

    The details are verified by connecting, written to the account's GitHub repo as the
    SNOWFLAKE_* Actions secrets, then stored (private key encrypted). Requires GitHub to be
    initialised first. Safe to call again to change details or rotate the key.
    """
    credentials = SnowflakeCredentials(
        account=body.account,
        user=body.user,
        private_key=body.private_key.get_secret_value(),
        role=body.role,
        warehouse=body.warehouse,
        database=body.database,
        schema=body.schema_,
    )
    try:
        c = await service.initialise(actor=actor, credentials=credentials)
    except PermissionDeniedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except GitHubNotInitialisedError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except InvalidSnowflakeCredentialsError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except (GitHubNotConfiguredError, GitHubAuthError) as exc:
        logger.exception("GitHub misconfigured")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Server misconfigured") from exc
    except GitHubError as exc:
        logger.exception("Updating GitHub secrets failed")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not update GitHub secrets") from exc
    except SnowflakeError as exc:
        logger.exception("Snowflake request failed")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    except CredentialCipherError as exc:
        logger.exception("Credential encryption misconfigured")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Server misconfigured") from exc
    return SnowflakeConnectionRead(
        account=c.snowflake_account,
        user=c.username,
        role=c.role,
        warehouse=c.warehouse,
        database=c.database,
        schema_=c.schema,
    )
