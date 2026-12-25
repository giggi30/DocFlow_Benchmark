import { useState } from 'react';
import {
  Activity,
  Brain,
  Check,
  Clock,
  Coins,
  Copy,
  Database,
  Server,
  Sparkles,
  Zap,
} from 'lucide-react';
import type { OpenRouterTelemetry } from '../types/benchmark';

interface TelemetryBannerProps {
  telemetry: OpenRouterTelemetry | null;
}

export function TelemetryBanner({ telemetry }: TelemetryBannerProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    if (!telemetry?.generation_id) return;
    await navigator.clipboard.writeText(telemetry.generation_id);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  if (!telemetry) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl px-4 py-2.5 flex items-center justify-between text-xs text-slate-500">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-slate-400" />
          <span>
            Telemetria OpenRouter pronta — lancia uno smoke test per vedere TTFT, Latenza Totale, Token Reasoning, Token Cached, Provider, Generation ID e €/1.000 pratiche.
          </span>
        </div>
        <span className="font-mono text-[11px] bg-slate-100 text-slate-500 px-2 py-0.5 rounded">
          IDLE
        </span>
      </div>
    );
  }

  return (
    <div
      className={`rounded-xl border px-4 py-2.5 shadow-sm transition-colors ${
        telemetry.simulated
          ? 'bg-amber-50/90 border-amber-300 text-amber-950'
          : 'bg-slate-900 border-slate-800 text-slate-100'
      }`}
    >
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs">
        <div className="flex items-center gap-1.5">
          {telemetry.simulated ? (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-200 text-amber-900 font-semibold text-[10px] tracking-wide">
              <Sparkles className="w-3 h-3" /> SIMULATED
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 font-semibold text-[10px] tracking-wide">
              LIVE
            </span>
          )}
        </div>

        <MetricPill
          icon={<Zap className="w-3.5 h-3.5 text-sky-400" />}
          label="TTFT"
          value={telemetry.ttft_ms != null ? `${telemetry.ttft_ms.toFixed(0)} ms` : '—'}
          simulated={telemetry.simulated}
        />
        <MetricPill
          icon={<Clock className="w-3.5 h-3.5 text-indigo-400" />}
          label="Totale"
          value={`${telemetry.total_latency_ms.toFixed(0)} ms`}
          simulated={telemetry.simulated}
        />
        <MetricPill
          icon={<Brain className="w-3.5 h-3.5 text-purple-400" />}
          label="Reasoning"
          value={`${telemetry.tokens_reasoning.toLocaleString()} tok`}
          simulated={telemetry.simulated}
        />
        <MetricPill
          icon={<Database className="w-3.5 h-3.5 text-emerald-400" />}
          label="Cached"
          value={`${telemetry.tokens_cached.toLocaleString()} tok`}
          simulated={telemetry.simulated}
        />
        <MetricPill
          icon={<Server className="w-3.5 h-3.5 text-amber-400" />}
          label="Provider"
          value={telemetry.provider_name || '—'}
          simulated={telemetry.simulated}
        />
        <MetricPill
          icon={<Coins className="w-3.5 h-3.5 text-rose-400" />}
          label="€/1.000 pratiche"
          value={`€ ${telemetry.cost_per_1000_eur.toFixed(3)}`}
          simulated={telemetry.simulated}
        />

        <div className="ml-auto flex items-center gap-1.5">
          <span className={telemetry.simulated ? 'text-amber-700' : 'text-slate-400'}>Gen ID:</span>
          <code
            className={`font-mono text-[11px] px-1.5 py-0.5 rounded max-w-[180px] truncate ${
              telemetry.simulated
                ? 'bg-amber-100 text-amber-900'
                : 'bg-slate-800 text-slate-200'
            }`}
            title={telemetry.generation_id}
          >
            {telemetry.generation_id}
          </code>
          <button
            type="button"
            onClick={handleCopy}
            className={`p-1 rounded transition-colors ${
              telemetry.simulated
                ? 'hover:bg-amber-200 text-amber-800'
                : 'hover:bg-slate-700 text-slate-300'
            }`}
            title="Copia Generation ID"
          >
            {copied ? (
              <Check className="w-3.5 h-3.5 text-emerald-500" />
            ) : (
              <Copy className="w-3.5 h-3.5" />
            )}
          </button>
        </div>
      </div>
    </div>
  );
}

function MetricPill({
  icon,
  label,
  value,
  simulated,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  simulated: boolean;
}) {
  return (
    <div className="flex items-center gap-1.5">
      {icon}
      <span className={simulated ? 'text-amber-700' : 'text-slate-400'}>{label}:</span>
      <span className={`font-mono font-semibold ${simulated ? 'text-amber-950' : 'text-white'}`}>
        {value}
      </span>
    </div>
  );
}
