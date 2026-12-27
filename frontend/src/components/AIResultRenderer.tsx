import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Cpu,
  HelpCircle,
  Info,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { AIAlgorithmResponse, MapSourceItem } from '../types/map';

interface AIResultRendererProps {
  algoId: string;
  result: AIAlgorithmResponse;
  selectedSource: MapSourceItem | null;
  datasetVersion?: number;
}

function getStatusTone(status: string): { badge: string; border: string; bg: string } {
  const s = status.toLowerCase();
  if (s.includes('meets') || s === 'completed') {
    return {
      badge: 'border-emerald-200 bg-emerald-50 text-emerald-800',
      border: 'border-emerald-200',
      bg: 'bg-emerald-50/40',
    };
  }
  if (s.includes('exceeds')) {
    return {
      badge: 'border-red-200 bg-red-50 text-red-800',
      border: 'border-red-200',
      bg: 'bg-red-50/40',
    };
  }
  if (s.includes('unavailable') || s.includes('limited') || s.includes('needs')) {
    return {
      badge: 'border-amber-200 bg-amber-50 text-amber-800',
      border: 'border-amber-200',
      bg: 'bg-amber-50/40',
    };
  }
  return {
    badge: 'border-slate-200 bg-slate-100 text-slate-700',
    border: 'border-slate-200',
    bg: 'bg-slate-50',
  };
}

function formatNum(v: unknown, decimals: number = 3): string {
  if (v === null || v === undefined || v === '') return 'Missing';
  if (typeof v === 'number') {
    if (!Number.isFinite(v)) return 'Missing';
    return Number.isInteger(v) ? String(v) : Number(v.toFixed(decimals)).toString();
  }
  return String(v);
}

