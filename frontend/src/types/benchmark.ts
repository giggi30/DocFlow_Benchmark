export type TaskName =
  | 'supervisor'
  | 'ocr'
  | 'fiscal_dm'
  | 'vlm'
  | 'smoke_decisions'
  | 'smoke_chat';

export interface OpenRouterTelemetry {
  generation_id: string;
  model_requested: string;
  model_actual: string | null;
  provider_name: string | null;
  provider_attempts: Array<Record<string, unknown>>;
  ttft_ms: number | null;
  total_latency_ms: number;
  tokens_prompt: number;
  tokens_completion: number;
  tokens_reasoning: number;
  tokens_cached: number;
  tokens_total: number;
  cost_usd: number;
  cost_eur: number;
  cost_per_1000_eur: number;
  cache_discount_usd: number;
  usd_to_eur_rate: number;
  endpoint: string | null;
  generation_lookup_ok: boolean;
  simulated: boolean;
}

export interface BackendStatus {
  has_openrouter_key: boolean;
  openrouter_base_url: string;
  usd_to_eur_rate: number;
  local_adapters_configured: string[];
  phase: string;
}

export interface ModelInfo {
  id: string;
  name: string;
  category: string;
  supports_vision: boolean;
  is_free: boolean;
  is_local: boolean;
  local_url_configured?: boolean;
  context_length?: number;
  tasks: string[];
}

export interface SmokeResponse {
  run_id: string;
  task: string;
  model_id: string;
  adapter_type: string;
  output: Record<string, unknown>;
  telemetry: OpenRouterTelemetry;
  created_at: string;
}

export interface BenchmarkRunRecord {
  id: string;
  task: string;
  document_id: string | null;
  model_id: string;
  adapter_type: string;
  test_config: Record<string, unknown>;
  raw_input: Record<string, unknown>;
  raw_output: Record<string, unknown>;
  task_metrics: Record<string, unknown>;
  telemetry: OpenRouterTelemetry;
  ground_truth: Record<string, unknown> | null;
  created_at: string;
}
