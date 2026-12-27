import React, { useEffect, useMemo, useState } from 'react';
import { Bot, Cpu, Play, ShieldAlert } from 'lucide-react';
import { AIResultRenderer } from './AIResultRenderer';
import {
  fetchAIAlgorithms,
  fetchModelStatus,
  runBayesianNetwork,
  runCaseBasedReasoning,
  runConstraintSatisfaction,
  runForwardChaining,
  runGeneticAlgorithm,
  runKMeans,
  runRandomForest,
  runXGBoost,
} from '../services/api';
import type { AIAlgorithmResponse, MapSourceItem } from '../types/map';
import { AI_PLAIN_DESCRIPTIONS } from '../utils/analyticsHelpers';

interface AIExplorerPageProps {
  allSources: MapSourceItem[];
  initialSourceId?: string | null;
}

export const AIExplorerPage: React.FC<AIExplorerPageProps> = ({ allSources, initialSourceId }) => {
  const [algorithms, setAlgorithms] = useState<Array<{ id: string; name: string; group: string; status: string }>>([]);
  const [explainabilityNote, setExplainabilityNote] = useState<string>(
    'SHAP (used for Random Forest & XGBoost; not counted as a 9th algorithm)'
  );
  const [modelStatus, setModelStatus] = useState<Record<string, any> | null>(null);

  const [selectedSourceId, setSelectedSourceId] = useState<string>(
    initialSourceId || (allSources[0]?.source_id ?? '')
  );
  const [districtFilter, setDistrictFilter] = useState<string>('');
  const [cspScale, setCspScale] = useState<'community' | 'household'>('community');
  const [useCustomGATables, setUseCustomGATables] = useState<boolean>(false);

  const [activeAlgo, setActiveAlgo] = useState<string>('forward_chaining');
  const [running, setRunning] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AIAlgorithmResponse | null>(null);

  useEffect(() => {
    fetchAIAlgorithms()
      .then((res) => {
        setAlgorithms(res.algorithms);
        setExplainabilityNote(res.explainability_tool);
      })
      .catch(() => {});
    fetchModelStatus().then(setModelStatus).catch(() => {});
  }, []);

  useEffect(() => {
    if (initialSourceId) {
      setSelectedSourceId(initialSourceId);
    } else if (!selectedSourceId && allSources.length > 0) {
      setSelectedSourceId(allSources[0].source_id);
    }
  }, [initialSourceId, allSources, selectedSourceId]);

  useEffect(() => {
    setResult(null);
    setError(null);
  }, [selectedSourceId]);

  const districts = useMemo(
    () => Array.from(new Set(allSources.map((s) => s.district))).sort(),
    [allSources]
  );

  const selectedSource = useMemo(
    () => allSources.find((s) => s.source_id === selectedSourceId) ?? null,
    [allSources, selectedSourceId]
  );

  const filteredSources = useMemo(() => {
    if (!districtFilter) return allSources.slice(0, 200);
    return allSources.filter((s) => s.district === districtFilter);
  }, [allSources, districtFilter]);

  const executeAlgorithm = async (algoId: string) => {
    setActiveAlgo(algoId);
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      let res: AIAlgorithmResponse;
      switch (algoId) {
        case 'forward_chaining':
          res = await runForwardChaining(selectedSourceId);
          break;
        case 'bayesian_network':
          res = await runBayesianNetwork(selectedSourceId);
          break;
        case 'case_based_reasoning':
          res = await runCaseBasedReasoning(selectedSourceId, 5, true);
          break;
        case 'constraint_satisfaction':
          res = await runConstraintSatisfaction(selectedSourceId, cspScale);
          break;
        case 'genetic_algorithm':
          res = useCustomGATables
            ? await runGeneticAlgorithm(
                selectedSourceId,
                { Filtration: 10.0, RO: 50.0, Disinfection: 15.0 },
                { Filtration: 0.6, RO: 0.95, Disinfection: 0.9 }
              )
            : await runGeneticAlgorithm(selectedSourceId);
          break;
        case 'random_forest':
          res = await runRandomForest('water_type', true, selectedSourceId);
          break;
        case 'k_means':
          res = await runKMeans('Groundwater', 2, 4, selectedSourceId);
          break;
        case 'xgboost':
          res = await runXGBoost('chloride_high', true, selectedSourceId);
          break;
        default:
          throw new Error(`Unknown algorithm ${algoId}`);
      }
      setResult(res);
    } catch {
      setError(`Failed to execute ${algoId}. Ensure a valid water source is selected and the backend is running.`);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900">
              <Cpu className="h-5 w-5 text-blue-600" />
              Eight Selected AI Techniques Explorer
            </h2>
            <p className="text-xs text-slate-500">
              Execute and inspect all 8 project AI algorithms. {explainabilityNote}.
            </p>
          </div>
          <span className="rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800">
            8 / 8 Selected Algorithms
          </span>
        </div>

        {/* Source & Options Bar */}
        <div className="mt-4 grid grid-cols-1 gap-3 border-t border-slate-100 pt-4 sm:grid-cols-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">District Filter</label>
            <select
              value={districtFilter}
              onChange={(e) => setDistrictFilter(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All Represented Districts</option>
              {districts.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-slate-700">Target Water Source (for Algorithms 1–5)</label>
            <select
              value={selectedSourceId}
              onChange={(e) => setSelectedSourceId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              {filteredSources.map((s) => (
                <option key={s.source_id} value={s.source_id}>
                  {s.station} ({s.district} &bull; {s.water_type})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">CSP Treatment Scale</label>
            <select
              value={cspScale}
              onChange={(e) => setCspScale(e.target.value as 'community' | 'household')}
              className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="community">Community Scale</option>
              <option value="household">Household Scale</option>
            </select>
          </div>
        </div>
      </div>

      {/* AI & Machine Learning Insights Overview (Moved from Analytics) */}
      {algorithms.length > 0 && (
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <Bot className="h-5 w-5 text-blue-600" />
              AI &amp; Machine Learning Insights (8 Selected Techniques)
            </h3>
            <p className="text-xs text-slate-500">
              Plain-language overview of how each of the 8 selected techniques works in AquaSense AI. SHAP is used as an explainability tool (not a 9th algorithm) and is currently unavailable on this Windows host due to Application Control.
            </p>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {algorithms.map((algo) => {
              const desc = AI_PLAIN_DESCRIPTIONS[algo.id] ?? {
                whatItDoes: algo.group,
                howUsed: 'Integrated into AquaSense AI.',
              };
              const needsInputs = algo.id === 'genetic_algorithm' || algo.status !== 'operational';
              return (
                <div key={algo.id} className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-900">{algo.name}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        needsInputs ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'
                      }`}
                    >
                      {algo.id === 'genetic_algorithm' ? 'Needs cost inputs' : 'Operational'}
                    </span>
                  </div>
                  <p className="mt-2 text-slate-700">{desc.whatItDoes}</p>
                  <p className="mt-1.5 text-[11px] text-slate-500">{desc.howUsed}</p>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* 8 Algorithm Cards */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {algorithms.map((algo, idx) => {
          const isSelected = activeAlgo === algo.id;
          return (
            <div
              key={algo.id}
              className={`flex flex-col justify-between rounded-xl border p-4 shadow-sm transition ${
                isSelected ? 'border-blue-500 bg-blue-50/40' : 'border-slate-200 bg-white'
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    #{idx + 1} &bull; {algo.group}
                  </span>
                </div>
                <h3 className="mt-1 text-sm font-bold text-slate-900">{algo.name}</h3>
                <p className="mt-1 text-[11px] text-slate-500">Status: {algo.status.replace(/_/g, ' ')}</p>
                {algo.id === 'genetic_algorithm' && (
                  <label className="mt-2 flex items-center gap-1.5 text-[11px] text-slate-600">
                    <input
                      type="checkbox"
                      checked={useCustomGATables}
                      onChange={(e) => setUseCustomGATables(e.target.checked)}
                    />
                    Supply demo cost/efficiency tables
                  </label>
                )}
              </div>
              <button
                type="button"
                onClick={() => executeAlgorithm(algo.id)}
                disabled={running}
                className="mt-3 inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5" />
                {running && isSelected ? 'Running...' : `Run ${algo.name}`}
              </button>
            </div>
          );
        })}
      </div>

      {/* Results Panel */}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-700">{error}</div>
      )}

      {result && (
        <AIResultRenderer
          algoId={activeAlgo}
          result={result}
          selectedSource={selectedSource}
        />
      )}

      {/* Model Registry & Freshness */}
      {modelStatus?.model_registry && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-2 flex items-center gap-1.5 text-sm font-semibold text-slate-900">
            <ShieldAlert className="h-4 w-4 text-blue-600" />
            ML Model Registry &amp; Synchronization State
          </h3>
          <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
            {(modelStatus.model_registry as Array<Record<string, any>>).map((m) => (
              <div key={m.model_id} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <div className="font-semibold text-slate-900">{m.model_id}</div>
                <div className="mt-1 text-slate-600">
                  Version: {m.model_version} &bull; Eval: {m.evaluation_status} &bull; Deploy: {m.deployment_status}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
};
