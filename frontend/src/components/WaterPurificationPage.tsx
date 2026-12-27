import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Droplets,
  FileDown,
  FlaskConical,
  Info,
  ShieldAlert,
} from 'lucide-react';
import {
  assessSource,
  downloadPurificationPdfReport,
  fetchPurificationRecommendations,
  fetchSourceDetail,
} from '../services/api';
import type {
  MapSourceItem,
  MultiUseAssessmentResponse,
  PurificationRecommendationResponse,
  WaterSourceDetailResponse,
} from '../types/map';
import { buildDistrictOptions, getStatusBadgeClasses } from '../utils/mapHelpers';
import { formatMeasuredValue, formatPurificationParameterName } from '../utils/analyticsHelpers';

interface WaterPurificationPageProps {
  allSources: MapSourceItem[];
  initialSourceId?: string | null;
  datasetVersion: number;
}

export const WaterPurificationPage: React.FC<WaterPurificationPageProps> = ({
  allSources,
  initialSourceId,
  datasetVersion,
}) => {
  const [districtFilter, setDistrictFilter] = useState<string>(() => {
    if (initialSourceId) {
      return allSources.find((s) => s.source_id === initialSourceId)?.district ?? '';
    }
    return '';
  });
  const [selectedSourceId, setSelectedSourceId] = useState<string>(() => {
    if (initialSourceId) return initialSourceId;
    const exceeded = allSources.find(
      (s) => s.category_statuses.drinking_water === 'Exceeds configured criteria'
    );
    return (exceeded ?? allSources[0])?.source_id ?? '';
  });

  const [loading, setLoading] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<WaterSourceDetailResponse | null>(null);
  const [assessment, setAssessment] = useState<MultiUseAssessmentResponse | null>(null);
  const [purification, setPurification] = useState<PurificationRecommendationResponse | null>(null);

  useEffect(() => {
    if (!initialSourceId) return;
    setSelectedSourceId(initialSourceId);
    const match = allSources.find((s) => s.source_id === initialSourceId);
    if (match) setDistrictFilter(match.district);
  }, [initialSourceId, allSources]);

  useEffect(() => {
    if (allSources.length === 0) return;
    setSelectedSourceId((prev) => {
      if (
        prev &&
        allSources.some((s) => s.source_id === prev && (!districtFilter || s.district === districtFilter))
      ) {
        return prev;
      }
      if (districtFilter) {
        const distSources = allSources
          .filter((s) => s.district === districtFilter)
          .sort((a, b) => a.station.localeCompare(b.station));
        return distSources[0]?.source_id ?? '';
      }
      const exceeded = allSources.find(
        (s) => s.category_statuses.drinking_water === 'Exceeds configured criteria'
      );
      return (exceeded ?? allSources[0]).source_id;
    });
  }, [allSources, districtFilter]);

  const districts = useMemo(
    () => buildDistrictOptions(allSources.map((s) => s.district)),
    [allSources]
  );

  const filteredSourceOptions = useMemo(() => {
    const list = districtFilter
      ? allSources.filter((s) => s.district === districtFilter)
      : [...allSources];
    return list.sort((a, b) => a.station.localeCompare(b.station));
  }, [allSources, districtFilter]);

  const isEmptyDistrict = Boolean(districtFilter) && filteredSourceOptions.length === 0;

  const selectedSource = useMemo(
    () => allSources.find((s) => s.source_id === selectedSourceId) ?? null,
    [allSources, selectedSourceId]
  );

  useEffect(() => {
    if (!selectedSourceId) {
      setDetail(null);
      setAssessment(null);
      setPurification(null);
      setLoading(false);
      setError(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([
      fetchSourceDetail(selectedSourceId),
      assessSource(selectedSourceId),
      fetchPurificationRecommendations(selectedSourceId, 'drinking_water'),
    ])
      .then(([det, ass, pur]) => {
        if (!active) return;
        setDetail(det);
        setAssessment(ass);
        setPurification(pur);
      })
      .catch(() => {
        if (!active) return;
        setError('Unable to load purification recommendations for the selected water source.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedSourceId, datasetVersion]);

  const handleDistrictChange = (newDistrict: string) => {
    setDistrictFilter(newDistrict);
    if (!newDistrict) {
      if (!selectedSourceId && allSources.length > 0) {
        const exceeded = allSources.find(
          (s) => s.category_statuses.drinking_water === 'Exceeds configured criteria'
        );
        setSelectedSourceId((exceeded ?? allSources[0]).source_id);
      }
      return;
    }
    const nextList = allSources
      .filter((s) => s.district === newDistrict)
      .sort((a, b) => a.station.localeCompare(b.station));
    if (nextList.length > 0) {
      if (!nextList.some((s) => s.source_id === selectedSourceId)) {
        setSelectedSourceId(nextList[0].source_id);
      }
    } else {
      setSelectedSourceId('');
      setDetail(null);
      setAssessment(null);
      setPurification(null);
      setError(null);
    }
  };

  const handleDownloadPdf = async () => {
    if (!selectedSourceId) return;
    setPdfLoading(true);
    setError(null);
    try {
      await downloadPurificationPdfReport(selectedSourceId, selectedSource?.station);
    } catch {
      setError('Failed to generate PDF report. Please verify the backend is running.');
    } finally {
      setPdfLoading(false);
    }
  };

  const primaryObs = detail?.observations?.[0];
  const availableMeasurements = primaryObs
    ? Object.entries(primaryObs.measurements).filter(([, v]) => v !== null)
    : [];

  const drinkingCat = assessment?.categories?.drinking_water;
  const drinkingEvalsMap = useMemo(() => {
    const map: Record<
      string,
      { acceptable?: string | null; permissible?: string | null; status?: string; explanation?: string }
    > = {};
    for (const ev of drinkingCat?.parameter_evaluations ?? []) {
      map[ev.parameter_column] = {
        acceptable: ev.acceptable_limit,
        permissible: ev.permissible_limit,
        status: ev.status,
        explanation: ev.explanation,
      };
    }
    return map;
  }, [drinkingCat]);

  return (
    <div className="space-y-5">
      {/* Header & Selectors */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-bold text-[#0f294a]">
              <Droplets className="h-5 w-5 text-blue-600" />
              Water Purification &amp; Drinking-Water Treatment Guidance
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              Select a Karnataka district and water source to inspect available measurements, identify
              drinking-water exceedances (BIS IS 10500:2012), and review knowledge-base purification options.
            </p>
          </div>
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
            Dataset v{datasetVersion}
          </span>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
          <div>
            <label htmlFor="pur-district" className="block text-xs font-semibold text-slate-700">
              District
            </label>
            <select
              id="pur-district"
              value={districtFilter}
              onChange={(e) => handleDistrictChange(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-800"
            >
              <option value="">All Districts ({districts.length})</option>
              {districts.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="pur-source" className="block text-xs font-semibold text-slate-700">
              Water Source
            </label>
            <select
              id="pur-source"
              value={isEmptyDistrict ? '' : selectedSourceId}
              disabled={isEmptyDistrict}
              onChange={(e) => setSelectedSourceId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-800 disabled:bg-slate-50 disabled:text-slate-500"
            >
              {isEmptyDistrict ? (
                <option value="">No water-quality sources available in {districtFilter}</option>
              ) : (
                filteredSourceOptions.map((s) => (
                  <option key={s.source_id} value={s.source_id}>
                    {s.station} ({s.district}) — {s.water_type}
                  </option>
                ))
              )}
            </select>
          </div>
        </div>
      </section>

      {isEmptyDistrict && (
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-start gap-3">
            <Info className="mt-0.5 h-5 w-5 shrink-0 text-slate-500" />
            <div>
              <h3 className="text-sm font-semibold text-slate-900">{districtFilter}</h3>
              <p className="mt-1 text-xs text-slate-600">
                No water-quality sources are currently available for this district.
              </p>
            </div>
          </div>
        </section>
      )}

      {!isEmptyDistrict && error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-700">{error}</div>
      )}

      {!isEmptyDistrict && loading && (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
          Loading measurements and purification guidance...
        </div>
      )}

      {!isEmptyDistrict && !loading && detail && assessment && purification && (
        <>
          {/* Available Measurements (missing values hidden) */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                  <FlaskConical className="h-4 w-4 text-blue-600" />
                  Available Water-Quality Measurements — {detail.source.station}
                </h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  Only parameters with actual recorded values are shown ({availableMeasurements.length} measured).
                  Missing values are never treated as zero.
                </p>
              </div>
              {drinkingCat && (
                <span className={`rounded border px-2.5 py-1 text-xs font-semibold ${getStatusBadgeClasses(drinkingCat.assessment_status)}`}>
                  Drinking Water: {drinkingCat.assessment_status}
                </span>
              )}
            </div>

            {availableMeasurements.length === 0 ? (
              <p className="mt-3 text-xs text-slate-500">No numeric measurements available for this source.</p>
            ) : (
              <div className="mt-3 overflow-x-auto rounded-lg border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 text-left text-slate-600">
                    <tr>
                      <th className="px-3 py-2">Parameter</th>
                      <th className="px-3 py-2 text-right">Measured Value</th>
                      <th className="px-3 py-2">Drinking Criterion (BIS)</th>
                      <th className="px-3 py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {availableMeasurements.map(([param, val]) => {
                      const info = drinkingEvalsMap[param];
                      const displayParam = formatPurificationParameterName(param);
                      const isExceeded = info?.status === 'Exceeds configured criteria';
                      const isUnverifiedZero =
                        val === 0 &&
                        (param === 'Arsenic (mg/L)' || info?.status === 'Qualified / Requires verification');
                      const statusLabel = isUnverifiedZero
                        ? 'Zero value — verification required'
                        : (info?.status ?? 'Measured (No DW limit)');
                      return (
                        <tr key={param} className={isExceeded ? 'bg-red-50/60' : isUnverifiedZero ? 'bg-amber-50/40' : ''}>
                          <td
                            className="px-3 py-2 font-medium text-slate-900"
                            title={displayParam !== param ? `Original dataset column: ${param}` : undefined}
                          >
                            {displayParam}
                          </td>
                          <td
                            className="px-3 py-2 text-right font-mono font-semibold text-slate-900"
                            title={typeof val === 'number' ? `Recorded dataset value: ${val}` : undefined}
                          >
                            {typeof val === 'number' ? formatMeasuredValue(val) : val}
                          </td>
                          <td className="px-3 py-2 text-slate-600">
                            {info?.permissible ?? info?.acceptable ?? 'Not configured'}
                          </td>
                          <td className="px-3 py-2">
                            <span
                              className={`inline-block rounded px-2 py-0.5 text-[11px] font-medium ${
                                isExceeded
                                  ? 'bg-red-100 text-red-800'
                                  : isUnverifiedZero
                                    ? 'bg-amber-100 text-amber-800'
                                    : info?.status === 'Meets configured criteria'
                                      ? 'bg-emerald-100 text-emerald-800'
                                      : 'bg-slate-100 text-slate-700'
                              }`}
                            >
                              {statusLabel}
                            </span>
                            {isUnverifiedZero && (
                              <div className="mt-1 text-[11px] text-amber-800">
                                {info?.explanation ||
                                  'Recorded value is 0; detection limits and encoding are unverified in the dataset. Do not treat as confirmed compliance.'}
                              </div>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Purification Recommendations */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-[#0f294a]">
                Purification Recommendations (Drinking-Water Target)
              </h3>
              <span className="text-xs text-slate-500">
                Purification Knowledge v{purification.purification_dataset_version}
              </span>
            </div>

            {(purification.regulatory_use_status || assessment.regulatory_use_status) && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900">
                <strong>Regulatory Use Status:</strong>{' '}
                {purification.regulatory_use_status || assessment.regulatory_use_status}
              </div>
            )}

            {purification.recommendations.length === 0 ? (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900">
                <div className="flex items-center gap-2 font-semibold">
                  <CheckCircle2 className="h-4 w-4 text-emerald-700" />
                  No verified drinking-water exceedances detected among measured parameters.
                </div>
                <p className="mt-1">
                  Note: Missing or unconfigured parameters cannot be assumed safe. Laboratory testing is required
                  before certifying potable use.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {purification.recommendations.map((rec) => (
                  <div
                    key={rec.target_contaminant}
                    className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 text-xs space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-sm font-bold text-red-800">
                        {formatPurificationParameterName(rec.target_contaminant)} — Measured:{' '}
                        {rec.measured_value !== null ? formatMeasuredValue(rec.measured_value) : '—'} {rec.unit}
                      </span>
                      <span className="rounded bg-red-100 px-2.5 py-0.5 font-medium text-red-800">
                        Criterion: {rec.applicable_reference_criterion}
                      </span>
                    </div>
                    <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                      <div>
                        <span className="font-semibold text-slate-700">Recommended Technique: </span>
                        <span className="text-slate-900">{rec.treatment_method}</span>
                      </div>
                      <div>
                        <span className="font-semibold text-slate-700">Substances / Media: </span>
                        <span className="text-slate-900">{rec.purification_substance_or_medium}</span>
                      </div>
                      <div>
                        <span className="font-semibold text-slate-700">Mechanism: </span>
                        <span className="text-slate-800">{rec.treatment_mechanism}</span>
                      </div>
                      <div>
                        <span className="font-semibold text-slate-700">Operating Conditions: </span>
                        <span className="text-slate-800">{rec.operating_conditions}</span>
                      </div>
                    </div>
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-amber-900 space-y-1">
                      <div>
                        <strong>Limitations:</strong> {rec.limitations || 'Not available'}
                      </div>
                      {rec.safety_considerations && (
                        <div>
                          <strong>Safety Considerations:</strong> {rec.safety_considerations}
                        </div>
                      )}
                      <div>
                        <strong>Post-Treatment Verification:</strong> {rec.dosage}. Laboratory retesting is
                        mandatory before drinking use.
                      </div>
                      {rec.domestic_use_assessment_status && (
                        <div>
                          <strong>Domestic Use Note:</strong> {rec.domestic_use_assessment_status}
                          {rec.domestic_use_criteria_source ? ` — Source: ${rec.domestic_use_criteria_source}` : ''}
                        </div>
                      )}
                      {rec.drinking_threshold_conflict_status &&
                        rec.drinking_threshold_conflict_status !== 'No disagreement between supplied files' && (
                          <div className="font-medium text-red-800">
                            <strong>Standard Review Notice:</strong> {rec.drinking_threshold_conflict_status}
                          </div>
                        )}
                      {(rec.reference_information || rec.master_audit_status) && (
                        <div className="text-[11px] text-amber-800">
                          <strong>References &amp; Provenance:</strong>{' '}
                          {[rec.reference_information, rec.master_audit_status].filter(Boolean).join(' — ')}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {purification.compatibility_and_sequencing.multi_contaminant_notes.length > 0 && (
              <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs text-blue-950">
                <div className="flex items-center gap-1.5 font-semibold">
                  <Info className="h-4 w-4 text-blue-700" />
                  Process Interactions &amp; Sequencing Notes
                </div>
                <ul className="mt-1 list-disc pl-5 space-y-0.5">
                  {purification.compatibility_and_sequencing.multi_contaminant_notes.map((n, idx) => (
                    <li key={idx}>{n}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Safety & Post-Treatment Reassessment Notice */}
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700 space-y-1">
              <div className="flex items-center gap-1.5 font-semibold text-slate-900">
                <ShieldAlert className="h-4 w-4 text-amber-600" />
                Safety &amp; Post-Treatment Reassessment Scope
              </div>
              <p>
                AquaSense AI does not invent chemical dosages, contact times, or removal-efficiency percentages.
                Post-treatment drinking-water suitability must be confirmed via laboratory testing, and meeting
                drinking-water criteria does not automatically satisfy Agricultural Irrigation or Aquatic Life
                standards—all four categories must be reassessed independently.
              </p>
            </div>

            {/* PDF Report Download Button */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4">
              <div className="text-xs text-slate-600">
                Generate a detailed Water Purification Report containing source details, recorded water parameters,
                drinking-water assessment, purification methods, substances, treatment mechanisms, operating
                conditions, safety considerations and post-treatment verification requirements.
              </div>
              <button
                type="button"
                onClick={handleDownloadPdf}
                disabled={pdfLoading}
                className="inline-flex items-center gap-2 rounded-lg bg-[#0f294a] px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-blue-900 disabled:opacity-60"
              >
                <FileDown className="h-4 w-4" />
                {pdfLoading ? 'Generating PDF Report...' : 'Generate Water Purification Report (PDF)'}
              </button>
            </div>
          </section>
        </>
      )}
    </div>
  );
};
