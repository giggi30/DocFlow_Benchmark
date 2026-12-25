import type {
  BackendStatus,
  BenchmarkRunRecord,
  ModelInfo,
  SmokeResponse,
  TaskName,
} from '../types/benchmark';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || JSON.stringify(err);
    } catch {
      detail = await res.text();
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => requestJson<{ status: string; phase: string }>('/api/health'),

  getStatus: () => requestJson<BackendStatus>('/api/models/status'),

  listModels: (task?: TaskName, refresh = false, includeLive = false) => {
    const params = new URLSearchParams();
    if (task) params.set('task', task);
    if (refresh) params.set('refresh', 'true');
    if (includeLive) params.set('include_live', 'true');
    return requestJson<{
      models: ModelInfo[];
      live_synced: boolean;
      live_error: string | null;
      has_openrouter_key: boolean;
    }>(`/api/models?${params.toString()}`);
  },

  smokeDecisions: (payload: {
    model_id: string;
    adapter_type: 'openrouter' | 'local_http';
    state_json: Record<string, unknown>;
    options: string[];
    instructions: string;
    mock_mode: boolean;
  }) =>
    requestJson<SmokeResponse>('/api/smoke/decisions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  smokeChat: (payload: {
    model_id: string;
    adapter_type: 'openrouter' | 'local_http';
    prompt: string;
    stream: boolean;
    temperature: number;
    max_tokens: number;
    mock_mode: boolean;
  }) =>
    requestJson<SmokeResponse>('/api/smoke/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  listRuns: (task?: string) =>
    requestJson<{ runs: BenchmarkRunRecord[] }>(
      task ? `/api/runs?task=${encodeURIComponent(task)}` : '/api/runs',
    ),

  deleteRun: (runId: string) =>
    requestJson<{ deleted: boolean; id: string }>(`/api/runs/${runId}`, {
      method: 'DELETE',
    }),
};
