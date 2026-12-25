"""Pydantic schemas for the Incident Tracker API (starter version)."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel

IncidentStatus = Literal["open", "investigating", "resolved"]
IncidentSeverity = Literal["low", "medium", "high", "critical"]


class IncidentCreate(BaseModel):
    """Starter create schema missing whitespace stripping and min-length validation."""

    title: str
    description: Optional[str] = None
    severity: IncidentSeverity = "medium"


class Incident(BaseModel):
    """Incident representation returned by the API."""

    id: int
    title: str
    description: Optional[str] = None
    severity: IncidentSeverity
    status: IncidentStatus
