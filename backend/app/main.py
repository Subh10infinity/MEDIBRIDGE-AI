from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    auth,
    expiry,
    facilities,
    forecast,
    insights,
    inventory,
    procurement,
    redistribution,
    simulation,
    stockout,
)
from app.core.config import get_settings
from app.database.seed import seed_database
from app.database.session import SessionLocal, init_db
from app.services.explanations import get_dashboard_insights
from app.services.redistribution import generate_redistribution_proposals

logger = logging.getLogger("medibridge")


def create_app(seed_on_startup: bool = True) -> FastAPI:
    @asynccontextmanager
    async def _lifespan(_app: FastAPI):
        if seed_on_startup:
            init_db()
            db = SessionLocal()
            try:
                res = seed_database(db)
                if res.get("seeded"):
                    generate_redistribution_proposals(db)
                # Pre-warm intelligence cache so the first UI load is instantaneous
                get_dashboard_insights(db)
            finally:
                db.close()
        yield

    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        description="AI-Powered Healthcare Medicine Supply Intelligence and Redistribution Platform",
        version="1.0.0",
        lifespan=_lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled internal error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal server error occurred."},
        )

    @app.get("/api/health", tags=["Health"])
    def health_check():
        return {"status": "ok", "service": settings.APP_NAME, "simulated_dataset": True}

    app.include_router(auth.router)
    app.include_router(facilities.router)
    app.include_router(inventory.router)
    app.include_router(forecast.router)
    app.include_router(stockout.router)
    app.include_router(expiry.router)
    app.include_router(redistribution.router)
    app.include_router(procurement.router)
    app.include_router(insights.router)
    app.include_router(simulation.router)

    return app


app = create_app(seed_on_startup=get_settings().ENVIRONMENT.lower() != "production")

