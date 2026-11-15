import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.cloud import GitHubAuthError, GitHubError, GitHubNotConfiguredError, RepoAlreadyExistsError
from app.dependencies import get_current_user, get_github_service
from app.models import User
from app.schemas import GitHubRepoRead
from app.security import CredentialCipherError
from app.services import (
    ActionsAlreadyPushedError,
    ConnectionsMissingError,
    GitHubAlreadyInitialisedError,
    GitHubNotInitialisedError,
    GitHubService,
    PermissionDeniedError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/github", tags=["github"])


@router.post("/init", response_model=GitHubRepoRead, status_code=status.HTTP_201_CREATED)
async def init_github(
    actor: User = Depends(get_current_user),
    service: GitHubService = Depends(get_github_service),
):
    """Create the account's monorepo (cloud/ Terraform + warehouse/ dbt + Actions workflows).

    First step: connect AWS and Snowflake afterwards. Safe to retry if a previous attempt
    failed part-way.
    """
    try:
        repo = await service.initialise(actor=actor)
    except PermissionDeniedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except (GitHubAlreadyInitialisedError, RepoAlreadyExistsError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except (GitHubNotConfiguredError, GitHubAuthError, CredentialCipherError) as exc:
        logger.exception("GitHub/encryption misconfigured")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Server misconfigured") from exc
    except GitHubError as exc:
        logger.exception("GitHub request failed")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "GitHub request failed") from exc
    return GitHubRepoRead(name=repo.name, html_url=repo.html_url, default_branch=repo.default_branch)


@router.post("/actions", response_model=GitHubRepoRead)
async def publish_actions(
    actor: User = Depends(get_current_user),
    service: GitHubService = Depends(get_github_service),
):
    """Push the GitHub Actions workflows (.github/) that deploy cloud/ and warehouse/.

    Last step: needs GitHub, AWS and Snowflake connected first, since the workflows use their
    secrets. Can only be done once, so it never overwrites workflows you have edited.
    """
    try:
        repo = await service.publish_actions(actor=actor)
    except PermissionDeniedError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except (GitHubNotInitialisedError, ConnectionsMissingError, ActionsAlreadyPushedError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except (GitHubNotConfiguredError, GitHubAuthError) as exc:
        logger.exception("GitHub misconfigured")
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Server misconfigured") from exc
    except GitHubError as exc:
        logger.exception("GitHub request failed")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "GitHub request failed") from exc
    return GitHubRepoRead(name=repo.name, html_url=repo.html_url, default_branch=repo.default_branch)
