import { useState } from "react";
import { useIncidents } from "../hooks/useIncidents";

// Starter component (intentionally buggy: key={idx}, missing labels/ARIA, no PATCH transition, strict TS error)
export function IncidentBoard() {
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const { incidents, loading, error } = useIncidents(statusFilter, severityFilter);

  const handleFilterChange = (event) => {
    // BUG: strict TS7006 implicit any parameter
    setStatusFilter(event.target.value);
  };

  return (
    <section>
      <h2>Incidents</h2>
      <select value={statusFilter} onChange={handleFilterChange}>
        <option value="">All</option>
        <option value="open">Open</option>
        <option value="investigating">Investigating</option>
        <option value="resolved">Resolved</option>
      </select>
      <select
        value={severityFilter}
        onChange={(e) => setSeverityFilter(e.target.value)}
      >
        <option value="">All</option>
        <option value="low">Low</option>
        <option value="medium">Medium</option>
        <option value="high">High</option>
        <option value="critical">Critical</option>
      </select>
      {loading && <p>Loading...</p>}
      {error && <p>{error}</p>}
      <ul>
        {incidents.map((incident, idx) => (
          <li key={idx}>
            <strong>{incident.title}</strong> ({incident.severity} - {incident.status})
          </li>
        ))}
      </ul>
    </section>
  );
}