export const AIResultRenderer: React.FC<AIResultRendererProps> = ({
  algoId,
  result,
  selectedSource,
  datasetVersion,
}) => {
  const res = (result.result ?? {}) as Record<string, any>;
  const tone = getStatusTone(result.status);

  const sourceName = selectedSource?.station ?? result.source_id ?? 'Dataset-wide Model';
  const sourceDistrict = selectedSource?.district ?? 'All Represented Districts';
  const sourceWaterType = selectedSource?.water_type ?? '—';

  const renderForwardChaining = () => {
    const categories = (res.categories ?? {}) as Record<string, any>;
    const catOrder = [
      'drinking_water',
      'domestic_non_drinking',
      'agricultural_irrigation',
      'aquatic_life',
    ];
    const catEntries = catOrder
      .map((k) => categories[k])
      .filter(Boolean);

    const exceededSummary = catEntries
      .filter((c) => c.assessment_status === 'Exceeds configured criteria')
      .map((c) => `${c.category_label}: ${(c.exceeded_parameters ?? []).join(', ')}`);

    return (
      <div className="space-y-5">
        {/* B. Key Findings: 4 Independent Water-Use Category Cards */}
        <div>
          <h4 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">
            Key Findings — Four Independent Water-Use Assessments
          </h4>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {catEntries.map((cat) => {
              const catTone = getStatusTone(cat.assessment_status);
              const evals: Array<Record<string, any>> = cat.parameter_evaluations ?? [];
              const passedCount = evals.filter((e) => e.status === 'Meets configured criteria').length;
              const exceededCount = (cat.exceeded_parameters ?? []).length;
              return (
                <div
                  key={cat.category}
                  className={`rounded-xl border ${catTone.border} ${catTone.bg} p-4 text-xs`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-bold text-slate-900">{cat.category_label}</span>
                    <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${catTone.badge}`}>
                      {cat.assessment_status}
                    </span>
                  </div>
                  <div className="mt-3 grid grid-cols-5 gap-2 rounded-lg border border-slate-200/80 bg-white p-2 text-center">
                    <div>
                      <div className="text-[10px] text-slate-500">Assessed</div>
                      <div className="font-mono font-bold text-slate-900">{cat.parameters_assessed ?? 0}</div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500">Passed</div>
                      <div className="font-mono font-bold text-emerald-700">{passedCount}</div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500">Exceeded</div>
                      <div className="font-mono font-bold text-red-700">{exceededCount}</div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500">Missing</div>
                      <div className="font-mono font-bold text-amber-700">{cat.missing_measurements ?? 0}</div>
                    </div>
                    <div>
                      <div className="text-[10px] text-slate-500">Coverage</div>
                      <div className="font-mono font-bold text-slate-900">{cat.coverage_pct ?? 0}%</div>
                    </div>
                  </div>
                  {exceededCount > 0 ? (
                    <p className="mt-2 text-red-800">
                      Exceeded parameters: <strong>{(cat.exceeded_parameters as string[]).join(', ')}</strong>. Treatment and verification are required before this use.
                    </p>
                  ) : cat.assessment_status === 'Criteria not configured' ? (
                    <p className="mt-2 text-slate-600">
                      No universal numerical threshold is configured for this category in the supplied reference standards.
                    </p>
                  ) : cat.assessment_status === 'Insufficient data' ? (
                    <p className="mt-2 text-slate-700">
                      Too few relevant parameters were measured to classify suitability. Missing values are never treated as passing.
                    </p>
                  ) : (
                    <p className="mt-2 text-emerald-800">
                      All {passedCount} assessed parameters meet currently configured criteria (not a certification of full potability).
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* C. Detailed Results: Parameter-Level Evidence Tables */}
        <div className="space-y-3">
          <h4 className="text-xs font-bold uppercase tracking-wide text-slate-500">
            Detailed Parameter-Level Evidence
          </h4>
          {catEntries.map((cat) => {
            const evals: Array<Record<string, any>> = cat.parameter_evaluations ?? [];
            if (evals.length === 0) return null;
            return (
              <details key={cat.category} open={cat.category === 'drinking_water'} className="rounded-lg border border-slate-200 p-3">
                <summary className="flex cursor-pointer items-center justify-between text-xs font-semibold text-slate-800">
                  <span>{cat.category_label} — {evals.length} Applicable Parameters</span>
                  <ChevronDown className="h-4 w-4 text-slate-500" />
                </summary>
                <div className="mt-2 max-h-72 overflow-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="sticky top-0 bg-slate-50 text-left text-slate-600">
                      <tr>
                        <th className="px-2.5 py-1.5">Parameter</th>
                        <th className="px-2.5 py-1.5 text-right">Measured Value</th>
                        <th className="px-2.5 py-1.5">Applicable Limit</th>
                        <th className="px-2.5 py-1.5">Result</th>
                        <th className="px-2.5 py-1.5">Explanation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {evals.map((ev, idx) => {
                        const isEx = ev.status === 'Exceeds configured criteria';
                        const isPass = ev.status === 'Meets configured criteria';
                        return (
                          <tr key={idx} className={isEx ? 'bg-red-50/40' : ''}>
                            <td className="px-2.5 py-1.5 font-medium text-slate-800">{ev.parameter_column}</td>
                            <td className="px-2.5 py-1.5 text-right font-mono">
                              {ev.measured_value !== null && ev.measured_value !== undefined
                                ? `${formatNum(ev.measured_value)} ${ev.unit ?? ''}`
                                : 'Missing'}
                            </td>
                            <td className="px-2.5 py-1.5 text-slate-600">{ev.criterion_applied ?? 'Not configured'}</td>
                            <td className="px-2.5 py-1.5">
                              <span
                                className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                                  isEx
                                    ? 'bg-red-100 text-red-800'
                                    : isPass
                                    ? 'bg-emerald-100 text-emerald-800'
                                    : 'bg-slate-100 text-slate-600'
                                }`}
                              >
                                {isEx ? 'Exceeds' : isPass ? 'Pass' : ev.status}
                              </span>
                            </td>
                            <td className="px-2.5 py-1.5 text-slate-600">{ev.reason ?? '—'}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </details>
            );
          })}
        </div>

        {/* D. What Does This Mean? */}
        <div className="rounded-xl border border-blue-200 bg-blue-50/60 p-4 text-xs text-blue-950">
          <div className="flex items-center gap-1.5 font-bold">
            <HelpCircle className="h-4 w-4 text-blue-600" />
            What Does This Mean?
          </div>
          <p className="mt-1.5">
            {exceededSummary.length > 0
              ? `For ${sourceName}, the automated rule check found exceedances in: ${exceededSummary.join('; ')}. Water showing exceedances requires appropriate treatment and laboratory verification before use.`
              : `For ${sourceName}, no configured parameter exceedances were detected in the available measurements. However, missing measurements are not treated as safe, and automated screening does not replace certified laboratory testing.`}
          </p>
        </div>
      </div>
    );
  };

  const renderBayesianNetwork = () => {
    const observed = (res.observed_evidence ?? {}) as Record<string, string>;
    const posteriors = (res.inferred_posterior_probabilities ?? {}) as Record<string, Record<string, number>>;
    const chartData: Array<{ state: string; probabilityPct: number }> = [];
    Object.entries(posteriors).forEach(([node, dist]) => {
      Object.entries(dist).forEach(([st, prob]) => {
        chartData.push({
          state: `${node.replace('_State', '')}: ${st}`,
          probabilityPct: Number((prob * 100).toFixed(1)),
        });
      });
    });

    return (
      <div className="space-y-4 text-xs">
        <div>
          <h4 className="mb-2 font-bold uppercase tracking-wide text-slate-500">Observed Evidence From Source</h4>
          <div className="flex flex-wrap gap-2">
            {Object.entries(observed).map(([k, v]) => (
              <span key={k} className="rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1 font-medium text-blue-900">
                {k.replace('_State', '')}: <strong>{v}</strong>
              </span>
            ))}
          </div>
        </div>

        {chartData.length > 0 && (
          <div>
            <h4 className="mb-2 font-bold uppercase tracking-wide text-slate-500">
              Estimated Probabilities for Modeled Water-Quality States
            </h4>
            <div className="h-64 w-full rounded-lg border border-slate-200 p-3">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} layout="vertical" margin={{ left: 20, right: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 10 }} />
                  <YAxis type="category" dataKey="state" width={140} tick={{ fontSize: 10 }} />
                  <Tooltip formatter={(val: unknown) => `${val}%`} />
                  <Bar dataKey="probabilityPct" name="Probability %" fill="#2563eb" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(posteriors).map(([node, dist]) => {
            const top = Object.entries(dist).sort((a, b) => b[1] - a[1])[0];
            return (
              <div key={node} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                <div className="font-semibold text-slate-900">{node.replace('_State', ' Condition')}</div>
                {top && (
                  <p className="mt-1 text-slate-700">
                    Based on the observed measurements and relationships learned by the Bayesian Network, the estimated probability of <strong>{top[0]}</strong> is <strong>{(top[1] * 100).toFixed(1)}%</strong>.
                  </p>
                )}
              </div>
            );
          })}
        </div>

        <p className="text-slate-600">
          Learned from {res.complete_case_rows_used_for_cpt ?? '—'} complete-case observations using {res.inference_backend ?? 'Bayesian inference'}. Probabilities estimate statistical likelihood—not regulatory compliance or drinking-water safety.
        </p>
      </div>
    );
  };

  const renderCaseBasedReasoning = () => {
    const cases = (res.similar_cases ?? []) as Array<Record<string, any>>;
    return (
      <div className="space-y-4 text-xs">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Comparable Cases Found</div>
            <div className="mt-1 font-mono text-lg font-bold text-blue-700">{cases.length}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Excluded (Insufficient Overlap)</div>
            <div className="mt-1 font-mono text-lg font-bold text-slate-700">{res.excluded_incomparable_count ?? 0}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Selected Water Type</div>
            <div className="mt-1 font-semibold text-slate-900">{sourceWaterType}</div>
          </div>
        </div>

        {cases.length === 0 ? (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-amber-900">
            No sufficiently comparable monitoring stations were found with enough shared measured parameters. Similarity cannot be reliably computed when too few parameters overlap.
          </div>
        ) : (
          <div className="space-y-3">
            {cases.map((c, idx) => (
              <div key={idx} className="rounded-lg border border-slate-200 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-bold text-slate-900">#{idx + 1} {c.station}</span>{' '}
                    <span className="text-slate-500">({c.district} &bull; {c.water_type})</span>
                  </div>
                  <span className="rounded-full bg-blue-100 px-2.5 py-0.5 font-mono font-semibold text-blue-800">
                    Similarity: {c.similarity_score !== undefined ? `${(Number(c.similarity_score) * 100).toFixed(1)}%` : '—'}
                  </span>
                </div>
                {Array.isArray(c.parameter_comparisons) && c.parameter_comparisons.length > 0 && (
                  <div className="mt-2 overflow-x-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-xs">
                      <thead className="bg-slate-50 text-left text-slate-600">
                        <tr>
                          <th className="px-2 py-1">Parameter</th>
                          <th className="px-2 py-1 text-right">Selected Source</th>
                          <th className="px-2 py-1 text-right">Comparable Source</th>
                          <th className="px-2 py-1 text-right">Difference</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {c.parameter_comparisons.map((pc: any, j: number) => (
                          <tr key={j}>
                            <td className="px-2 py-1 font-medium">{pc.parameter}</td>
                            <td className="px-2 py-1 text-right font-mono">{formatNum(pc.selected_value)}</td>
                            <td className="px-2 py-1 text-right font-mono">{formatNum(pc.case_value)}</td>
                            <td className="px-2 py-1 text-right font-mono">{formatNum(pc.difference)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        <p className="text-slate-600">
          These monitoring stations have similar measured water characteristics. Their results can help us understand how the selected source compares with other monitored locations. Similarity does not prove the water is safe or unsafe, and sampling dates are unavailable.
        </p>
      </div>
    );
  };

  const renderConstraintSatisfaction = () => {
    const feasible = (res.feasible_treatment_options ?? []) as Array<Record<string, any>>;
    const excluded = (res.excluded_options ?? []) as Array<Record<string, any>>;
    return (
      <div className="space-y-4 text-xs">
        <div className="flex flex-wrap gap-3">
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
            Treatment Scale: <strong className="capitalize">{res.scale ?? 'community'}</strong>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
            Identified Exceedances: <strong>{(res.exceeded_parameters ?? []).join(', ') || 'None'}</strong>
          </div>
        </div>

        {feasible.length === 0 ? (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-emerald-900">
            No configured parameter exceedances require active contaminant-removal treatment for this source.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {feasible.map((opt, i) => (
              <div key={i} className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-slate-900">Identified Issue: {opt.parameter}</span>
                  <span className="rounded bg-blue-100 px-2 py-0.5 text-[10px] font-semibold text-blue-800">
                    Compatible Option
                  </span>
                </div>
                <p><strong>Possible treatment approach:</strong> {opt.purification_methods}</p>
                <p><strong>Substances / Media:</strong> {opt.purification_substances}</p>
                <p className="text-slate-600"><strong>Conditions:</strong> {opt.treatment_conditions}</p>
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900">
                  <strong>Important:</strong> Exact dosage and contact time have not been established in the supplied knowledge dataset. Professional process design and verification are required.
                </div>
              </div>
            ))}
          </div>
        )}

        {excluded.length > 0 && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-900">
            <div className="font-semibold">Unavailable / Incompatible Options</div>
            <ul className="mt-1 list-disc pl-4">
              {excluded.map((ex, i) => (
                <li key={i}><strong>{ex.parameter}:</strong> {ex.reason}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    );
  };

  const renderGeneticAlgorithm = () => {
    const executed = Boolean(res.optimization_executed);
    const stages = (res.selected_stages ?? []) as string[];
    if (!executed) {
      return (
        <div className="space-y-3 text-xs">
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-950">
            <div className="flex items-center gap-2 font-bold">
              <ShieldAlert className="h-4 w-4 text-amber-700" />
              Treatment optimization is currently unavailable because validated treatment cost and removal-efficiency data have not been provided.
            </div>
            <p className="mt-1 text-amber-800">
              Candidate contaminants identified for optimization: {(res.candidate_parameters_from_csp ?? []).join(', ') || 'None'}. AquaSense AI will not manufacture synthetic costs or removal efficiencies.
            </p>
          </div>
        </div>
      );
    }

    return (
      <div className="space-y-4 text-xs">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Selected Stages</div>
            <div className="mt-1 font-bold text-slate-900">{stages.length}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Best Fitness Score</div>
            <div className="mt-1 font-mono font-bold text-emerald-700">{formatNum(res.best_fitness)}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Generations / Population</div>
            <div className="mt-1 font-mono font-bold text-slate-900">
              {res.generations} / {res.population_size}
            </div>
          </div>
        </div>

        {/* Visual Treatment Sequence Flow */}
        <div className="rounded-lg border border-emerald-200 bg-emerald-50/40 p-4">
          <div className="mb-2 font-bold text-slate-800">Proposed Treatment Sequence</div>
          <div className="flex flex-wrap items-center gap-2">
            {stages.map((st, idx) => (
              <React.Fragment key={st}>
                <span className="rounded-lg border border-emerald-300 bg-white px-3 py-1.5 font-semibold text-emerald-900 shadow-sm">
                  Stage {idx + 1}: {st}
                </span>
                {idx < stages.length - 1 && <ArrowRight className="h-4 w-4 text-emerald-600" />}
              </React.Fragment>
            ))}
          </div>
        </div>
      </div>
    );
  };

  const renderRandomForest = () => {
    const testMetrics = (res.test_metrics ?? {}) as Record<string, unknown>;
    const imp = (res.feature_importance_gini ?? {}) as Record<string, number>;
    const pred = (res.source_prediction ?? null) as Record<string, any> | null;
    const predProbs = (pred?.prediction_probabilities ?? {}) as Record<string, number>;
    const impData = Object.entries(imp)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 8)
      .map(([feature, importance]) => ({
        feature: feature.split('(')[0].trim(),
        importance: Number((importance * 100).toFixed(1)),
      }));

    return (
      <div className="space-y-4 text-xs">
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-900">
          <strong>Experimental Water-Type Classifier:</strong> This model predicts whether water chemistry resembles Groundwater or Surface water. It is <strong>not</strong> a drinking-water safety predictor.
        </div>

        {pred && (
          <div className="rounded-xl border border-teal-200 bg-teal-50/50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-bold text-slate-900">
                Prediction for Selected Source: {pred.station ?? sourceName}
              </div>
              <span className="rounded-full border border-teal-200 bg-white px-2.5 py-0.5 font-semibold text-teal-800">
                Features Measured: {pred.available_features_count ?? 0} / {pred.total_features_count ?? 0}
              </span>
            </div>
            {pred.insufficient_features ? (
              <p className="mt-2 text-amber-800">
                Too few model features are measured on this source to produce a reliable source-level prediction.
              </p>
            ) : (
              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="rounded-lg border border-teal-200 bg-white p-3">
                  <div className="text-slate-500">Predicted Water Type</div>
                  <div className="mt-1 text-sm font-bold text-teal-700">{pred.predicted_class ?? '—'}</div>
                </div>
                <div className="rounded-lg border border-teal-200 bg-white p-3">
                  <div className="text-slate-500">Actual Recorded Type</div>
                  <div className="mt-1 text-sm font-bold text-slate-900">{pred.actual_water_type ?? sourceWaterType}</div>
                </div>
                <div className="rounded-lg border border-teal-200 bg-white p-3">
                  <div className="text-slate-500">Class Probabilities</div>
                  <div className="mt-1 space-y-0.5 font-mono text-[11px] text-slate-800">
                    {Object.entries(predProbs).map(([cls, prob]) => (
                      <div key={cls}>
                        {cls}: {(Number(prob) * 100).toFixed(1)}%
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Recorded Water Type</div>
            <div className="mt-1 font-bold text-slate-900">{sourceWaterType}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Test Accuracy</div>
            <div className="mt-1 font-mono font-bold text-blue-700">
              {testMetrics.accuracy !== undefined ? `${(Number(testMetrics.accuracy) * 100).toFixed(1)}%` : '—'}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Macro F1</div>
            <div className="mt-1 font-mono font-bold text-slate-900">{formatNum(testMetrics.f1_macro)}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">SHAP Explainability</div>
            <div className="mt-1 font-semibold text-slate-700">{String(res.shap_status ?? 'Unavailable')}</div>
          </div>
        </div>
        {impData.length > 0 && (
          <div className="h-56 w-full rounded-lg border border-slate-200 p-3">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={impData} layout="vertical" margin={{ left: 20, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" unit="%" tick={{ fontSize: 10 }} />
                <YAxis type="category" dataKey="feature" width={130} tick={{ fontSize: 10 }} />
                <Tooltip formatter={(val: unknown) => `${val}%`} />
                <Bar dataKey="importance" name="Importance %" fill="#0d9488" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    );
  };

  const renderKMeans = () => {
    const kEval = (res.k_evaluation ?? []) as Array<Record<string, any>>;
    const profiles = (res.cluster_profiles ?? []) as Array<Record<string, any>>;
    const assignment = (res.source_cluster_assignment ?? null) as Record<string, any> | null;
    const comparisons = (assignment?.parameter_comparisons ?? []) as Array<Record<string, any>>;
    const similarInCluster = (assignment?.similar_sources_in_cluster ?? []) as Array<Record<string, any>>;
    const chartData = profiles.map((p) => ({
      cluster: `Cluster ${p.cluster_id ?? p.cluster}`,
      count: p.count ?? p.size ?? 0,
    }));

    return (
      <div className="space-y-4 text-xs">
        <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-blue-950">
          K-Means groups monitoring observations with similar measured water characteristics. The cluster indicates chemical similarity, <strong>not drinking-water safety</strong>. Any extreme Sulphate-driven singleton cluster reflects a statistical outlier in the dataset, not an automated pollution label.
        </div>

        {assignment && (
          <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-bold text-slate-900">
                Cluster Assignment for {assignment.station ?? sourceName}
              </div>
              {assignment.assignment_status !== 'insufficient_data' &&
                !assignment.insufficient_data &&
                assignment.assigned_cluster_id !== undefined && (
                  <span className="rounded-full border border-indigo-300 bg-white px-2.5 py-0.5 font-semibold text-indigo-800">
                    Cluster {assignment.assigned_cluster_id} ({assignment.cluster_size ?? 0} observations)
                  </span>
                )}
            </div>

            {assignment.assignment_status === 'insufficient_data' || assignment.insufficient_data ? (
              <p className="text-amber-800">
                {assignment.message ??
                  assignment.reason ??
                  'Insufficient overlapping clustering features measured for this water source.'}
              </p>
            ) : (
              <>
                {comparisons.length > 0 && (
                  <div className="overflow-x-auto rounded-lg border border-indigo-200 bg-white">
                    <table className="min-w-full divide-y divide-slate-200 text-xs">
                      <thead className="bg-slate-50 text-left text-slate-600">
                        <tr>
                          <th className="px-3 py-1.5">Parameter</th>
                          <th className="px-3 py-1.5 text-right">Selected Source</th>
                          <th className="px-3 py-1.5 text-right">Cluster Median</th>
                          <th className="px-3 py-1.5">Comparison</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {comparisons.slice(0, 8).map((c) => (
                          <tr key={c.parameter}>
                            <td className="px-3 py-1.5 font-medium text-slate-900">{c.parameter}</td>
                            <td className="px-3 py-1.5 text-right font-mono">{formatNum(c.source_value)}</td>
                            <td className="px-3 py-1.5 text-right font-mono">{formatNum(c.cluster_median)}</td>
                            <td className="px-3 py-1.5 text-slate-700">{c.comparison ?? c.status}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {similarInCluster.length > 0 && (
                  <div>
                    <div className="mb-1.5 font-semibold text-slate-700">Representative Sources in Same Cluster</div>
                    <div className="flex flex-wrap gap-2">
                      {similarInCluster.map((s) => (
                        <span
                          key={s.source_id}
                          className="rounded-lg border border-indigo-200 bg-white px-2.5 py-1 text-[11px] text-slate-800"
                        >
                          <strong>{s.station}</strong> ({s.district})
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        )}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Selected Clusters (k)</div>
            <div className="mt-1 font-mono text-lg font-bold text-blue-700">{res.selected_k ?? '—'}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Complete-Case Rows</div>
            <div className="mt-1 font-mono text-lg font-bold text-slate-900">{res.complete_case_rows ?? '—'}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Water Type Filter</div>
            <div className="mt-1 font-semibold text-slate-900">{res.water_type_filter ?? 'Groundwater'}</div>
          </div>
        </div>
        {chartData.length > 0 && (
          <div className="h-52 w-full rounded-lg border border-slate-200 p-3">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="cluster" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="count" name="Observations" fill="#2563eb" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
        {kEval.length > 0 && (
          <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-left text-slate-600">
                <tr>
                  <th className="px-3 py-1.5">k</th>
                  <th className="px-3 py-1.5 text-right">Silhouette Score</th>
                  <th className="px-3 py-1.5 text-right">Davies-Bouldin Index</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {kEval.map((row) => (
                  <tr key={row.k}>
                    <td className="px-3 py-1.5 font-mono font-bold">{row.k}</td>
                    <td className="px-3 py-1.5 text-right font-mono">{formatNum(row.silhouette_score, 4)}</td>
                    <td className="px-3 py-1.5 text-right font-mono">{formatNum(row.davies_bouldin_index, 4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    );
  };

  const renderXGBoost = () => {
    const testMetrics = (res.test_metrics ?? {}) as Record<string, unknown>;
    const imp = (res.feature_importance_gain ?? {}) as Record<string, number>;
    const pred = (res.source_prediction ?? null) as Record<string, any> | null;
    const predProbs = (pred?.prediction_probabilities ?? {}) as Record<string, number>;
    const impData = Object.entries(imp)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 8)
      .map(([feature, importance]) => ({
        feature: feature.split('(')[0].trim(),
        importance: Number((importance * 100).toFixed(1)),
      }));
    const targetName = String(res.target ?? 'chloride_high');

    return (
      <div className="space-y-4 text-xs">
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-900">
          <strong>Experimental Chemical Target Classifier ({targetName}):</strong> Predicts a specific chemical/source target (elevated Chloride &gt; 250 mg/L or water type)—this is <strong>not</strong> an overall water-safety assessment.
        </div>

        {pred && (
          <div className="rounded-xl border border-purple-200 bg-purple-50/40 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-bold text-slate-900">
                Target Prediction for Selected Source: {pred.station ?? sourceName}
              </div>
              <span className="rounded-full border border-purple-200 bg-white px-2.5 py-0.5 font-semibold text-purple-800">
                Features Measured: {pred.available_features_count ?? 0} / {pred.total_features_count ?? 0}
              </span>
            </div>
            {pred.insufficient_features ? (
              <p className="mt-2 text-amber-800">
                Too few model features are measured on this source to compute a reliable target prediction.
              </p>
            ) : (
              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="rounded-lg border border-purple-200 bg-white p-3">
                  <div className="text-slate-500">Predicted Outcome</div>
                  <div className="mt-1 text-sm font-bold text-purple-700">
                    {pred.predicted_class ?? '—'}
                  </div>
                </div>
                <div className="rounded-lg border border-purple-200 bg-white p-3">
                  <div className="text-slate-500">
                    {targetName === 'chloride_high' ? 'Actual Measured Chloride' : 'Actual Recorded Water Type'}
                  </div>
                  <div className="mt-1 text-sm font-bold text-slate-900">
                    {targetName === 'chloride_high'
                      ? pred.actual_measured_chloride !== null && pred.actual_measured_chloride !== undefined
                        ? `${formatNum(pred.actual_measured_chloride)} mg/L`
                        : 'Not measured'
                      : pred.water_type ?? sourceWaterType}
                  </div>
                </div>
                <div className="rounded-lg border border-purple-200 bg-white p-3">
                  <div className="text-slate-500">Prediction Probabilities</div>
                  <div className="mt-1 space-y-0.5 font-mono text-[11px] text-slate-800">
                    {Object.entries(predProbs).map(([cls, prob]) => (
                      <div key={cls}>
                        {cls}: {(Number(prob) * 100).toFixed(1)}%
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Target Modeled</div>
            <div className="mt-1 font-bold text-slate-900">{targetName}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Test Accuracy</div>
            <div className="mt-1 font-mono font-bold text-blue-700">
              {testMetrics.accuracy !== undefined ? `${(Number(testMetrics.accuracy) * 100).toFixed(1)}%` : '—'}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Macro F1</div>
            <div className="mt-1 font-mono font-bold text-slate-900">{formatNum(testMetrics.f1_macro)}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">SHAP Explainability</div>
            <div className="mt-1 font-semibold text-slate-700">{String(res.shap_status ?? 'Unavailable')}</div>
          </div>
        </div>
        {impData.length > 0 && (
          <div className="h-56 w-full rounded-lg border border-slate-200 p-3">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={impData} layout="vertical" margin={{ left: 20, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" unit="%" tick={{ fontSize: 10 }} />
                <YAxis type="category" dataKey="feature" width={130} tick={{ fontSize: 10 }} />
                <Tooltip formatter={(val: unknown) => `${val}%`} />
                <Bar dataKey="importance" name="Gain %" fill="#7c3aed" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    );
  };

  return (
    <section className="space-y-5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      {/* A. Result Summary Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
            <Cpu className="h-4 w-4 text-blue-600" />
            {result.algorithm} Output
          </h3>
          <p className="mt-0.5 text-xs text-slate-600">
            Source: <strong>{sourceName}</strong> &bull; District: <strong>{sourceDistrict}</strong> &bull; Water Type:{' '}
            <strong>{sourceWaterType}</strong> &bull; Dataset v{datasetVersion ?? 1} &bull; Model {result.model_version}
          </p>
        </div>
        <span className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 text-xs font-semibold ${tone.badge}`}>
          {result.status === 'completed' ? (
            <CheckCircle2 className="h-3.5 w-3.5" />
          ) : result.status === 'unavailable' ? (
            <XCircle className="h-3.5 w-3.5" />
          ) : (
            <Info className="h-3.5 w-3.5" />
          )}
          {result.status}
        </span>
      </div>

      {/* Algorithm-Specific Human-Friendly Dashboard */}
      {algoId === 'forward_chaining' && renderForwardChaining()}
      {algoId === 'bayesian_network' && renderBayesianNetwork()}
      {algoId === 'case_based_reasoning' && renderCaseBasedReasoning()}
      {algoId === 'constraint_satisfaction' && renderConstraintSatisfaction()}
      {algoId === 'genetic_algorithm' && renderGeneticAlgorithm()}
      {algoId === 'random_forest' && renderRandomForest()}
      {algoId === 'k_means' && renderKMeans()}
      {algoId === 'xgboost' && renderXGBoost()}

      {/* D & E. Understanding the Result & Evidence */}
      {result.evidence_and_explanations.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-xs font-bold uppercase tracking-wide text-slate-500">
            Understanding the Result &amp; Supporting Evidence
          </div>
          {result.evidence_and_explanations.map((ex, i) => (
            <div key={i} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-700">
              {ex}
            </div>
          ))}
        </div>
      )}

      {/* F. Limitations */}
      {result.limitations_and_warnings.length > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
          <div className="flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="h-3.5 w-3.5" />
            Limitations &amp; Scientific Guardrails
          </div>
          <ul className="mt-1 list-disc space-y-1 pl-4">
            {result.limitations_and_warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Collapsed Technical Details (Advanced Users) */}
      <details className="rounded-lg border border-slate-200 p-3 text-xs">
        <summary className="flex cursor-pointer items-center justify-between font-semibold text-slate-700">
          <span>Technical Details (Advanced Users)</span>
          <ChevronDown className="h-4 w-4 text-slate-500" />
        </summary>
        <pre className="mt-2 max-h-80 overflow-auto rounded-lg bg-slate-900 p-3 text-[11px] text-slate-100">
          {JSON.stringify(result.result, null, 2)}
        </pre>
      </details>
    </section>
  );
};
