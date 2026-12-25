"""API contract tests for the Incident Tracker FastAPI backend."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_list_incidents_returns_paginated_envelope_and_filters() -> None:
    resp = client.get("/api/v1/incidents")
    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body, dict)
    assert {"items", "total", "limit", "offset"} <= body.keys()
    assert body["total"] == 3
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert len(body["items"]) == 3

    by_status = client.get("/api/v1/incidents", params={"status": "open"})
    assert by_status.status_code == 200
    status_body = by_status.json()
    assert status_body["total"] == 1
    assert all(item["status"] == "open" for item in status_body["items"])

    by_severity = client.get("/api/v1/incidents", params={"severity": "high"})
    assert by_severity.status_code == 200
    severity_body = by_severity.json()
    assert severity_body["total"] == 1
    assert all(item["severity"] == "high" for item in severity_body["items"])

    paged = client.get("/api/v1/incidents", params={"limit": 1, "offset": 1})
    assert paged.status_code == 200
    paged_body = paged.json()
    assert paged_body["total"] == 3
    assert paged_body["limit"] == 1
    assert paged_body["offset"] == 1
    assert len(paged_body["items"]) == 1
    assert paged_body["items"][0]["id"] == 2


def test_create_incident_returns_201_and_trims_title() -> None:
    resp = client.post(
        "/api/v1/incidents",
        json={
            "title": "   Checkout timeout spike   ",
            "description": "5xx rate elevated in us-east-1",
            "severity": "high",
        },
    )
    assert resp.status_code == 201
    created = resp.json()
    assert created["title"] == "Checkout timeout spike"
    assert created["severity"] == "high"
    assert created["status"] == "open"
    assert isinstance(created["id"], int)

    fetched = client.get(f"/api/v1/incidents/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Checkout timeout spike"


def test_create_incident_rejects_blank_or_short_title() -> None:
    blank_resp = client.post(
        "/api/v1/incidents",
        json={"title": "   ", "severity": "low"},
    )
    assert blank_resp.status_code == 422

    short_resp = client.post(
        "/api/v1/incidents",
        json={"title": " ab ", "severity": "low"},
    )
    assert short_resp.status_code == 422


def test_get_incident_by_id_and_404() -> None:
    ok_resp = client.get("/api/v1/incidents/1")
    assert ok_resp.status_code == 200
    assert ok_resp.json()["id"] == 1

    missing_resp = client.get("/api/v1/incidents/9999")
    assert missing_resp.status_code == 404


def test_patch_incident_status_transitions_and_errors() -> None:
    # open -> investigating (200)
    to_inv = client.patch(
        "/api/v1/incidents/1/status",
        json={"status": "investigating"},
    )
    assert to_inv.status_code == 200
    assert to_inv.json()["status"] == "investigating"

    # investigating -> open is invalid (409)
    back_open = client.patch(
        "/api/v1/incidents/1/status",
        json={"status": "open"},
    )
    assert back_open.status_code == 409

    # investigating -> resolved (200)
    to_res = client.patch(
        "/api/v1/incidents/1/status",
        json={"status": "resolved"},
    )
    assert to_res.status_code == 200
    assert to_res.json()["status"] == "resolved"

    # resolved -> open is invalid (409)
    reopen = client.patch(
        "/api/v1/incidents/1/status",
        json={"status": "open"},
    )
    assert reopen.status_code == 409

    # open -> resolved directly (200)
    created = client.post(
        "/api/v1/incidents",
        json={"title": "Cache eviction storm", "severity": "medium"},
    )
    assert created.status_code == 201
    cid = created.json()["id"]
    direct_res = client.patch(
        f"/api/v1/incidents/{cid}/status",
        json={"status": "resolved"},
    )
    assert direct_res.status_code == 200
    assert direct_res.json()["status"] == "resolved"

    # Unknown ID returns 404
    missing = client.patch(
        "/api/v1/incidents/9999/status",
        json={"status": "resolved"},
    )
    assert missing.status_code == 404
