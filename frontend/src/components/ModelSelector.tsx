import { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { api } from '../api/client';
import type { ModelInfo, TaskName } from '../types/benchmark';

interface ModelSelectorProps {
  task: TaskName;
  label?: string;
  value: string;
  adapterType: 'openrouter' | 'local_http';
  onChange: (modelId: string, adapterType: 'openrouter' | 'local_http') => void;
}

export function ModelSelector({
  task,
  label = 'Modello Candidato',
  value,
  adapterType,
  onChange,
}: ModelSelectorProps) {
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [syncError, setSyncError] = useState<string | null>(null);

  const loadModels = async (refresh = false, includeLive = false) => {
    setLoading(true);
    setSyncError(null);
    try {
      const res = await api.listModels(task, refresh, includeLive);
      setModels(res.models);
      if (res.live_error) setSyncError(res.live_error);
      if (!value && res.models.length > 0) {
        const first = res.models[0];
        onChange(first.id, first.is_local ? 'local_http' : 'openrouter');
      }
    } catch (e) {
      setSyncError(e instanceof Error ? e.message : 'Errore caricamento modelli');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadModels(false, false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [task]);

  const selectedModel = models.find((m) => m.id === value);

  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <label className="label-sm mb-0">{label}</label>
        <button
          type="button"
          onClick={() => loadModels(true, true)}
          disabled={loading}
          className="inline-flex items-center gap-1 text-[11px] font-medium text-indigo-600 hover:text-indigo-800"
          title="Sincronizza catalogo live OpenRouter"
        >
          <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
          Sync OpenRouter
        </button>
      </div>

      <select
        className="input-field font-mono text-xs"
        value={value}
        onChange={(e) => {
          const id = e.target.value;
          const m = models.find((item) => item.id === id);
          onChange(id, m?.is_local ? 'local_http' : 'openrouter');
        }}
      >
        {models.map((m) => (
          <option key={m.id} value={m.id}>
            {m.id}{' '}
            {m.is_local ? '[LOCAL]' : m.is_free ? '[FREE]' : `[${m.category.toUpperCase()}]`}
          </option>
        ))}
        {!selectedModel && value && <option value={value}>{value} [CUSTOM]</option>}
      </select>

      <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
        <span
          className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
            adapterType === 'local_http'
              ? 'bg-emerald-100 text-emerald-700'
              : 'bg-indigo-100 text-indigo-700'
          }`}
        >
          {adapterType === 'local_http' ? 'LOCAL HTTP' : 'OPENROUTER'}
        </span>
        {selectedModel?.is_free && (
          <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-sky-100 text-sky-700">
            FREE
          </span>
        )}
        {selectedModel?.category === 'decision' && (
          <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-amber-100 text-amber-800">
            DECISIONS API
          </span>
        )}
        {selectedModel?.supports_vision && (
          <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-purple-100 text-purple-700">
            VISION
          </span>
        )}
        {syncError && <span className="text-[11px] text-amber-700 truncate">{syncError}</span>}
      </div>
    </div>
  );
}
