import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  BarChart2,
  FileDown,
  FlaskConical,
  MapPin,
  ShieldCheck,
  X,
} from 'lucide-react';
import {
  assessSource,
  downloadSourcePdfReport,
  fetchSourceDetail,
} from '../services/api';
import type {
  MapSourceItem,
  MultiUseAssessmentResponse,
  WaterSourceDetailResponse,
  WaterUseCategoryKey,
} from '../types/map';
import { formatParameterName } from '../utils/analyticsHelpers';
import { CATEGORY_LABELS, getStatusBadgeClasses } from '../utils/mapHelpers';

interface SourceInspectionPanelProps {
  selectedSource: MapSourceItem | null;
  activeCategory: WaterUseCategoryKey;
  onClose: () => void;
}

type ActiveTab = 'inspect' | 'assessment' | 'suitability';

function isValidMeasuredValue(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function extractDisplayUnit(paramName: string, dwUnit?: string | null): string | null {
  if (dwUnit) return dwUnit;
  const match = /\(([^)]+)\)\s*$/.exec(paramName);
  return match ? match[1].trim() : null;
}

function stripUnitFromLabel(paramName: string): string {
  return paramName.replace(/\s*\([^)]+\)\s*$/, '').trim();
}

export const SourceInspectionPanel: React.FC<SourceInspectionPanelProps> = ({
  selectedSource,
  activeCategory,
  onClose,
}) => {
  const [tab, setTab] = useState<ActiveTab>('inspect');
  const [loading, setLoading] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [detail, setDetail] = useState<WaterSourceDetailResponse | null>(null);
  const [assessment, setAssessment] = useState<MultiUseAssessmentResponse | null>(null);

  useEffect(() => {
    if (!selectedSource) {
      setTab('inspect');
      setDetail(null);
      setAssessment(null);
      setError(null);
      return;
    }

    let cancelled = false;
    setDetail(null);
    setAssessment(null);
    setError(null);
    setLoading(true);

    Promise.all([
      fetchSourceDetail(selectedSource.source_id),
      assessSource(selectedSource.source_id).catch(() => null),
    ])
      .then(([d, ass]) => {
        if (cancelled) return;
        setDetail(d);
        setAssessment(ass);
      })
      .catch(() => {
        if (cancelled) return;
        setError('Failed to load source measurements from backend.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedSource?.source_id]);

  const primaryObs = detail?.observations?.[0];
  const measuredEntries = useMemo(
    () =>
      primaryObs
        ? Object.entries(primaryObs.measurements).filter(([, v]) => isValidMeasuredValue(v))
        : [],
    [primaryObs]
  );

  const dwLimitByCol = useMemo(() => {
    const map: Record<string, { limitText: string; status: string; unit: string | null }> = {};
    const evals = assessment?.categories?.drinking_water?.parameter_evaluations ?? [];
    for (const ev of evals) {
      map[ev.parameter_column] = {
        limitText: ev.permissible_limit ?? ev.acceptable_limit ?? 'Not configured',
        status: ev.status,
        unit: ev.unit ?? null,
      };
    }
    return map;
  }, [assessment]);

  if (!selectedSource) {
    return (
      <aside className="flex h-full min-h-[340px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-slate-500">
        <MapPin className="mb-2 h-8 w-8 text-slate-400" />
        <p className="text-sm font-medium text-slate-700">No Water Source Selected</p>
        <p className="mt-1 text-xs">
          Click any marker on the Karnataka map to inspect available measurements, assessment scores,
          four-use suitability, or download a PDF report.
        </p>
      </aside>
    );
  }

  const handleOpenAssessmentTab = async () => {
    setTab('assessment');
    if (assessment || loading) return;
    setLoading(true);
    setError(null);
    try {
      const res = await assessSource(selectedSource.source_id);
      setAssessment(res);
    } catch {
      setError('Failed to run water-quality assessment.');
    } finally {
      setLoading(false);
    }
  };

  const handleOpenSuitabilityTab = async () => {
    setTab('suitability');
    if (assessment || loading) return;
    setLoading(true);
    setError(null);
    try {
      const res = await assessSource(selectedSource.source_id);
      setAssessment(res);
    } catch {
      setError('Failed to load water suitability categories.');
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadPdf = async () => {
    setPdfLoading(true);
    try {
      await downloadSourcePdfReport(selectedSource.source_id, selectedSource.station);
    } catch {
      setError('Failed to generate PDF report.');
    } finally {
      setPdfLoading(false);
    }
  };

  const selectedStatus = selectedSource.category_statuses[activeCategory];
  const pi = assessment?.purity_and_impurity;

  return (
    <aside className="flex max-h-[720px] flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      {/* Header */}
      <div className="border-b border-slate-200 bg-slate-50 px-4 py-3">
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900">{selectedSource.station}</h2>
            <p className="font-mono text-xs text-slate-500">{selectedSource.source_id}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close inspection panel"
            className="rounded-md p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] text-slate-600">
          <span className="rounded bg-white px-2 py-0.5 ring-1 ring-slate-200">{selectedSource.district}</span>
          {detail?.source?.village && (
            <span className="rounded bg-white px-2 py-0.5 ring-1 ring-slate-200">Village: {detail.source.village}</span>
          )}
          {(detail?.source?.block || detail?.source?.tehsil) && (
            <span className="rounded bg-white px-2 py-0.5 ring-1 ring-slate-200">
              Block/Taluk: {detail.source.block || detail.source.tehsil}
            </span>
          )}
          <span className="rounded bg-white px-2 py-0.5 ring-1 ring-slate-200">{selectedSource.water_type}</span>
          <span className="rounded bg-white px-2 py-0.5 ring-1 ring-slate-200">{selectedSource.source_agency}</span>
          <span className="rounded bg-white px-2 py-0.5 font-mono ring-1 ring-slate-200">
            {selectedSource.latitude.toFixed(4)}, {selectedSource.longitude.toFixed(4)}
          </span>
        </div>

        <div className="mt-2 flex items-center justify-between gap-2">
          <span className={`inline-block rounded border px-2 py-0.5 text-xs font-medium ${getStatusBadgeClasses(selectedStatus)}`}>
            {CATEGORY_LABELS[activeCategory]}: {selectedStatus}
          </span>
          <span className="text-xs text-slate-500">
            Params: {selectedSource.measured_parameters_count} | Obs: {selectedSource.observation_count}
          </span>
        </div>
      </div>

      {/* Exactly Three Horizontal Tabs: [ Inspect ] [ Assessment ] [ Suitability ] */}
      <div role="tablist" aria-label="Source inspection tabs" className="grid grid-cols-3 gap-1.5 border-b border-slate-200 bg-white p-2">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'inspect'}
          onClick={() => setTab('inspect')}
          className={`inline-flex items-center justify-center gap-1 rounded-md px-2 py-1.5 text-xs font-medium ${
            tab === 'inspect' ? 'bg-[#0f294a] text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
          }`}
        >
          <FlaskConical className="h-3.5 w-3.5" />
          Inspect
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'assessment'}
          onClick={handleOpenAssessmentTab}
          className={`inline-flex items-center justify-center gap-1 rounded-md px-2 py-1.5 text-xs font-medium ${
            tab === 'assessment' ? 'bg-[#0f294a] text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
          }`}
        >
          <BarChart2 className="h-3.5 w-3.5" />
          Assessment
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'suitability'}
          onClick={handleOpenSuitabilityTab}
          className={`inline-flex items-center justify-center gap-1 rounded-md px-2 py-1.5 text-xs font-medium ${
            tab === 'suitability' ? 'bg-[#0f294a] text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
          }`}
        >
          <ShieldCheck className="h-3.5 w-3.5" />
          Suitability
        </button>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto p-4 text-xs space-y-4">
        {loading && <div className="py-8 text-center text-slate-500">Loading data from backend...</div>}
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-red-700">
            {error}
          </div>
        )}

        {/* TAB 1: INSPECT (Available recorded parameters & anomaly warnings only) */}
        {!loading && !error && tab === 'inspect' && detail && (
          <div className="space-y-4">
            <div className="flex items-center justify-between rounded-lg bg-slate-50 p-2.5 text-slate-700">
              <span>Available measured parameters: <strong>{measuredEntries.length}</strong></span>
              <span className="text-[11px] text-slate-500">Missing values hidden</span>
            </div>

            {primaryObs && primaryObs.anomaly_flags.length > 0 && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-amber-800">
                <div className="flex items-center gap-1.5 font-semibold">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  Flagged Anomalies ({primaryObs.anomaly_flags.length})
                </div>
                <ul className="mt-1 list-disc space-y-0.5 pl-4">
                  {primaryObs.anomaly_flags.map((f, idx) => (
                    <li key={idx}>{formatParameterName(f.column)}: {f.detail}</li>
                  ))}
                </ul>
              </div>
            )}

            {measuredEntries.length === 0 ? (
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-slate-600">
                No measured parameters recorded for this source in the active dataset.
              </div>
            ) : (
              <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                {measuredEntries.map(([param, val]) => {
                  const ref = dwLimitByCol[param];
                  const isExceeded = ref?.status === 'Exceeds configured criteria';
                  const formattedParam = formatParameterName(param);
                  const unit = extractDisplayUnit(formattedParam, ref?.unit);
                  const baseLabel = stripUnitFromLabel(formattedParam);
                  return (
                    <div key={param} className={`px-3 py-2 ${isExceeded ? 'bg-red-50/50' : ''}`}>
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-800">{baseLabel}</span>
                        <span className={`font-mono font-semibold ${isExceeded ? 'text-red-700' : 'text-slate-900'}`}>
                          {val}{unit ? ` ${unit}` : ''}
                        </span>
                      </div>
                      {ref && (
                        <div className="mt-0.5 flex items-center justify-between text-[10px] text-slate-500">
                          <span>DW Limit: {ref.limitText}</span>
                          <span className={isExceeded ? 'font-semibold text-red-700' : 'text-emerald-700'}>
                            {ref.status}
                          </span>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* TAB 2: ASSESSMENT (Purity & Impurity Assessment ONLY) */}
        {!loading && !error && tab === 'assessment' && assessment && (
          <div className="space-y-3">
            {pi ? (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 space-y-3">
                <div className="font-bold text-[#0f294a]">Purity &amp; Impurity Assessment</div>

                {pi.score_status === 'Computed' && pi.purity_pct !== null && pi.impurity_pct !== null ? (
                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-xs font-semibold">
                      <span className="text-emerald-700">Purity: {pi.purity_pct}%</span>
                      <span className="text-slate-800">Score: {pi.water_quality_score} / 100</span>
                      <span className="text-red-700">Impurity: {pi.impurity_pct}%</span>
                    </div>
                    <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-200">
                      <div
                        className="bg-emerald-600 transition-all"
                        style={{ width: `${pi.purity_pct}%` }}
                        title={`Purity: ${pi.purity_pct}%`}
                      />
                      <div
                        className="bg-red-600 transition-all"
                        style={{ width: `${pi.impurity_pct}%` }}
                        title={`Impurity: ${pi.impurity_pct}%`}
                      />
                    </div>
                    {pi.critical_exceedance_capped && (
                      <p className="text-[11px] font-medium text-red-700">
                        Critical health/microbiological exceedance caps score at 49.0 (Impurity &ge; 51%).
                      </p>
                    )}
                  </div>
                ) : (
                  <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-[11px] font-semibold text-slate-600">
                    Water-Quality Score: Insufficient Data (fewer than 3 assessable criteria)
                  </div>
                )}

                <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-[11px] text-slate-700">
                  <div className="flex items-center justify-between font-semibold">
                    <span>Applicable Criteria Passed</span>
                    <span>
                      {pi.criteria_passed_pct !== null ? `${pi.criteria_passed_pct}%` : 'Insufficient Data'}
                    </span>
                  </div>
                  <div className="mt-1 text-slate-600">
                    Passed: <strong>{pi.passed_count}</strong> &bull; Failed: <strong>{pi.failed_count}</strong> &bull; Unassessed: <strong>{pi.unassessed_count}</strong>
                  </div>
                </div>

                <div className="rounded-lg border border-slate-200 bg-white p-2.5 text-[11px] text-slate-600 space-y-1">
                  <div className="font-semibold text-slate-800">Scoring Methodology</div>
                  <p>{pi.scoring_method_note}</p>
                  <p>{pi.criteria_pass_note}</p>
                </div>
              </div>
            ) : (
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-slate-600">
                Purity and impurity assessment data is currently unavailable for this source.
              </div>
            )}
          </div>
        )}

        {/* TAB 3: SUITABILITY (Water Suitability across 4 Independent Categories ONLY) */}
        {!loading && !error && tab === 'suitability' && assessment && (
          <div className="space-y-2.5">
            <div className="font-bold text-[#0f294a]">Water Suitability (4 Independent Categories)</div>

            <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-[10px] text-amber-900 space-y-1">
              <div>
                <strong>Domestic Proxy Notice:</strong> Domestic Non-Drinking uses irrigation criteria as a project-configured proxy, not an official domestic-water standard.
              </div>
              {assessment.regulatory_use_status && (
                <div>
                  <strong>Regulatory Review Status:</strong> {assessment.regulatory_use_status}
                </div>
              )}
            </div>

            {(Object.keys(assessment.categories) as WaterUseCategoryKey[]).map((catKey) => {
              const cat = assessment.categories[catKey];
              const missingOrUnassessed = cat.missing_measurements + (cat.unconfigured_criteria ?? 0);
              const missingRequired = cat.parameter_evaluations
                .filter((e) => e.status === 'Missing measurement')
                .map((e) => e.standard_parameter);
              const shortExplanation =
                cat.limitations_and_warnings?.[0] ||
                (cat.exceeded_parameters.length > 0
                  ? `${cat.exceeded_parameters.length} parameter(s) exceed configured criteria.`
                  : 'Assessed measurements fall within configured criteria.');

              return (
                <div key={catKey} className="rounded-lg border border-slate-200 p-2.5 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">{cat.category_label}</span>
                    <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${getStatusBadgeClasses(cat.assessment_status)}`}>
                      {cat.assessment_status}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-600">
                    Assessed: <strong>{cat.parameters_assessed}/{cat.applicable_parameters_total}</strong> &bull; Missing / Unassessed: <strong>{missingOrUnassessed}</strong> ({cat.coverage_pct}% coverage)
                  </div>
                  {cat.exceeded_parameters.length > 0 && (
                    <div className="text-[11px] text-red-700">
                      Failed parameters: <strong>{cat.exceeded_parameters.join(', ')}</strong>
                    </div>
                  )}
                  {cat.assessment_status === 'Insufficient data' && missingRequired.length > 0 && (
                    <div className="text-[11px] text-slate-600">
                      Missing required: {missingRequired.slice(0, 5).join(', ')}
                      {missingRequired.length > 5 ? ` (+${missingRequired.length - 5} more)` : ''}
                    </div>
                  )}
                  <div className="text-[10px] text-slate-500">{shortExplanation}</div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Footer PDF Action */}
      <div className="border-t border-slate-200 bg-slate-50 px-4 py-2.5">
        <button
          type="button"
          onClick={handleDownloadPdf}
          disabled={pdfLoading}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-[#0f294a] px-3 py-2 text-xs font-semibold text-white hover:bg-blue-900 disabled:opacity-60"
        >
          <FileDown className="h-3.5 w-3.5" />
          {pdfLoading ? 'Generating PDF...' : 'Generate Water Quality Report (PDF)'}
        </button>
      </div>
    </aside>
  );
};
