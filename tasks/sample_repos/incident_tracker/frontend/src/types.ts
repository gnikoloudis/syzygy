// Starter types (intentionally incomplete and overly loose)

export interface Incident {
  id: number;
  title: string;
  description?: string | null;
  severity: string;
  status: string;
  metadata?: any;
}

export interface IncidentListResponse {
  items: any[];
}
