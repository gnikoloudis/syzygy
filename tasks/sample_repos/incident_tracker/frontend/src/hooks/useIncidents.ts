import { useEffect, useState } from "react";
import type { Incident } from "../types";

// Starter hook (intentionally buggy: wrong endpoint, missing filters, no AbortController, strict TS error)
export function useIncidents(status?: string, severity?: string) {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>(null); // BUG: strict TS2345 (null not assignable to string)

  useEffect(() => {
    setLoading(true);
    fetch("/incidents")
      .then((res) => res.json())
      .then((data) => {
        setIncidents(data);
        setLoading(false);
      })
      .catch((err) => {
        setError(err.message);
        setLoading(false);
      });
  }, [status, severity]);

  return { incidents, loading, error };
}
