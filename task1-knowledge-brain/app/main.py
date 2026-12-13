
"""Knowledge Brain HTTP entrypoint."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import escalation, ingestion, query
from app.ingestion.scheduler import start, stop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown."""

    try:
        start()
        logger.info("Knowledge Brain scheduler started")
    except Exception:
        logger.exception("Scheduler startup failed")
        raise

    try:
        yield
    finally:
        try:
            stop()
            logger.info("Knowledge Brain scheduler stopped")
        except Exception:
            logger.exception("Scheduler shutdown failed")


app = FastAPI(
    title="Knowledge Brain",
    description="AI-powered support knowledge and consultant API",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(query.router)
app.include_router(ingestion.router)
app.include_router(escalation.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
