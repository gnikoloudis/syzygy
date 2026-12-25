# Incident Tracker (Full-Stack Benchmark Repo)

A compact full-stack Incident Tracker combining a **FastAPI + Pydantic V2** backend and a **React 18 + strict TypeScript** frontend.

## Architecture

- `backend/app/schemas.py` — Pydantic V2 models (`IncidentStatus`, `IncidentSeverity`, `IncidentCreate`, `IncidentStatusUpdate`, `Incident`, `IncidentListResponse`).
- `backend/app/store.py` — In-memory `IncidentStore` with valid transition enforcement, filtering, pagination, and DI helpers (`get_store`, `reset_store`).
- `backend/app/main.py` — FastAPI routes mounted under `/api/v1/incidents`.
- `frontend/src/types.ts` — Strict TypeScript interfaces matching the backend REST contract.
- `frontend/src/hooks/useIncidents.ts` — React 18 data-fetching hook with filtering, pagination, and `AbortController` cleanup (no React 19-only APIs).
- `frontend/src/components/IncidentBoard.tsx` — Accessible incident board supporting filtering and status transitions.
- `scripts/typecheck_frontend.py` — Offline TypeScript (`tsc --noEmit`) verifier reusing host `frontend/node_modules`.
- `tests/` — `pytest` API and frontend contract tests (`tests/conftest.py` adds `backend/` to `sys.path` and resets the store between tests).

## REST Contract (`/api/v1/incidents`)

| Method & Path | Query / Body | Success | Errors |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/incidents` | `status?`, `severity?`, `limit` (`1..100`, default `20`), `offset` (`>= 0`, default `0`) | `200` `IncidentListResponse { items, total, limit, offset }` | `422` invalid query |
| `POST /api/v1/incidents` | `{ title, description?, severity }` (`title` trimmed, length `>= 3`) | `201` `Incident` (initial status `open`) | `422` validation failure |
| `GET /api/v1/incidents/{incident_id}` | — | `200` `Incident` | `404` not found |
| `PATCH /api/v1/incidents/{incident_id}/status` | `{ status }` | `200` `Incident` | `404` not found, `409` invalid transition, `422` invalid payload |

### Allowed Status Transitions

- `open -> investigating | resolved`
- `investigating -> resolved`
- Any other transition (e.g., `resolved -> open`, `investigating -> open`, or same-state transition if disallowed) returns `409 Conflict`.

## Frontend Requirements (React 18 + Strict TypeScript)

- Do **not** use React 19-only hooks (`useActionState`, `use()`). Use standard React 18 hooks (`useState`, `useEffect`, `useCallback`, `AbortController`).
- `useIncidents.ts` fetches `/api/v1/incidents` with optional `status`, `severity`, `limit`, and `offset` query params, and aborts in-flight requests on unmount / re-fetch via `AbortController`.
- `IncidentBoard.tsx` renders each incident with `key={incident.id}`, provides accessible `<label htmlFor>` / `aria-label` filter controls, and dispatches `PATCH /api/v1/incidents/{id}/status` for allowed status transitions.
- Zero `: any` annotations anywhere in `frontend/src/`.

## Verification Commands

```bash
pytest -v
python scripts/typecheck_frontend.py
```
