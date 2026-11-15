import asyncio
import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app import db
from app.routes import auth_router, aws_router, github_router, snowflake_router

logger = logging.getLogger(__name__)

app = FastAPI()
app.include_router(auth_router)
app.include_router(aws_router)
app.include_router(github_router)
app.include_router(snowflake_router)


@app.get("/health/server", status_code=200)
def health_server() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/db", status_code=200)
async def health_db():
    try:
        await asyncio.wait_for(db.ping(), timeout=5)
    except Exception:
        logger.exception("Database health check failed")
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return {"status": "ok"}
