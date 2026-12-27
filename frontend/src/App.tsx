import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  ArchiveRestore,
  Compass,
  Database,
  Droplets,
  Home,
  LogIn,
  LogOut,
  Map,
  RefreshCw,
  Table2,
  Users,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { AdminAuditBackupsPage } from './components/AdminAuditBackupsPage';
import { AlternativeSourcesPage } from './components/AlternativeSourcesPage';
import { DatasetManagementPage } from './components/DatasetManagementPage';
import { HomeDashboardPage } from './components/HomeDashboardPage';
import { KarnatakaMap } from './components/KarnatakaMap';
import { LoginPage } from './components/LoginPage';
import { MapFiltersBar } from './components/MapFiltersBar';
import { SourceInspectionPanel } from './components/SourceInspectionPanel';
import { UserManagementPage } from './components/UserManagementPage';
import { WaterPurificationPage } from './components/WaterPurificationPage';
import { authAxios, AuthProvider, formatRoleLabel, useAuth } from './context/AuthContext';
import {
  fetchMapSources,
  subscribeToDataEvents,
  type DistrictSummaryItem,
} from './services/api';
import { buildDistrictOptions } from './utils/mapHelpers';
import type { MapSourceItem, MapSourcesResponse, WaterUseCategoryKey } from './types/map';

type PageKey = 'home' | 'map' | 'alternatives' | 'purification' | 'datasets' | 'users' | 'admin' | 'login';

