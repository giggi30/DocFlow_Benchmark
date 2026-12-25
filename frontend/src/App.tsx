import { useEffect, useState } from 'react';
import {
  Activity,
  Calculator,
  Eye,
  GitBranch,
  Loader2,
  Lock,
  MessageSquare,
  Play,
  ScanText,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { api } from './api/client';
import { ModelSelector } from './components/ModelSelector';
import { TelemetryBanner } from './components/TelemetryBanner';
import type {
  BackendStatus,
  BenchmarkRunRecord,
  OpenRouterTelemetry,
  SmokeResponse,
} from './types/benchmark';

type NavTab = 'phase1' | 'supervisor' | 'ocr' | 'fiscal_dm' | 'vlm';

const DEFAULT_DECISIONS_STATE = JSON.stringify(
  {
    doc_type: 'FATTURA_ESTERA',
    ocr_done: true,
    ocr_avg_confidence: 0.97,
    missing_fields: [],
    total_amount: 1220.0,
    currency: 'EUR',
  },
  null,
  2,
);

const DEFAULT_CHAT_PROMPT =
  'Verifica in modo sintetico: Fattura #INV-2026-01, Imponibile 1000.00 EUR, IVA 22% 220.00 EUR, Totale 1220.00 EUR. Rispondi in 2 righe.';

export default function App() {
  const [tab, setTab] = useState<NavTab>('phase1');
  const [status, setStatus] = useState<BackendStatus | null>(null);
  const [mockMode, setMockMode] = useState(false);
  const [telemetry, setTelemetry] = useState<OpenRouterTelemetry | null>(null);
  const [runs, setRuns] = useState<BenchmarkRunRecord[]>([]);

  // Decisions smoke state
  const [decModel, setDecModel] = useState('perplexity/guardian-1-decider');
  const [decAdapter, setDecAdapter] = useState<'openrouter' | 'local_http'>('openrouter');
  const [decStateText, setDecStateText] = useState(DEFAULT_DECISIONS_STATE);
  const [decOptionsText, setDecOptionsText] = useState(
    'ROUTE_OCR, ROUTE_VALIDATION, ROUTE_DOC_GEN, ESCALATE_HITL, OTHER',
  );
  const [decRunning, setDecRunning] = useState(false);
  const [decError, setDecError] = useState<string | null>(null);
  const [decResult, setDecResult] = useState<SmokeResponse | null>(null);

  // Chat smoke state
  const [chatModel, setChatModel] = useState('qwen/qwen3.8-27b');
  const [chatAdapter, setChatAdapter] = useState<'openrouter' | 'local_http'>('openrouter');
  const [chatPrompt, setChatPrompt] = useState(DEFAULT_CHAT_PROMPT);
  const [chatStream, setChatStream] = useState(true);
  const [chatRunning, setChatRunning] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [chatResult, setChatResult] = useState<SmokeResponse | null>(null);

  const loadRuns = async () => {
    try {
      const res = await api.listRuns();
      setRuns(res.runs);
    } catch {
      // backend might not be running yet
    }
  };

  useEffect(() => {
    api
      .getStatus()
      .then((s) => setStatus(s))
      .catch(() => {});
    loadRuns();
  }, []);

  const handleRunDecisions = async () => {
    setDecError(null);
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(decStateText);
    } catch {
      setDecError('JSON state non valido.');
      return;
    }
    const options = decOptionsText
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    setDecRunning(true);
    try {
      const res = await api.smokeDecisions({
        model_id: decModel,
        adapter_type: decAdapter,
        state_json: parsed,
        options,
        instructions: 'Scegli la prossima route della pipeline DocFlow per questo documento.',
        mock_mode: mockMode,
      });
      setDecResult(res);
      setTelemetry(res.telemetry);
      await loadRuns();
    } catch (e) {
      setDecError(e instanceof Error ? e.message : 'Errore chiamata /decisions');
    } finally {
      setDecRunning(false);
    }
  };

  const handleRunChat = async () => {
    setChatError(null);
    setChatRunning(true);
    try {
      const res = await api.smokeChat({
        model_id: chatModel,
        adapter_type: chatAdapter,
        prompt: chatPrompt,
        stream: chatStream,
        temperature: 0.0,
        max_tokens: 512,
        mock_mode: mockMode,
      });
      setChatResult(res);
      setTelemetry(res.telemetry);
      await loadRuns();
    } catch (e) {
      setChatError(e instanceof Error ? e.message : 'Errore chiamata /chat/completions');
    } finally {
      setChatRunning(false);
    }
  };

  const handleDeleteRun = async (id: string) => {
    try {
      await api.deleteRun(id);
      await loadRuns();
    } catch {
      // ignore
    }
  };

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 bg-slate-900 text-slate-100 flex flex-col border-r border-slate-800">
        <div className="px-5 py-5 border-b border-slate-800">
          <div className="text-base font-bold tracking-tight">DocFlow Benchmark</div>
          <div className="text-[11px] text-slate-400">Fase 1 — Scaffolding & Telemetry</div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          <SidebarButton
            active={tab === 'phase1'}
            onClick={() => setTab('phase1')}
            icon={<Activity className="w-4 h-4" />}
            label="Smoke Test Telemetria"
            sub="Fase 1 · Attiva"
          />

          <div className="pt-4 pb-1 px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            Prossime Fasi
          </div>

          <SidebarButton
            active={tab === 'supervisor'}
            onClick={() => setTab('supervisor')}
            icon={<GitBranch className="w-4 h-4" />}
            label="1. Supervisor"
            sub="Fase 2 · In arrivo"
            locked
          />
          <SidebarButton
            active={tab === 'ocr'}
            onClick={() => setTab('ocr')}
            icon={<ScanText className="w-4 h-4" />}
            label="2. OCR & Jev"
            sub="Fase 3 · In arrivo"
            locked
          />
          <SidebarButton
            active={tab === 'fiscal_dm'}
            onClick={() => setTab('fiscal_dm')}
            icon={<Calculator className="w-4 h-4" />}
            label="3. Fiscal DM"
            sub="Fase 3 · In arrivo"
            locked
          />
          <SidebarButton
            active={tab === 'vlm'}
            onClick={() => setTab('vlm')}
            icon={<Eye className="w-4 h-4" />}
            label="4. VLM Finale"
            sub="Fase 2 · In arrivo"
            locked
          />
        </nav>

        <div className="p-4 border-t border-slate-800 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-slate-400">OpenRouter Key</span>
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                status?.has_openrouter_key
                  ? 'bg-emerald-500/20 text-emerald-300'
                  : 'bg-amber-500/20 text-amber-300'
              }`}
            >
              {status?.has_openrouter_key ? 'CONFIGURATA' : 'ASSENTE'}
            </span>
          </div>

          <label className="flex items-center justify-between gap-2 bg-slate-800 rounded-lg px-2.5 py-2 cursor-pointer">
            <span className="flex items-center gap-1.5 text-slate-200">
              <Sparkles className="w-3.5 h-3.5 text-amber-400" />
              Modalità simulata
            </span>
            <input
              type="checkbox"
              checked={mockMode}
              onChange={(e) => setMockMode(e.target.checked)}
              className="rounded border-slate-600 text-amber-500"
            />
          </label>

          {status && (
            <div className="text-[10px] font-mono text-slate-500 text-center">
              Cambio fisso: 1 USD = {status.usd_to_eur_rate} EUR
            </div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-slate-200 px-6 py-3 space-y-2.5">
          {!status?.has_openrouter_key && !mockMode && (
            <div className="flex items-center justify-between gap-3 text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded-lg px-3 py-1.5">
              <span>
                <strong>OPENROUTER_API_KEY</strong> non ancora impostata in <code>backend/.env</code>. Puoi comunque testare tutta la pipeline Fase 1 con la modalità simulata (chiaramente marcata <code>SIMULATED</code>).
              </span>
              <button
                type="button"
                onClick={() => setMockMode(true)}
                className="shrink-0 px-2.5 py-1 rounded bg-amber-200 hover:bg-amber-300 text-amber-950 font-semibold text-[11px]"
              >
                Attiva simulazione
              </button>
            </div>
          )}
          <TelemetryBanner telemetry={telemetry} />
        </header>

        <main className="flex-1 p-6 max-w-[1400px] w-full mx-auto space-y-6">
          {tab === 'phase1' ? (
            <>
              <div>
                <h1 className="text-xl font-semibold text-slate-900">
                  Fase 1 — Scaffolding & OpenRouter Telemetry
                </h1>
                <p className="text-sm text-slate-500">
                  Smoke test dei due endpoint OpenRouter (<code>POST /api/v1/decisions</code> e{' '}
                  <code>POST /api/v1/chat/completions</code> streaming) con recupero metriche{' '}
                  <code>GET /api/v1/generation</code> e persistenza SQLite.
                </p>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                {/* Smoke Test 1: Decisions */}
                <div className="card p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <GitBranch className="w-4 h-4 text-indigo-600" />
                      <h2 className="text-sm font-semibold text-slate-900">
                        Smoke Test 1 — Decisions API
                      </h2>
                    </div>
                    <code className="text-[10px] font-mono bg-slate-100 px-2 py-0.5 rounded text-slate-600">
                      POST /api/v1/decisions
                    </code>
                  </div>

                  <ModelSelector
                    task="smoke_decisions"
                    label="Modello Decision"
                    value={decModel}
                    adapterType={decAdapter}
                    onChange={(id, ad) => {
                      setDecModel(id);
                      setDecAdapter(ad);
                    }}
                  />

                  <div>
                    <label className="label-sm">Opzioni (choice)</label>
                    <input
                      className="input-field font-mono text-xs"
                      value={decOptionsText}
                      onChange={(e) => setDecOptionsText(e.target.value)}
                    />
                  </div>

                  <div>
                    <label className="label-sm">State Payload (JSON)</label>
                    <textarea
                      className="input-field font-mono text-xs h-36"
                      value={decStateText}
                      onChange={(e) => setDecStateText(e.target.value)}
                    />
                  </div>

                  {decError && (
                    <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
                      {decError}
                    </div>
                  )}

                  <button
                    type="button"
                    onClick={handleRunDecisions}
                    disabled={decRunning}
                    className="btn-primary w-full"
                  >
                    {decRunning ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Play className="w-4 h-4" />
                    )}
                    Esegui Smoke /decisions {mockMode ? '(Simulato)' : '(Live)'}
                  </button>

                  {decResult && (
                    <pre className="bg-slate-900 text-slate-100 rounded-lg p-3 text-[11px] font-mono overflow-x-auto max-h-56">
                      {JSON.stringify(decResult.output, null, 2)}
                    </pre>
                  )}
                </div>

                {/* Smoke Test 2: Chat / VLM Streaming */}
                <div className="card p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <MessageSquare className="w-4 h-4 text-emerald-600" />
                      <h2 className="text-sm font-semibold text-slate-900">
                        Smoke Test 2 — Chat / VLM (TTFT Streaming)
                      </h2>
                    </div>
                    <code className="text-[10px] font-mono bg-slate-100 px-2 py-0.5 rounded text-slate-600">
                      POST /api/v1/chat/completions
                    </code>
                  </div>

                  <ModelSelector
                    task="smoke_chat"
                    label="Modello LLM / VLM"
                    value={chatModel}
                    adapterType={chatAdapter}
                    onChange={(id, ad) => {
                      setChatModel(id);
                      setChatAdapter(ad);
                    }}
                  />

                  <div>
                    <label className="label-sm">Prompt</label>
                    <textarea
                      className="input-field text-xs h-36"
                      value={chatPrompt}
                      onChange={(e) => setChatPrompt(e.target.value)}
                    />
                  </div>

                  <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={chatStream}
                      onChange={(e) => setChatStream(e.target.checked)}
                      className="rounded border-slate-300 text-indigo-600"
                    />
                    Abilita <code>stream: true</code> per misurare il TTFT reale lato client
                  </label>

                  {chatError && (
                    <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
                      {chatError}
                    </div>
                  )}

                  <button
                    type="button"
                    onClick={handleRunChat}
                    disabled={chatRunning}
                    className="btn-primary w-full"
                  >
                    {chatRunning ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Play className="w-4 h-4" />
                    )}
                    Esegui Smoke /chat/completions {mockMode ? '(Simulato)' : '(Live)'}
                  </button>

                  {chatResult && (
                    <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 text-xs text-slate-800 whitespace-pre-wrap max-h-56 overflow-y-auto">
                      {String(chatResult.output.content || '')}
                    </div>
                  )}
                </div>
              </div>

              {/* Run History */}
              <div className="card p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-slate-900">
                    Storico Run Persistite (SQLite)
                  </h2>
                  <span className="text-xs font-mono text-slate-500">{runs.length} record</span>
                </div>

                {runs.length === 0 ? (
                  <p className="text-xs text-slate-400">
                    Nessuna run ancora registrata. Lancia uno dei due smoke test qui sopra.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="text-left text-slate-500 border-b border-slate-200">
                          <th className="py-2 pr-3">Task</th>
                          <th className="py-2 pr-3">Modello</th>
                          <th className="py-2 pr-3">Provider</th>
                          <th className="py-2 pr-3">TTFT</th>
                          <th className="py-2 pr-3">Totale</th>
                          <th className="py-2 pr-3">Tok (R/C)</th>
                          <th className="py-2 pr-3">€/1.000</th>
                          <th className="py-2 pr-3">Gen ID</th>
                          <th className="py-2"></th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 font-mono">
                        {runs.map((r) => (
                          <tr
                            key={r.id}
                            className="hover:bg-slate-50 cursor-pointer"
                            onClick={() => setTelemetry(r.telemetry)}
                          >
                            <td className="py-2 pr-3 font-sans">
                              <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium text-[11px]">
                                {r.task}
                              </span>
                            </td>
                            <td className="py-2 pr-3">{r.model_id}</td>
                            <td className="py-2 pr-3">
                              {r.telemetry.simulated ? (
                                <span className="text-amber-700 font-semibold">simulated</span>
                              ) : (
                                r.telemetry.provider_name || '—'
                              )}
                            </td>
                            <td className="py-2 pr-3">
                              {r.telemetry.ttft_ms != null
                                ? `${r.telemetry.ttft_ms.toFixed(0)} ms`
                                : '—'}
                            </td>
                            <td className="py-2 pr-3">
                              {r.telemetry.total_latency_ms.toFixed(0)} ms
                            </td>
                            <td className="py-2 pr-3">
                              {r.telemetry.tokens_reasoning}/{r.telemetry.tokens_cached}
                            </td>
                            <td className="py-2 pr-3">
                              € {r.telemetry.cost_per_1000_eur.toFixed(3)}
                            </td>
                            <td className="py-2 pr-3 max-w-[140px] truncate">
                              {r.telemetry.generation_id}
                            </td>
                            <td className="py-2 text-right">
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleDeleteRun(r.id);
                                }}
                                className="p-1 text-slate-400 hover:text-rose-600 rounded"
                                title="Elimina run"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="card p-10 text-center space-y-2">
              <Lock className="w-8 h-8 mx-auto text-slate-300" />
              <h2 className="text-base font-semibold text-slate-800">
                Schermata pianificata nelle fasi successive
              </h2>
              <p className="text-sm text-slate-500 max-w-md mx-auto">
                Al momento è implementata e verificata la <strong>Fase 1</strong> (FastAPI + SQLite + OpenRouter adapter +{' '}
                <code>&lt;TelemetryBanner /&gt;</code>). Quando vuoi passiamo alla Fase 2 (PDF + Supervisor + VLM).
              </p>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

function SidebarButton({
  active,
  onClick,
  icon,
  label,
  sub,
  locked = false,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  label: string;
  sub: string;
  locked?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-left transition-colors ${
        active
          ? 'bg-indigo-600 text-white'
          : locked
          ? 'text-slate-500 hover:bg-slate-800/60 hover:text-slate-300'
          : 'text-slate-300 hover:bg-slate-800 hover:text-white'
      }`}
    >
      {icon}
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium leading-tight truncate">{label}</div>
        <div className={`text-[10px] ${active ? 'text-indigo-100' : 'text-slate-400'}`}>
          {sub}
        </div>
      </div>
      {locked && <Lock className="w-3 h-3 opacity-60 shrink-0" />}
    </button>
  );
}
