from app.routes.auth import router as auth_router
from app.routes.aws import router as aws_router
from app.routes.github import router as github_router
from app.routes.snowflake import router as snowflake_router

__all__ = ["auth_router", "aws_router", "github_router", "snowflake_router"]