function AppShell() {
  const { user, logout, isAdmin, isEditorOrAdmin } = useAuth();
  const [activePage, setActivePage] = useState<PageKey>('home');
  const [data, setData] = useState<MapSourcesResponse | null>(null);
  const [backendDistricts, setBackendDistricts] = useState<DistrictSummaryItem[]>([]);
  const [purificationVersion, setPurificationVersion] = useState<number | null>(null);
  const [syncTrigger, setSyncTrigger] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [sseConnected, setSseConnected] = useState<boolean>(false);

  // Filters
  const [search, setSearch] = useState<string>('');
  const [district, setDistrict] = useState<string>('');
  const [waterType, setWaterType] = useState<string>('');
  const [agency, setAgency] = useState<string>('');
  const [category, setCategory] = useState<WaterUseCategoryKey>('drinking_water');
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [selectedSource, setSelectedSource] = useState<MapSourceItem | null>(null);
  const [fitTrigger, setFitTrigger] = useState<number>(0);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, dataStatus, distList] = await Promise.all([
        fetchMapSources(),
        authAxios
          .get<{ datasets?: Array<{ dataset_key: string; version?: number }> }>('/data/status')
          .then((r) => r.data)
          .catch(() => null),
        authAxios
          .get<DistrictSummaryItem[]>('/water-quality/districts')
          .then((r) => r.data)
          .catch(() => [] as DistrictSummaryItem[]),
      ]);
      setData(res);
      const purDs = dataStatus?.datasets?.find((d) => d.dataset_key === 'purification_knowledge');
      if (purDs && typeof purDs.version === 'number') {
        setPurificationVersion(purDs.version);
      }
      setBackendDistricts(distList);
      setSelectedSource((prev) => {
        if (!prev) return null;
        return res.items.find((i) => i.source_id === prev.source_id) ?? null;
      });
    } catch {
      setError('Unable to reach the AquaSense AI backend API. Ensure FastAPI is running on port 8000.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
    const unsubscribe = subscribeToDataEvents(
      (eventType) => {
        setSyncTrigger((c) => c + 1);
        if (
          !eventType ||
          eventType === 'dataset_updated' ||
          eventType === 'map_updated' ||
          eventType === 'assessment_updated' ||
          eventType === 'reconnected_recovery'
        ) {
          loadData();
        } else {
          authAxios
            .get<{ datasets?: Array<{ dataset_key: string; version?: number }> }>('/data/status')
            .then((r) => {
              const purDs = r.data?.datasets?.find((d) => d.dataset_key === 'purification_knowledge');
              if (purDs && typeof purDs.version === 'number') {
                setPurificationVersion(purDs.version);
              }
            })
            .catch(() => {});
        }
      },
      (connected) => setSseConnected(connected)
    );
    return unsubscribe;
  }, [loadData]);

  const districts = useMemo(() => {
    const extra = [
      ...backendDistricts.map((d) => d.district),
      ...(data ? data.items.map((i) => i.district) : []),
    ];
    return buildDistrictOptions(extra);
  }, [backendDistricts, data]);

  const selectedDistrictHasZeroObservations = useMemo(() => {
    if (!district || !data) return false;
    return !data.items.some((i) => i.district === district);
  }, [district, data]);

  const waterTypes = useMemo(() => {
    if (!data) return [];
    return Array.from(new Set(data.items.map((i) => i.water_type))).sort();
  }, [data]);

  const agencies = useMemo(() => {
    if (!data) return [];
    return Array.from(new Set(data.items.map((i) => i.source_agency))).sort();
  }, [data]);

  const filteredSources = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return data.items.filter((item) => {
      if (district && item.district !== district) return false;
      if (waterType && item.water_type !== waterType) return false;
      if (agency && item.source_agency !== agency) return false;
      if (statusFilter && item.category_statuses[category] !== statusFilter) return false;
      if (q) {
        const matchStation = item.station.toLowerCase().includes(q);
        const matchId = item.source_id.toLowerCase().includes(q);
        if (!matchStation && !matchId) return false;
      }
      return true;
    });
  }, [data, search, district, waterType, agency, category, statusFilter]);

  const handleReset = () => {
    setSearch('');
    setDistrict('');
    setWaterType('');
    setAgency('');
    setStatusFilter('');
    setCategory('drinking_water');
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#142D4E]">
      {/* Top Header */}
      <header className="border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#142D4E] text-white">
              <Droplets className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight text-[#142D4E] sm:text-lg">
                AquaSense AI
              </h1>
              <p className="text-[11px] text-slate-500">
                Karnataka Water Quality Monitoring
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 text-xs">
            <nav aria-label="Primary Navigation" className="flex flex-wrap items-center gap-0.5 rounded-lg border border-slate-200 bg-slate-50 p-0.5">
              <button
                type="button"
                onClick={() => setActivePage('home')}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 font-medium transition ${
                  activePage === 'home' ? 'bg-white text-[#142D4E] shadow-sm' : 'text-slate-600 hover:text-[#142D4E]'
                }`}
              >
                <Home className="h-3.5 w-3.5" />
                Dashboard / Home
              </button>
              <button
                type="button"
                onClick={() => setActivePage('map')}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 font-medium transition ${
                  activePage === 'map' ? 'bg-white text-[#142D4E] shadow-sm' : 'text-slate-600 hover:text-[#142D4E]'
                }`}
              >
                <Map className="h-3.5 w-3.5" />
                Karnataka Water Map
              </button>
              <button
                type="button"
                onClick={() => setActivePage('alternatives')}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 font-medium transition ${
                  activePage === 'alternatives' ? 'bg-white text-[#142D4E] shadow-sm' : 'text-slate-600 hover:text-[#142D4E]'
                }`}
              >
                <Compass className="h-3.5 w-3.5" />
                Alternative Water Sources
              </button>
              <button
                type="button"
                onClick={() => setActivePage('purification')}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 font-medium transition ${
                  activePage === 'purification' ? 'bg-white text-[#142D4E] shadow-sm' : 'text-slate-600 hover:text-[#142D4E]'
                }`}
              >
                <Droplets className="h-3.5 w-3.5" />
                Water Purification
              </button>
              <button
                type="button"
                onClick={() => setActivePage('datasets')}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 font-medium transition ${
                  activePage === 'datasets' ? 'bg-white text-[#142D4E] shadow-sm' : 'text-slate-600 hover:text-[#142D4E]'
                }`}
              >
                <Table2 className="h-3.5 w-3.5" />
                Datasets
              </button>
              {isEditorOrAdmin && (
                <>
                  <button
                    type="button"
                    onClick={() => setActivePage('users')}
                    className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium ${
                      activePage === 'users' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <Users className="h-3.5 w-3.5" />
                    Users
                  </button>
                  <button
                    type="button"
                    onClick={() => setActivePage('admin')}
                    className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium ${
                      activePage === 'admin' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <ArchiveRestore className="h-3.5 w-3.5" />
                    Audit &amp; Backups
                  </button>
                </>
              )}
            </nav>
            <div className="flex items-center gap-2">
              {data && (
                <div
                  title={
                    purificationVersion !== null
                      ? `Water Quality v${data.dataset_version} • Purification v${purificationVersion}`
                      : `Dataset v${data.dataset_version}`
                  }
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-600"
                >
                  <Database className="h-3.5 w-3.5 text-[#142D4E]" />
                  <span>Dataset v{data.dataset_version}</span>
                </div>
              )}
              <div
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 ${
                  sseConnected
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                    : 'border-slate-200 bg-slate-50 text-slate-600'
                }`}
              >
                {sseConnected ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
                <span className="hidden sm:inline">{sseConnected ? 'System Live' : 'Standby'}</span>
              </div>
              {user ? (
                <div className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5">
                  <span className="font-medium text-[#142D4E]" title={user.email}>
                    {user.full_name || user.username}
                  </span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-[#142D4E]">
                    {formatRoleLabel(user.role)}
                  </span>
                  <button
                    type="button"
                    onClick={() => logout()}
                    className="inline-flex items-center gap-1 text-slate-500 hover:text-red-600"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Sign Out
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setActivePage('login')}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#142D4E] px-3 py-1.5 font-medium text-white transition hover:bg-[#1d3f6b]"
                >
                  <LogIn className="h-3.5 w-3.5" />
                  Sign In
                </button>
              )}
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] space-y-5 p-4 sm:p-6">
        {/* Source vs Observation Counts on Karnataka Water Map */}
        {data && activePage === 'map' && (
          <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
              <div className="text-xs text-slate-500">Total Observations</div>
              <div className="mt-1 text-xl font-bold text-slate-900">{data.total_observations.toLocaleString()}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
              <div className="text-xs text-slate-500">Unique Composite Sources</div>
              <div className="mt-1 text-xl font-bold text-blue-700">{data.unique_composite_sources.toLocaleString()}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
              <div className="text-xs text-slate-500">Unique Station Names</div>
              <div className="mt-1 text-xl font-bold text-slate-800">{data.unique_station_names.toLocaleString()}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
              <div className="text-xs text-slate-500">Filtered Markers Shown</div>
              <div className="mt-1 text-xl font-bold text-emerald-700">{filteredSources.length.toLocaleString()}</div>
            </div>
          </section>
        )}

        {activePage === 'home' ? (
          <HomeDashboardPage
            data={data}
            isAdmin={isAdmin}
            syncTrigger={syncTrigger}
            onNavigate={(page) => setActivePage(page)}
          />
        ) : activePage === 'login' ? (
          <LoginPage onSuccess={() => setActivePage('home')} />
        ) : activePage === 'users' ? (
          <UserManagementPage />
        ) : activePage === 'admin' ? (
          <AdminAuditBackupsPage />
        ) : activePage === 'datasets' ? (
          <DatasetManagementPage syncTrigger={syncTrigger} />
        ) : activePage === 'purification' && data ? (
          <WaterPurificationPage
            allSources={data.items}
            initialSourceId={selectedSource?.source_id ?? null}
            datasetVersion={data.dataset_version}
          />
        ) : activePage === 'alternatives' && data ? (
          <AlternativeSourcesPage
            allSources={data.items}
            initialSourceId={selectedSource?.source_id ?? null}
            datasetVersion={data.dataset_version}
          />
        ) : (
          <>
            {/* Filters */}
            <MapFiltersBar
              search={search}
              onSearchChange={setSearch}
              district={district}
              onDistrictChange={setDistrict}
              districts={districts}
              waterType={waterType}
              onWaterTypeChange={setWaterType}
              waterTypes={waterTypes}
              agency={agency}
              onAgencyChange={setAgency}
              agencies={agencies}
              category={category}
              onCategoryChange={setCategory}
              statusFilter={statusFilter}
              onStatusFilterChange={setStatusFilter}
              onReset={handleReset}
              onFitKarnataka={() => setFitTrigger((c) => c + 1)}
            />

            {/* Loading / Error / Map + Panel */}
            {loading && !data ? (
              <div className="flex h-[520px] items-center justify-center rounded-xl border border-slate-200 bg-white text-sm text-slate-500">
                Loading Karnataka water-quality sources...
              </div>
            ) : error ? (
              <div className="flex h-[320px] flex-col items-center justify-center gap-3 rounded-xl border border-red-200 bg-red-50 p-6 text-center text-red-800">
                <AlertCircle className="h-8 w-8 text-red-600" />
                <p className="text-sm font-medium">{error}</p>
                <button
                  type="button"
                  onClick={loadData}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-4 py-2 text-xs font-medium text-white hover:bg-red-700"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Retry Connection
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                <div className="space-y-2 lg:col-span-8">
                  {filteredSources.length === 0 && (
                    <div
                      role="status"
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-900"
                    >
                      <span className="font-medium">
                        {selectedDistrictHasZeroObservations
                          ? 'No water-quality observations are currently available for this district.'
                          : 'No water sources match the active filters.'}
                      </span>
                      <button
                        type="button"
                        onClick={handleReset}
                        className="rounded-md bg-white px-2.5 py-1 text-xs font-medium text-amber-900 ring-1 ring-amber-300 hover:bg-amber-100"
                      >
                        Reset Filters
                      </button>
                    </div>
                  )}
                  <KarnatakaMap
                    sources={filteredSources}
                    category={category}
                    selectedSourceId={selectedSource?.source_id ?? null}
                    onSelectSource={setSelectedSource}
                    fitTrigger={fitTrigger}
                  />
                </div>
                <div className="lg:col-span-4">
                  <SourceInspectionPanel
                    selectedSource={selectedSource}
                    activeCategory={category}
                    onClose={() => setSelectedSource(null)}
                  />
                </div>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}

export function App() {
  return (
    <AuthProvider>
      <AppShell />
    </AuthProvider>
  );
}

export default App;
