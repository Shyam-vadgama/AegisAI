"""
AegisAI — Open-source AI Governance, Risk & Compliance Platform
Copyright (C) 2024 Sarthak Doshi (github.com/SdSarthak)
SPDX-License-Identifier: AGPL-3.0-only
"""

import uuid
from contextlib import asynccontextmanager
from typing import Dict, Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
import structlog

from app.core.config import settings
from app.core.database import engine, Base
from app.core.logger import setup_logger
from app.api.v1 import api_router, badge
import app.models  # ensure all ORM models are imported so tables are created

# -------------------------------------------------------------------
# Logging Setup
# -------------------------------------------------------------------
logger = setup_logger(enable_json=True)

# -------------------------------------------------------------------
# Lifespan Handler
# -------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Handles startup and shutdown events for the FastAPI application.
    """
    logger.info("Starting AegisAI backend...")
    
    try:
        # Initialize database tables during application startup
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables initialized.")
    except Exception:
        logger.exception("Failed to initialize database tables")
        raise 

    yield  # Control is passed to FastAPI and the application runs

    logger.info("Shutting down AegisAI backend...")
    # Place any teardown logic here (e.g., closing thread pools, background tasks)

# -------------------------------------------------------------------
# FastAPI Application Initialization
# -------------------------------------------------------------------
app = FastAPI(
    title="AegisAI",
    description=(
        "Open-source AI Governance, Risk & Compliance platform. "
        "Helps organisations comply with the EU AI Act, guard LLM systems "
        "against prompt injection, and query regulatory knowledge via RAG."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    license_info={
        "name": "AGPL-3.0",
        "url": "https://www.gnu.org/licenses/agpl-3.0.html",
    },
    contact={
        "name": "Sarthak Doshi",
        "url": "https://github.com/SdSarthak/AegisAI",
    },
    lifespan=lifespan,
)

# -------------------------------------------------------------------
# Middleware
# -------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def structlog_middleware(request: Request, call_next):
    # Clear context vars for the new request
    structlog.contextvars.clear_contextvars()

    # Extract or generate correlation ID
    correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())

    # Bind to structlog context
    structlog.contextvars.bind_contextvars(
        correlation_id=correlation_id,
        method=request.method,
        path=request.url.path,
        client_ip=request.client.host if request.client else None
    )

    response = await call_next(request)

    # Optional: Inject the correlation ID back into the response headers
    response.headers["X-Correlation-ID"] = correlation_id

    return response

# -------------------------------------------------------------------
# Routing
# -------------------------------------------------------------------
app.include_router(api_router, prefix=settings.API_V1_PREFIX)
app.include_router(badge.router, prefix="/badge")

# -------------------------------------------------------------------
# Root & Health Endpoints
# -------------------------------------------------------------------
@app.get("/", tags=["Health"])
def root() -> Dict[str, Any]:
    return {
        "project": "AegisAI",
        "version": app.version,
        "docs": app.docs_url,
        "github": "https://github.com/SdSarthak/AegisAI",
        "modules": ["compliance", "guard", "rag"],
    }

@app.get("/health", tags=["Health"])
def health_check() -> Dict[str, Any]:
    """
    Validates application health and verifies database connectivity.
    """
    db_status = "connected"
    overall_status = "healthy"

    try:
        # Perform a lightweight ping to the database to ensure connection is alive
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Database health check failed")
        db_status = "disconnected"
        overall_status = "degraded"

    return {
        "status": overall_status,
        "database": db_status,
        "version": app.version,
        "service": "AegisAI Backend"
    }
