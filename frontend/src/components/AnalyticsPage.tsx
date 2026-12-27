import React, { Component, useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  BarChart3,
  ChevronDown,
  Database,
  Info,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  fetchAgencyDistribution,
  fetchAnalyticsOverview,
  fetchAnalyticsSchema,
  fetchDataAvailability,
  fetchDataQuality,
  fetchDistributions,
  fetchDistrictDistribution,
  fetchParameterStatistics,
  fetchWaterQualityConcerns,
  fetchWaterTypeDistribution,
  fetchWaterUseSummary,
} from '../services/api';
import {
  formatParameterName,
  getParameterExplanation,
} from '../utils/analyticsHelpers';

interface AnalyticsPageProps {
  datasetVersion: number;
  syncTrigger?: number;
}

type WaterUseKey =
  | 'drinking_water'
  | 'domestic_non_drinking'
  | 'agricultural_irrigation'
  | 'aquatic_life';

const EXCLUDED_NON_PARAM_COLS = new Set([
  'State',
  'State LGD Code',
  'District LGD Code',
  'Latitude',
  'Longitude',
]);

function isValidMeasuredParameter(name: string): boolean {
  const trimmed = name.trim();
  if (!trimmed) return false;
  if (EXCLUDED_NON_PARAM_COLS.has(trimmed)) return false;
  if (trimmed.endsWith('LGD Code')) return false;
  return true;
}

function formatNum(val: unknown): string {
  if (val === null || val === undefined || val === '-' || val === '') return '—';
  const num = Number(val);
  if (Number.isNaN(num)) return String(val);
  return num.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

class ChartErrorBoundary extends Component<
  { title: string; children: React.ReactNode },
  { hasError: boolean; message: string }
> {
  constructor(props: { title: string; children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error?.message || 'Unable to render this chart.' };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <div className="font-semibold">{this.props.title} could not be displayed</div>
          <p className="mt-1 text-amber-800">{this.state.message}</p>
        </div>
      );
    }
    return this.props.children;
  }
}

const CONCERN_CATEGORIES: Array<{ key: WaterUseKey; label: string }> = [
  { key: 'drinking_water', label: 'Drinking Water' },
  { key: 'domestic_non_drinking', label: 'Domestic Non-Drinking (Proxy)' },
  { key: 'agricultural_irrigation', label: 'Agricultural Irrigation' },
  { key: 'aquatic_life', label: 'Aquatic Life' },
];

