"""In-memory incident store (starter version)."""

from __future__ import annotations

from typing import List, Optional

from app.schemas import Incident, IncidentCreate, IncidentSeverity, IncidentStatus


class IncidentStore:
    """Starter store missing filtering, pagination, and transition enforcement."""

    def __init__(self) -> None:
        self._items: List[Incident] = [
            Incident(
                id=1,
                title="Database connection pool exhausted",
                description="Primary API pods are timing out waiting for connections.",
                severity="critical",
                status="open",
            ),
            Incident(
                id=2,
                title="Elevated latency on search endpoint",
                description="P95 search latency crossed 900ms after deploy.",
                severity="high",
                status="investigating",
            ),
            Incident(
                id=3,
                title="Webhook retry backlog cleared",
                description="Worker queue drained after rate-limit bump.",
                severity="low",
                status="resolved",
            ),
        ]
        self._next_id = 4

    def list_incidents(
        self,
        status: Optional[IncidentStatus] = None,
        severity: Optional[IncidentSeverity] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[Incident]:
        # BUG: ignores status, severity, limit, offset and returns raw list without total count
        return list(self._items)

    def create_incident(self, payload: IncidentCreate) -> Incident:
        incident = Incident(
            id=self._next_id,
            title=payload.title,
            description=payload.description,
            severity=payload.severity,
            status="open",
        )
        self._next_id += 1
        self._items.append(incident)
        return incident


store = IncidentStore()
