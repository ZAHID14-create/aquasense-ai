import React from 'react';
import { LocateFixed, RotateCcw, Search } from 'lucide-react';
import type { AssessmentStatus, WaterUseCategoryKey } from '../types/map';
import { CATEGORY_LABELS } from '../utils/mapHelpers';

interface MapFiltersBarProps {
  search: string;
  onSearchChange: (val: string) => void;
  district: string;
  onDistrictChange: (val: string) => void;
  districts: string[];
  waterType: string;
  onWaterTypeChange: (val: string) => void;
  waterTypes: string[];
  agency: string;
  onAgencyChange: (val: string) => void;
  agencies: string[];
  category: WaterUseCategoryKey;
  onCategoryChange: (val: WaterUseCategoryKey) => void;
  statusFilter: string;
  onStatusFilterChange: (val: string) => void;
  onReset: () => void;
  onFitKarnataka: () => void;
}

const STATUS_OPTIONS: AssessmentStatus[] = [
  'Meets configured criteria',
  'Exceeds configured criteria',
  'Insufficient data',
  'Criteria not configured',
];

export const MapFiltersBar: React.FC<MapFiltersBarProps> = ({
  search,
  onSearchChange,
  district,
  onDistrictChange,
  districts,
  waterType,
  onWaterTypeChange,
  waterTypes,
  agency,
  onAgencyChange,
  agencies,
  category,
  onCategoryChange,
  statusFilter,
  onStatusFilterChange,
  onReset,
  onFitKarnataka,
}) => {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
        {/* Search */}
        <div className="xl:col-span-2">
          <label htmlFor="map-search" className="mb-1 block text-xs font-medium text-slate-600">
            Search Station or Source ID
          </label>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
            <input
              id="map-search"
              type="text"
              value={search}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="e.g. Begur, KA-GW-..."
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-8 pr-3 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>
        </div>

        {/* District */}
        <div>
          <label htmlFor="filter-district" className="mb-1 block text-xs font-medium text-slate-600">
            District
          </label>
          <select
            id="filter-district"
            value={district}
            onChange={(e) => onDistrictChange(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Districts ({districts.length})</option>
            {districts.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </div>

        {/* Water Type */}
        <div>
          <label htmlFor="filter-water-type" className="mb-1 block text-xs font-medium text-slate-600">
            Water Type
          </label>
          <select
            id="filter-water-type"
            value={waterType}
            onChange={(e) => onWaterTypeChange(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Water Types</option>
            {waterTypes.map((wt) => (
              <option key={wt} value={wt}>
                {wt}
              </option>
            ))}
          </select>
        </div>

        {/* Agency */}
        <div>
          <label htmlFor="filter-agency" className="mb-1 block text-xs font-medium text-slate-600">
            Agency
          </label>
          <select
            id="filter-agency"
            value={agency}
            onChange={(e) => onAgencyChange(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Agencies</option>
            {agencies.map((ag) => (
              <option key={ag} value={ag}>
                {ag}
              </option>
            ))}
          </select>
        </div>

        {/* Water-Use Category */}
        <div>
          <label htmlFor="filter-category" className="mb-1 block text-xs font-medium text-slate-600">
            Water-Use Category
          </label>
          <select
            id="filter-category"
            value={category}
            onChange={(e) => onCategoryChange(e.target.value as WaterUseCategoryKey)}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm font-medium text-slate-900 focus:border-blue-500 focus:outline-none"
          >
            {(Object.keys(CATEGORY_LABELS) as WaterUseCategoryKey[]).map((key) => (
              <option key={key} value={key}>
                {CATEGORY_LABELS[key]}
              </option>
            ))}
          </select>
        </div>

        {/* Assessment Status */}
        <div>
          <label htmlFor="filter-status" className="mb-1 block text-xs font-medium text-slate-600">
            Assessment Status
          </label>
          <select
            id="filter-status"
            value={statusFilter}
            onChange={(e) => onStatusFilterChange(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Statuses</option>
            {STATUS_OPTIONS.map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
        <button
          type="button"
          onClick={onFitKarnataka}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <LocateFixed className="h-3.5 w-3.5" />
          Fit to Karnataka
        </button>
        <button
          type="button"
          onClick={onReset}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-200"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Reset Filters
        </button>
      </div>
    </section>
  );
};
