import React, { useState } from 'react';
import {
  BarChart3,
  ChevronDown,
  ChevronUp,
  Compass,
  Droplets,
  Lock,
  Map,
  ShieldCheck,
  Table2,
} from 'lucide-react';
import type { MapSourcesResponse } from '../types/map';
import { AnalyticsPage } from './AnalyticsPage';

type NavTarget = 'home' | 'map' | 'alternatives' | 'purification' | 'datasets' | 'login' | 'users';

interface HomeDashboardPageProps {
  data: MapSourcesResponse | null;
  isAdmin: boolean;
  syncTrigger: number;
  onNavigate: (page: NavTarget) => void;
}

export const HomeDashboardPage: React.FC<HomeDashboardPageProps> = ({
  data,
  isAdmin,
  syncTrigger,
  onNavigate,
}) => {
  const [showAnalytics, setShowAnalytics] = useState(false);

  const groundwaterCount = data
    ? data.items.filter((i) => i.water_type.toLowerCase().includes('ground')).length
    : 0;
  const surfaceCount = data
    ? data.items.filter((i) => i.water_type.toLowerCase().includes('surface')).length
    : 0;
  const criteriaMetCount = data
    ? data.items.filter((i) => i.category_statuses.drinking_water === 'Meets configured criteria').length
    : 0;
  const districtsCoveredCount = data
    ? new Set(data.items.map((i) => i.district?.trim()).filter(Boolean)).size
    : 0;

  return (
    <div className="space-y-6">
      {/* Navy-Blue Hero Banner */}
      <section className="rounded-2xl bg-[#0f294a] px-6 py-7 text-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="max-w-3xl space-y-3">
            <span className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3.5 py-1.5 text-sm font-semibold text-white sm:text-base">
              <ShieldCheck className="h-4 w-4 shrink-0 text-blue-200" />
              AquaSense AI &mdash; Karnataka Water Quality Monitoring
            </span>
            <p className="text-lg font-semibold tracking-tight text-blue-50 sm:text-xl">
              Explore water quality across Karnataka.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onNavigate('map')}
              className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-[#0f294a] shadow-sm hover:bg-blue-50"
            >
              <Map className="h-4 w-4" />
              Explore Water Map
            </button>
            <button
              type="button"
              onClick={() => onNavigate('purification')}
              className="inline-flex items-center gap-2 rounded-lg border border-blue-300/40 bg-blue-900/40 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-900/60"
            >
              <Droplets className="h-4 w-4" />
              Water Purification
            </button>
          </div>
        </div>
      </section>

      {/* Live Dataset KPI Summary (4 Cards in a Single Row) */}
      {data && (
        <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Total Observations</div>
            <div className="mt-1 text-2xl font-bold text-[#0f294a]">
              {data.total_observations.toLocaleString()}
            </div>
            <div className="mt-1 text-[11px] text-slate-500">
              Groundwater: {groundwaterCount.toLocaleString()} &bull; Surface: {surfaceCount.toLocaleString()}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Unique Water Sources</div>
            <div className="mt-1 text-2xl font-bold text-[#0f294a]">
              {data.unique_composite_sources.toLocaleString()}
            </div>
            <div className="mt-1 text-[11px] text-slate-500">
              Mapped markers: {data.map_sources_count.toLocaleString()}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Criteria Met</div>
            <div className="mt-1 text-2xl font-bold text-emerald-700">
              {criteriaMetCount.toLocaleString()}
            </div>
            <div className="mt-1 text-[11px] text-slate-500">
              Drinking-water screening
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Districts Covered</div>
            <div className="mt-1 text-2xl font-bold text-blue-700">
              {districtsCoveredCount.toLocaleString()}
            </div>
            <div className="mt-1 text-[11px] text-slate-500">
              Dataset v{data.dataset_version} &bull; Live sync active
            </div>
          </div>
        </section>
      )}

      {/* Navigation Feature Cards (3-Column Grid) */}
      <section className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        <button
          type="button"
          onClick={() => onNavigate('map')}
          className="flex flex-col items-start rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-blue-400 hover:shadow"
        >
          <div className="rounded-lg bg-blue-50 p-2.5 text-[#0f294a]">
            <Map className="h-5 w-5" />
          </div>
          <h3 className="mt-3 text-base font-bold text-slate-900">Karnataka Water Map</h3>
          <p className="mt-1 text-xs text-slate-600">
            Explore water sources across Karnataka.
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('alternatives')}
          className="flex flex-col items-start rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-blue-400 hover:shadow"
        >
          <div className="rounded-lg bg-emerald-50 p-2.5 text-emerald-700">
            <Compass className="h-5 w-5" />
          </div>
          <h3 className="mt-3 text-base font-bold text-slate-900">Alternative Water Sources</h3>
          <p className="mt-1 text-xs text-slate-600">
            Find better nearby sources.
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('purification')}
          className="flex flex-col items-start rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-blue-400 hover:shadow"
        >
          <div className="rounded-lg bg-cyan-50 p-2.5 text-cyan-800">
            <Droplets className="h-5 w-5" />
          </div>
          <h3 className="mt-3 text-base font-bold text-slate-900">Water Purification</h3>
          <p className="mt-1 text-xs text-slate-600">
            View treatment recommendations.
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('datasets')}
          className="flex flex-col items-start rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-blue-400 hover:shadow"
        >
          <div className="rounded-lg bg-slate-100 p-2.5 text-slate-700">
            <Table2 className="h-5 w-5" />
          </div>
          <h3 className="mt-3 text-base font-bold text-slate-900">Datasets</h3>
          <p className="mt-1 text-xs text-slate-600">
            Explore water-quality data.
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate(isAdmin ? 'users' : 'login')}
          className="flex flex-col items-start rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-blue-400 hover:shadow"
        >
          <div className="rounded-lg bg-amber-50 p-2.5 text-amber-700">
            <Lock className="h-5 w-5" />
          </div>
          <h3 className="mt-3 text-base font-bold text-slate-900">
            Authorized Administration
          </h3>
          <p className="mt-1 text-xs text-slate-600">
            Manage datasets and monitor updates.
          </p>
        </button>

        <button
          type="button"
          onClick={() => setShowAnalytics((v) => !v)}
          aria-expanded={showAnalytics}
          className="flex flex-col items-start rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:border-blue-400 hover:shadow"
        >
          <div className="rounded-lg bg-indigo-50 p-2.5 text-indigo-700">
            <BarChart3 className="h-5 w-5" />
          </div>
          <div className="mt-3 flex w-full items-center justify-between">
            <h3 className="text-base font-bold text-slate-900">Statewide Analytics Overview</h3>
            {showAnalytics ? (
              <ChevronUp className="h-4 w-4 text-slate-500" />
            ) : (
              <ChevronDown className="h-4 w-4 text-slate-500" />
            )}
          </div>
          <p className="mt-1 text-xs text-slate-600">
            Explore district coverage and water-quality trends.
          </p>
        </button>
      </section>

      {/* Expandable Analytics Overview */}
      {showAnalytics && data && (
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <AnalyticsPage datasetVersion={data.dataset_version} syncTrigger={syncTrigger} />
        </section>
      )}
    </div>
  );
};