export const AnalyticsPage: React.FC<AnalyticsPageProps> = ({ datasetVersion, syncTrigger = 0 }) => {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [overview, setOverview] = useState<Record<string, any> | null>(null);
  const [schema, setSchema] = useState<Record<string, any> | null>(null);
  const [dataQuality, setDataQuality] = useState<Record<string, any> | null>(null);
  const [districts, setDistricts] = useState<Record<string, any> | null>(null);
  const [agencies, setAgencies] = useState<Record<string, any> | null>(null);
  const [waterUseSummary, setWaterUseSummary] = useState<Record<string, any> | null>(null);
  const [paramStats, setParamStats] = useState<Record<string, any> | null>(null);
  const [availabilityData, setAvailabilityData] = useState<Record<string, any> | null>(null);

  // Concerns selector
  const [concernCategory, setConcernCategory] = useState<WaterUseKey>('drinking_water');
  const [concernsData, setConcernsData] = useState<Record<string, any> | null>(null);
  const [concernsLoading, setConcernsLoading] = useState(false);

  // Interactive parameter & availability controls
  const [selectedParam, setSelectedParam] = useState<string>('');
  const [histogram, setHistogram] = useState<Record<string, any> | null>(null);
  const [availSort, setAvailSort] = useState<'most_available' | 'most_missing' | 'alpha'>('most_available');
  const [availSearch, setAvailSearch] = useState<string>('');
  const [statsSearch, setStatsSearch] = useState<string>('');

  const safeFetch = <T,>(fn: () => Promise<T>): Promise<T | null> => fn().catch(() => null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, sc, dq, dist, , ag, wus, ps, av] = await Promise.all([
        fetchAnalyticsOverview(),
        safeFetch(() => fetchAnalyticsSchema()),
        safeFetch(() => fetchDataQuality()),
        safeFetch(() => fetchDistrictDistribution()),
        safeFetch(() => fetchWaterTypeDistribution()),
        safeFetch(() => fetchAgencyDistribution()),
        safeFetch(() => fetchWaterUseSummary()),
        safeFetch(() => fetchParameterStatistics()),
        safeFetch(() => fetchDataAvailability()),
      ]);

      setOverview(ov);
      setSchema(sc);
      setDataQuality(dq);
      setDistricts(dist);
      setAgencies(ag);
      setWaterUseSummary(wus);
      setParamStats(ps);
      setAvailabilityData(av);

      const rawAvail: string[] =
        ov?.available_parameters ??
        (ps?.parameters ?? []).filter((p: any) => Number(p.valid_count) > 0).map((p: any) => String(p.parameter));
      const availParams = rawAvail.filter(isValidMeasuredParameter);

      if (availParams.length > 0) {
        const defaultPh = availParams.find((p) => p.includes('(pH)')) ?? availParams[0];
        setSelectedParam((prev) => (prev && availParams.includes(prev) ? prev : defaultPh));
      } else {
        setSelectedParam('');
      }
    } catch {
      setError('Unable to load analytics from the backend. Ensure the FastAPI server is running.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll, datasetVersion, syncTrigger]);

  useEffect(() => {
    setConcernsLoading(true);
    fetchWaterQualityConcerns(concernCategory)
      .then(setConcernsData)
      .catch(() => setConcernsData(null))
      .finally(() => setConcernsLoading(false));
  }, [concernCategory, datasetVersion, syncTrigger]);

  useEffect(() => {
    if (!selectedParam) {
      setHistogram(null);
      return;
    }
    fetchDistributions(selectedParam, undefined, 12)
      .then(setHistogram)
      .catch(() => setHistogram(null));
  }, [selectedParam, datasetVersion, syncTrigger]);

  const availableParameters = useMemo<string[]>(() => {
    const raw: string[] =
      Array.isArray(overview?.available_parameters) && overview.available_parameters.length > 0
        ? overview.available_parameters
        : (paramStats?.parameters ?? [])
            .filter((p: any) => Number(p.valid_count) > 0)
            .map((p: any) => String(p.parameter));
    return raw.filter(isValidMeasuredParameter);
  }, [overview, paramStats]);

  const selectedParamStats = useMemo(() => {
    return (paramStats?.parameters ?? []).find((p: any) => p.parameter === selectedParam) ?? null;
  }, [paramStats, selectedParam]);

  const all31Districts = useMemo<Array<Record<string, any>>>(() => {
    if (Array.isArray(districts?.all_31_districts) && districts.all_31_districts.length > 0) {
      return districts.all_31_districts;
    }
    return [...(districts?.districts ?? [])].sort(
      (a, b) => Number(b.observation_count ?? 0) - Number(a.observation_count ?? 0)
    );
  }, [districts]);

  const filteredStatRows = useMemo(() => {
    const rows: Array<Record<string, any>> = (paramStats?.parameters ?? []).filter((r: any) =>
      isValidMeasuredParameter(String(r.parameter ?? ''))
    );
    const q = statsSearch.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (r) =>
        String(r.parameter).toLowerCase().includes(q) ||
        formatParameterName(String(r.parameter)).toLowerCase().includes(q)
    );
  }, [paramStats, statsSearch]);

  const totalObservations = overview?.total_observations ?? dataQuality?.total_rows ?? 0;

  const availabilityRows = useMemo<Array<Record<string, any>>>(() => {
    const rawItems: Array<Record<string, any>> = Array.isArray(availabilityData?.items)
      ? availabilityData.items
      : (paramStats?.parameters ?? [])
          .filter((r: any) => isValidMeasuredParameter(String(r.parameter ?? '')))
          .map((r: any) => {
            const avail = Number(r.valid_count ?? 0);
            const miss = Number(r.missing_count ?? 0);
            const tot = avail + miss || totalObservations;
            const availPct = Number(r.valid_pct ?? (tot > 0 ? (avail / tot) * 100 : 0));
            return {
              parameter: r.parameter,
              display_name: r.display_name || formatParameterName(String(r.parameter)),
              unit: r.unit,
              total_observations: tot,
              available_count: avail,
              missing_count: miss,
              availability_pct: Number(availPct.toFixed(2)),
              missing_pct: Number((100 - availPct).toFixed(2)),
            };
          });

    const filtered = rawItems.filter((item) => {
      const q = availSearch.trim().toLowerCase();
      if (!q) return true;
      return (
        String(item.display_name || item.parameter).toLowerCase().includes(q) ||
        String(item.parameter).toLowerCase().includes(q)
      );
    });

    const sorted = [...filtered];
    if (availSort === 'most_available') {
      sorted.sort((a, b) => Number(b.available_count) - Number(a.available_count));
    } else if (availSort === 'most_missing') {
      sorted.sort((a, b) => Number(b.missing_count) - Number(a.missing_count));
    } else {
      sorted.sort((a, b) =>
        String(a.display_name || a.parameter).localeCompare(String(b.display_name || b.parameter))
      );
    }
    return sorted;
  }, [availabilityData, paramStats, totalObservations, availSearch, availSort]);

  if (loading && !overview) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-600">
        Loading Karnataka water-quality analytics...
      </div>
    );
  }

  if (error && !overview) {
    return (
      <div className="flex flex-col items-center justify-center gap-3 rounded-xl border border-red-200 bg-red-50 p-6 text-center text-sm text-red-700">
        <AlertTriangle className="h-6 w-6 text-red-600" />
        <p className="font-medium">{error}</p>
        <button
          type="button"
          onClick={loadAll}
          className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-700"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry Analytics
        </button>
      </div>
    );
  }

  const totalParamsCount = availableParameters.length || overview?.numeric_columns_count || 0;
  const totalColumnsCount = overview?.total_columns ?? schema?.total_columns ?? dataQuality?.total_columns ?? 0;
  const representedDistricts = overview?.represented_districts ?? districts?.represented_districts_count ?? 0;
  const gwCount = overview?.water_types?.Groundwater ?? 0;
  const swCount = overview?.water_types?.['Surface water'] ?? 0;
  const suspendedCount = overview?.water_types?.['Suspended sediments'] ?? 0;
  const missingCellsCount = overview?.total_missing_cells ?? schema?.total_missing_cells ?? 0;
  const duplicateRowsCount = overview?.duplicate_rows ?? dataQuality?.exact_duplicate_rows ?? 0;
  const uniqueStationsCount = overview?.unique_stations ?? dataQuality?.unique_station_names ?? 0;

  const gwVsSwData = [
    {
      name: 'Groundwater',
      count: gwCount,
      pct: gwCount + swCount > 0 ? ((gwCount / (gwCount + swCount)) * 100).toFixed(1) : '0.0',
    },
    {
      name: 'Surface water',
      count: swCount,
      pct: gwCount + swCount > 0 ? ((swCount / (gwCount + swCount)) * 100).toFixed(1) : '0.0',
    },
  ];

  const agencyItems: Array<{ agency: string; observation_count: number; share_pct: number }> =
    agencies?.items ?? [];
  const histBins: Array<{ label?: string; count: number }> = histogram?.histogram ?? [];
  const waterUseCats: Array<Record<string, any>> = waterUseSummary?.categories ?? [];
  const concernItems: Array<Record<string, any>> = concernsData?.items ?? [];
  const topConcernBars = concernItems
    .filter((c) => c.criteria_configured && Number(c.exceeded_count) > 0)
    .slice(0, 10)
    .map((c) => ({
      name: c.parameter,
      exceeded_pct: c.exceedance_pct,
      exceeded_count: c.exceeded_count,
      assessed_count: c.assessed_count,
    }));

  return (
    <ChartErrorBoundary title="Analytics Dashboard">
      <div className="space-y-6">
        {/* Header Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900">
              <BarChart3 className="h-5 w-5 text-blue-600" />
              Karnataka Water Quality Analytics
            </h2>
            <p className="text-xs text-slate-600">
              Plain-language summary of the active Karnataka dataset &bull; Dataset v
              {overview?.dataset_version ?? datasetVersion} ({totalColumnsCount} total columns, {totalParamsCount} measured parameters)
              {overview?.last_sync_at ? ` • Last updated ${new Date(overview.last_sync_at).toLocaleString()}` : ''}
            </p>
          </div>
          <button
            type="button"
            onClick={loadAll}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh Analytics
          </button>
        </div>

        {/* 1. OVERVIEW & DATA QUALITY */}
        <section className="space-y-3">
          <div>
            <h3 className="text-base font-bold text-slate-900">Dataset Overview &amp; Data Quality</h3>
            <p className="text-xs text-slate-500">
              Key counts from the currently active dataset.{' '}
              {dataQuality?.handling_policy ?? 'Missing values are preserved as blank and never replaced with zero.'}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Total Observations</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">{totalObservations.toLocaleString()}</div>
              <div className="mt-1 text-[11px] text-slate-500">Water-quality monitoring records</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Water-Quality Parameters</div>
              <div className="mt-1 text-2xl font-bold text-blue-700">{totalParamsCount}</div>
              <div className="mt-1 text-[11px] text-slate-500">Measured numeric parameters</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Districts Represented</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">{representedDistricts} / 31</div>
              <div className="mt-1 text-[11px] text-slate-500">2 districts have no observations yet</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Water-Quality Stations</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">{uniqueStationsCount.toLocaleString()}</div>
              <div className="mt-1 text-[11px] text-slate-500">Distinct recorded station names</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Groundwater Observations</div>
              <div className="mt-1 text-2xl font-bold text-teal-700">{gwCount.toLocaleString()}</div>
              <div className="mt-1 text-[11px] text-slate-500">Borewells, dug wells &amp; piezometers</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Surface-Water Observations</div>
              <div className="mt-1 text-2xl font-bold text-sky-700">{swCount.toLocaleString()}</div>
              <div className="mt-1 text-[11px] text-slate-500">Rivers, lakes, reservoirs &amp; tanks</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Missing Measurements</div>
              <div className="mt-1 text-2xl font-bold text-amber-700">{missingCellsCount.toLocaleString()}</div>
              <div className="mt-1 text-[11px] text-slate-500">
                Blank cells across {totalColumnsCount} columns (never set to 0)
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium text-slate-500">Duplicate Records</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">{duplicateRowsCount}</div>
              <div className="mt-1 text-[11px] text-slate-500">Exact identical rows across all columns</div>
            </div>
          </div>
        </section>

        {/* 2. WATER QUALITY DATA DISTRIBUTION (31 Districts, GW vs SW, Monitoring Agency) */}
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h3 className="text-base font-bold text-slate-900">Water Quality Data Distribution</h3>
            <p className="text-xs text-slate-500">
              How monitoring observations are spread across all 31 Karnataka districts, water types, and agencies.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <ChartErrorBoundary title="District Distribution Chart">
              <div>
                <h4 className="mb-1 text-sm font-semibold text-slate-800">
                  Observations Across All 31 Karnataka Districts (Highest to Lowest)
                </h4>
                <p className="mb-2 text-[11px] text-slate-500">
                  Chikkaballapura and Vijayanagara currently have 0 observations in the dataset.
                </p>
                <div className="h-[520px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={all31Districts} layout="vertical" margin={{ left: 10, right: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis type="number" tick={{ fontSize: 10 }} />
                      <YAxis type="category" dataKey="district" width={125} tick={{ fontSize: 10 }} interval={0} />
                      <Tooltip />
                      <Bar dataKey="observation_count" name="Observations" fill="#2563eb" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </ChartErrorBoundary>

            <div className="space-y-6">
              <ChartErrorBoundary title="Groundwater vs Surface Water Chart">
                <div>
                  <h4 className="mb-1 text-sm font-semibold text-slate-800">Groundwater vs Surface Water</h4>
                  <p className="mb-2 text-[11px] text-slate-500">
                    Excludes {suspendedCount} suspended-sediment observations so groundwater and surface water are compared clearly.
                  </p>
                  <div className="h-56 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={gwVsSwData}
                          dataKey="count"
                          nameKey="name"
                          innerRadius={48}
                          outerRadius={78}
                          label={(e: any) => `${e.name}: ${e.count} (${e.pct}%)`}
                        >
                          <Cell fill="#0d9488" />
                          <Cell fill="#2563eb" />
                        </Pie>
                        <Tooltip />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </ChartErrorBoundary>

              <ChartErrorBoundary title="Monitoring Agency Chart">
                <div>
                  <h4 className="mb-1 text-sm font-semibold text-slate-800">Water Monitoring Agency Distribution</h4>
                  <div className="h-44 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={agencyItems}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey="agency" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 10 }} />
                        <Tooltip />
                        <Bar dataKey="observation_count" name="Observations" fill="#0284c7" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </ChartErrorBoundary>
            </div>
          </div>
        </section>

        {/* 4. WATER QUALITY DATA AVAILABILITY */}
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
                <Database className="h-5 w-5 text-teal-600" />
                Water Quality Data Availability
              </h3>
              <p className="mt-1 text-xs text-slate-600">
                {availabilityData?.explanation ??
                  'Not every monitoring station has measurements for every water-quality parameter. Missing measurements mean that the parameter was not recorded or is unavailable in the dataset.'}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="text"
                value={availSearch}
                onChange={(e) => setAvailSearch(e.target.value)}
                placeholder="Search parameter..."
                aria-label="Search data availability parameter"
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              />
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs">
                {[
                  { id: 'most_available', label: 'Most Available' },
                  { id: 'most_missing', label: 'Most Missing' },
                  { id: 'alpha', label: 'A–Z' },
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setAvailSort(opt.id as typeof availSort)}
                    className={`rounded-md px-2.5 py-1 ${
                      availSort === opt.id ? 'bg-white font-semibold text-blue-700 shadow-sm' : 'text-slate-600'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <ChartErrorBoundary title="Water Quality Data Availability Chart">
            {availabilityRows.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-500">No matching water-quality parameters found.</div>
            ) : (
              <div className="max-h-[440px] overflow-y-auto rounded-lg border border-slate-100 p-2">
                <div style={{ height: `${Math.max(260, availabilityRows.length * 26)}px`, width: '100%' }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={availabilityRows} layout="vertical" margin={{ left: 10, right: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 10 }} />
                      <YAxis
                        type="category"
                        dataKey="display_name"
                        width={220}
                        tick={{ fontSize: 10 }}
                        interval={0}
                      />
                      <Tooltip
                        formatter={(value: any, name: string, props: any) => {
                          const p = props?.payload;
                          if (!p) return [value, name];
                          if (name === 'Available (%)') {
                            return [`${value}% (${Number(p.available_count).toLocaleString()} records)`, name];
                          }
                          return [`${value}% (${Number(p.missing_count).toLocaleString()} missing)`, name];
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="availability_pct" stackId="avail" name="Available (%)" fill="#0d9488" />
                      <Bar dataKey="missing_pct" stackId="avail" name="Missing (%)" fill="#cbd5e1" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </ChartErrorBoundary>

          {availabilityRows.length > 0 && (
            <div className="max-h-64 overflow-auto rounded-lg border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="sticky top-0 bg-slate-50 text-left text-slate-600">
                  <tr>
                    <th className="px-3 py-2">Parameter</th>
                    <th className="px-3 py-2 text-right">Available Measurements</th>
                    <th className="px-3 py-2 text-right">Missing Measurements</th>
                    <th className="px-3 py-2 text-right">Availability %</th>
                    <th className="px-3 py-2 text-right">Missing %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {availabilityRows.map((row) => (
                    <tr key={row.parameter} className="hover:bg-slate-50">
                      <td className="px-3 py-1.5 font-medium text-slate-800">{row.display_name}</td>
                      <td className="px-3 py-1.5 text-right font-mono text-teal-700">
                        {Number(row.available_count).toLocaleString()}
                      </td>
                      <td className="px-3 py-1.5 text-right font-mono text-slate-600">
                        {Number(row.missing_count).toLocaleString()}
                      </td>
                      <td className="px-3 py-1.5 text-right font-mono font-semibold text-teal-700">
                        {row.availability_pct}%
                      </td>
                      <td className="px-3 py-1.5 text-right font-mono text-amber-700">{row.missing_pct}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* 5. FREQUENTLY REPORTED WATER QUALITY CONCERNS */}
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
                <AlertCircle className="h-5 w-5 text-red-600" />
                Frequently Reported Water Quality Concerns
              </h3>
              <p className="mt-1 text-xs text-slate-500">
                Parameters most frequently exceeding configured standards, calculated strictly from observations with actual measurements.
              </p>
            </div>
            <div className="inline-flex flex-wrap rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs">
              {CONCERN_CATEGORIES.map((c) => (
                <button
                  key={c.key}
                  type="button"
                  onClick={() => setConcernCategory(c.key)}
                  className={`rounded-md px-2.5 py-1 ${
                    concernCategory === c.key ? 'bg-white font-semibold text-blue-700 shadow-sm' : 'text-slate-600'
                  }`}
                >
                  {c.label}
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950 space-y-1">
            <div>
              <strong>How to read this:</strong> Percentages show how often a parameter exceeds configured criteria{' '}
              <em>among stations where it was actually measured</em> (<code>exceeded / assessed</code>). High
              exceedance percentages on partial-coverage parameters reflect only the tested subset—never all
              monitoring sources across Karnataka. Unmeasured records and unconfigured criteria are counted
              separately under Insufficient / Missing Data.
            </div>
            {concernsData?.domestic_proxy_disclaimer && (
              <div>
                <strong>Domestic Criteria Basis:</strong> {concernsData.domestic_proxy_disclaimer}
              </div>
            )}
            {concernsData?.regulatory_use_status && (
              <div className="text-[11px] text-amber-900">
                <strong>Regulatory Status:</strong> {concernsData.regulatory_use_status}
              </div>
            )}
          </div>

          {concernsLoading ? (
            <div className="py-8 text-center text-xs text-slate-500">Evaluating configured criteria across observations...</div>
          ) : concernItems.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500">No parameter concern data available for this category.</div>
          ) : (
            <>
              {topConcernBars.length > 0 && (
                <ChartErrorBoundary title="Water Quality Concerns Chart">
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={topConcernBars} layout="vertical" margin={{ left: 10, right: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 10 }} />
                        <YAxis type="category" dataKey="name" width={190} tick={{ fontSize: 10 }} interval={0} />
                        <Tooltip
                          formatter={(val: any, _name: string, props: any) => [
                            `${val}% (${props?.payload?.exceeded_count?.toLocaleString()} of ${props?.payload?.assessed_count?.toLocaleString()} assessed)`,
                            'Exceeding Criteria',
                          ]}
                        />
                        <Bar dataKey="exceeded_pct" name="Exceeding (% of assessed)" fill="#dc2626" radius={[0, 4, 4, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </ChartErrorBoundary>
              )}

              <div className="max-h-80 overflow-auto rounded-lg border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="sticky top-0 bg-slate-50 text-left text-slate-600">
                    <tr>
                      <th className="px-3 py-2">Parameter</th>
                      <th className="px-3 py-2 text-right">Assessed</th>
                      <th className="px-3 py-2 text-right">Exceeding Criteria</th>
                      <th className="px-3 py-2 text-right">Meeting Criteria</th>
                      <th className="px-3 py-2 text-right">Insufficient / Missing</th>
                      <th className="px-3 py-2 text-right">% Exceeding (of Assessed)</th>
                      <th className="px-3 py-2">Applicable Standard / Provenance</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {concernItems.map((c) => (
                      <tr key={c.parameter_column + c.parameter} className="hover:bg-slate-50">
                        <td className="px-3 py-2 font-medium text-slate-900">{c.parameter}</td>
                        <td className="px-3 py-2 text-right font-mono">
                          {Number(c.assessed_count).toLocaleString()} / {Number(c.total_observations).toLocaleString()}
                        </td>
                        <td className="px-3 py-2 text-right font-mono font-semibold text-red-700">
                          {c.criteria_configured ? Number(c.exceeded_count).toLocaleString() : '—'}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-emerald-700">
                          {c.criteria_configured ? Number(c.meeting_count).toLocaleString() : '—'}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-slate-500">
                          {Number(c.insufficient_data_count).toLocaleString()}
                        </td>
                        <td className="px-3 py-2 text-right font-mono font-semibold">
                          {c.criteria_configured ? (
                            <span className={Number(c.exceedance_pct) > 0 ? 'text-red-700' : 'text-emerald-700'}>
                              {c.exceedance_pct}%
                            </span>
                          ) : (
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">
                              Criteria not configured
                            </span>
                          )}
                        </td>
                        <td className="max-w-xs px-3 py-2 text-[11px] text-slate-600">
                          {c.criteria_provenance}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>

        {/* 6. INDIVIDUAL WATER QUALITY PARAMETER STATISTICS */}
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-base font-bold text-slate-900">Water Quality Parameters</h3>
              <p className="text-xs text-slate-500">
                Choose any measured water-quality parameter to view its range, typical value (median), average, missing count, recorded zeros, and distribution.
              </p>
            </div>
            <select
              aria-label="Select water quality parameter"
              value={selectedParam}
              onChange={(e) => setSelectedParam(e.target.value)}
              className="max-w-sm rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800"
            >
              {availableParameters.map((p) => (
                <option key={p} value={p}>
                  {formatParameterName(p)}
                </option>
              ))}
            </select>
          </div>

          {selectedParam && (
            <div className="rounded-lg border border-blue-100 bg-blue-50/70 p-3 text-xs text-blue-950">
              <div className="flex items-start gap-2">
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
                <div>
                  <strong>{formatParameterName(selectedParam)}</strong>
                  {selectedParamStats?.unit ? ` (Unit: ${selectedParamStats.unit})` : ''} —{' '}
                  {getParameterExplanation(selectedParam)}
                </div>
              </div>
            </div>
          )}

          {selectedParamStats?.data_quality_note && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
              <div className="flex items-start gap-2">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                <div>
                  <strong>Data &amp; Extreme-Value Transparency:</strong> {selectedParamStats.data_quality_note}
                </div>
              </div>
            </div>
          )}

          {selectedParamStats && (
            <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-6">
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-slate-500">Minimum</div>
                <div className="mt-1 font-mono text-sm font-bold text-slate-900">{formatNum(selectedParamStats.min)}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-slate-500">Average (Mean)</div>
                <div className="mt-1 font-mono text-sm font-bold text-slate-900">{formatNum(selectedParamStats.mean)}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-slate-500">Median (Typical)</div>
                <div className="mt-1 font-mono text-sm font-bold text-slate-900">{formatNum(selectedParamStats.median)}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-slate-500">Maximum</div>
                <div className="mt-1 font-mono text-sm font-bold text-slate-900">{formatNum(selectedParamStats.max)}</div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-slate-500">Valid / Missing</div>
                <div className="mt-1 font-mono text-sm font-bold text-slate-900">
                  {Number(selectedParamStats.valid_count).toLocaleString()} /{' '}
                  {Number(selectedParamStats.missing_count).toLocaleString()}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-slate-500">Recorded Zeros</div>
                <div className="mt-1 font-mono text-sm font-bold text-slate-900">
                  {Number(selectedParamStats.zero_count).toLocaleString()}
                </div>
              </div>
            </div>
          )}

          <ChartErrorBoundary title="Parameter Histogram">
            {histBins.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-500">
                Not enough valid measurements to plot a distribution for this parameter.
              </div>
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={histBins}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="label" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Observations" fill="#0d9488" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </ChartErrorBoundary>

          {/* Detailed Descriptive Statistics */}
          <div className="border-t border-slate-100 pt-4">
            <h4 className="text-sm font-bold text-slate-900">Detailed Descriptive Statistics</h4>
            <p className="mb-2 text-xs text-slate-500">
              Complete summary across all {filteredStatRows.length} measured water-quality parameters (missing values preserved; zeros counted separately; extreme values retained transparently).
            </p>
            <details className="rounded-lg border border-slate-200 p-3">
              <summary className="flex cursor-pointer items-center justify-between text-xs font-semibold text-slate-800">
                <span>View All Parameter Statistics ({filteredStatRows.length} measured parameters)</span>
                <ChevronDown className="h-4 w-4 text-slate-500" />
              </summary>
              <div className="mt-3 space-y-2">
                <input
                  type="text"
                  value={statsSearch}
                  onChange={(e) => setStatsSearch(e.target.value)}
                  placeholder="Filter parameter name..."
                  className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                />
                <div className="max-h-72 overflow-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="sticky top-0 bg-slate-50 text-left text-slate-600">
                      <tr>
                        <th className="px-2 py-1.5">Parameter</th>
                        <th className="px-2 py-1.5 text-right">Valid</th>
                        <th className="px-2 py-1.5 text-right">Valid %</th>
                        <th className="px-2 py-1.5 text-right">Missing</th>
                        <th className="px-2 py-1.5 text-right">Zeros</th>
                        <th className="px-2 py-1.5 text-right">Mean</th>
                        <th className="px-2 py-1.5 text-right">Median</th>
                        <th className="px-2 py-1.5 text-right">Std</th>
                        <th className="px-2 py-1.5 text-right">Min</th>
                        <th className="px-2 py-1.5 text-right">Q1</th>
                        <th className="px-2 py-1.5 text-right">Q3</th>
                        <th className="px-2 py-1.5 text-right">Max</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredStatRows.map((r) => (
                        <tr key={r.parameter} className="hover:bg-slate-50">
                          <td className="whitespace-nowrap px-2 py-1.5 font-medium text-slate-800">
                            <span>{r.display_name || formatParameterName(String(r.parameter))}</span>
                            {r.parameter === 'Electric Conductivity (mS/cm)' && (
                              <span
                                className="ml-1.5 rounded bg-blue-100 px-1 py-0.5 text-[10px] font-medium text-blue-800"
                                title={r.data_quality_note || 'Unit requires verification; retained unmerged'}
                              >
                                Unit review
                              </span>
                            )}
                            {r.extreme_skew && (
                              <span
                                className="ml-1.5 rounded bg-amber-100 px-1 py-0.5 text-[10px] font-medium text-amber-800"
                                title={r.data_quality_note || 'Contains extreme high values retained without deletion'}
                              >
                                Extreme values
                              </span>
                            )}
                          </td>
                          <td className="px-2 py-1.5 text-right font-mono">{r.valid_count}</td>
                          <td className="px-2 py-1.5 text-right font-mono">{r.valid_pct}%</td>
                          <td className="px-2 py-1.5 text-right font-mono">{r.missing_count}</td>
                          <td className="px-2 py-1.5 text-right font-mono">{r.zero_count}</td>
                          <td className="px-2 py-1.5 text-right font-mono">{formatNum(r.mean)}</td>
                          <td className="px-2 py-1.5 text-right font-mono">{formatNum(r.median)}</td>
                          <td className="px-2 py-1.5 text-right font-mono">{formatNum(r.std)}</td>
                          <td className="px-2 py-1.5 text-right font-mono">{formatNum(r.min)}</td>
                          <td className="px-2 py-1.5 text-right font-mono">{formatNum(r.q1)}</td>
                          <td className="px-2 py-1.5 text-right font-mono">{formatNum(r.q3)}</td>
                          <td className="px-2 py-1.5 text-right font-mono">{formatNum(r.max)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </details>
          </div>
        </section>

        {/* 7. FOUR INDEPENDENT WATER-USE CATEGORIES */}
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h3 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <ShieldCheck className="h-5 w-5 text-emerald-600" />
              Understanding Water Quality Across Four Independent Uses
            </h3>
            <p className="text-xs text-slate-500">
              Each water-use category is evaluated independently. Meeting configured criteria does not guarantee full safety when key parameters are missing. Domestic Non-Drinking uses Irrigation_Limit_or_Guidance as a project-configured proxy (not an official domestic standard).
            </p>
          </div>

          <ChartErrorBoundary title="Water-Use Categories Chart">
            {waterUseCats.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-500">Water-use summary unavailable.</div>
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={waterUseCats}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="category_label" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="Meets configured criteria" stackId="a" fill="#16a34a" />
                    <Bar dataKey="Exceeds configured criteria" stackId="a" fill="#dc2626" />
                    <Bar dataKey="Insufficient data" stackId="a" fill="#eab308" />
                    <Bar dataKey="Criteria not configured" stackId="a" fill="#64748b" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </ChartErrorBoundary>
        </section>
      </div>
    </ChartErrorBoundary>
  );
};
