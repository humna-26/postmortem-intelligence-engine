from contextlib import asynccontextmanager

import psycopg2
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.database.postgres import init_pool, close_pool
from backend.database.mongodb import init_indexes, close_mongo

from backend.routes import (
    teams,
    users,
    services,
    incidents,
    postmortems,
    action_items,
    tags,
    analytics,
    escalation,
    timeline,
    departments,
    auth_routes,
)
from backend.mongo_routes import (
    investigation_notes,
    metric_snapshots,
    log_snippets,
)


# ---------------------------------------------------------------------------
# Lifespan: startup + shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    init_pool()
    init_indexes()
    yield
    # Shutdown
    close_pool()
    close_mongo()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="PostMortem API",
    description=(
        "Incident Post-Mortem Intelligence Engine — "
        "polyglot persistence (PostgreSQL + MongoDB)"
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Global exception handlers
# ---------------------------------------------------------------------------

@app.exception_handler(psycopg2.Error)
async def psycopg2_error_handler(request: Request, exc: psycopg2.Error):
    return JSONResponse(
        status_code=500,
        content={"detail": f"Database error: {exc.pgerror or str(exc)}"},
    )


# ---------------------------------------------------------------------------
# PostgreSQL routes
# ---------------------------------------------------------------------------

app.include_router(auth_routes.router,  prefix="/api/auth",         tags=["auth"])
app.include_router(departments.router,  prefix="/api/departments",  tags=["departments"])
app.include_router(teams.router,        prefix="/api/teams",        tags=["teams"])
app.include_router(users.router,        prefix="/api/users",        tags=["users"])
app.include_router(services.router,     prefix="/api/services",     tags=["services"])
app.include_router(incidents.router,    prefix="/api/incidents",    tags=["incidents"])
app.include_router(postmortems.router,  prefix="/api/postmortems",  tags=["postmortems"])
app.include_router(action_items.router, prefix="/api/action-items", tags=["action-items"])
app.include_router(tags.router,         prefix="/api/tags",         tags=["tags"])
app.include_router(analytics.router,    prefix="/api/analytics",    tags=["analytics"])
app.include_router(escalation.router,   prefix="/api/escalation",   tags=["escalation"])

# Timeline routes are nested under /api/incidents/{id}/timeline
app.include_router(timeline.router, prefix="/api/incidents", tags=["timeline"])

# ---------------------------------------------------------------------------
# MongoDB routes
# ---------------------------------------------------------------------------

app.include_router(
    investigation_notes.router,
    prefix="/api/mongo/notes",
    tags=["investigation-notes"],
)
app.include_router(
    metric_snapshots.router,
    prefix="/api/mongo/metrics",
    tags=["metric-snapshots"],
)
app.include_router(
    log_snippets.router,
    prefix="/api/mongo/logs",
    tags=["log-snippets"],
)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/health", tags=["health"])
def health_check():
    return {"status": "ok", "service": "PostMortem API", "version": "1.0.0"}
