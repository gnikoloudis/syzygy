"""FastAPI entrypoint for the Incident Tracker (starter version)."""

from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, Query

from app.schemas import Incident, IncidentCreate, IncidentSeverity, IncidentStatus
from app.store import store

app = FastAPI(title="Incident Tracker API", version="1.0.0")


@app.get("/api/v1/incidents")
def list_incidents(
    status: Optional[IncidentStatus] = Query(default=None),
    severity: Optional[IncidentSeverity] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    # BUG: returns flat list instead of IncidentListResponse and ignores DI / filtering / pagination
    return store.list_incidents(status=status, severity=severity, limit=limit, offset=offset)


@app.post("/api/v1/incidents", response_model=Incident)
def create_incident(payload: IncidentCreate):
    # BUG: returns HTTP 200 instead of 201 Created and does not use Annotated[IncidentStore, Depends(get_store)]
    return store.create_incident(payload)
