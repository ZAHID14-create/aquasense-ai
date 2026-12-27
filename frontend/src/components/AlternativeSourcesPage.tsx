import React, { useEffect, useMemo, useState } from 'react';
import { MapContainer, Marker, Popup, TileLayer } from 'react-leaflet';
import {
  Compass,
  Info,
} from 'lucide-react';
import { fetchAlternativeSources } from '../services/api';
import type {
  AlternativeSourcesResponse,
  MapSourceItem,
  WaterUseCategoryKey,
} from '../types/map';
import {
  buildDistrictOptions,
  CATEGORY_LABELS,
  createMarkerIcon,
  getStatusBadgeClasses,
  getStatusColor,
  isValidKarnatakaCoordinate,
} from '../utils/mapHelpers';

interface AlternativeSourcesPageProps {
  allSources: MapSourceItem[];
  initialSourceId?: string | null;
  datasetVersion: number;
}

export const AlternativeSourcesPage: React.FC<AlternativeSourcesPageProps> = ({
  allSources,
  initialSourceId,
  datasetVersion,
}) => {
  const [districtFilter, setDistrictFilter] = useState<string>(() => {
    if (initialSourceId) {
      const initSrc = allSources.find((s) => s.source_id === initialSourceId);
      return initSrc?.district ?? '';
    }
    return '';
  });
  const [selectedSourceId, setSelectedSourceId] = useState<string>(() => {
    if (initialSourceId) return initialSourceId;
    if (allSources.length > 0) {
      const exceeded = allSources.find((s) => s.category_statuses.drinking_water === 'Exceeds configured criteria');
      return (exceeded ?? allSources[0]).source_id;
    }
    return '';
  });
  const [category, setCategory] = useState<WaterUseCategoryKey>('drinking_water');

  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [alternatives, setAlternatives] = useState<AlternativeSourcesResponse | null>(null);

  // Sync only when initialSourceId prop explicitly changes (e.g., navigating from Map)
  useEffect(() => {
    if (!initialSourceId) return;
    setSelectedSourceId(initialSourceId);
    const match = allSources.find((s) => s.source_id === initialSourceId);
    if (match) {
      setDistrictFilter((prev) => (prev && prev !== match.district ? match.district : prev));
    }
  }, [initialSourceId]);

  // Fallback initialization only when allSources loads asynchronously and no source is selected yet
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
      const exceeded = allSources.find((s) => s.category_statuses.drinking_water === 'Exceeds configured criteria');
      return (exceeded ?? allSources[0]).source_id;
    });
  }, [allSources, districtFilter]);

  const districts = useMemo(
    () => buildDistrictOptions(allSources.map((s) => s.district)),
    [allSources]
  );

  const filteredSourceOptions = useMemo(() => {
    const list = districtFilter ? allSources.filter((s) => s.district === districtFilter) : [...allSources];
    return list.sort((a, b) => a.station.localeCompare(b.station));
  }, [allSources, districtFilter]);

  const isEmptyDistrict = Boolean(districtFilter) && filteredSourceOptions.length === 0;

  useEffect(() => {
    if (!selectedSourceId) {
      setAlternatives(null);
      setLoading(false);
      setError(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    fetchAlternativeSources(selectedSourceId, category, 10)
      .then((altRes) => {
        if (!active) return;
        setAlternatives(altRes);
      })
      .catch(() => {
        if (!active) return;
        setError('Failed to load alternative water sources.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedSourceId, category, datasetVersion]);

  return (
    <div className="space-y-6">
      {/* Controls Bar */}
      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Alternative Water Sources
            </h2>
            <p className="text-xs text-slate-500">
              Find nearby water sources that meet the selected water-use criteria. &bull; Dataset v{datasetVersion}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label htmlFor="alt-district" className="mb-1 block text-xs font-medium text-slate-600">
              Filter Source List by District
            </label>
            <select
              id="alt-district"
              value={districtFilter}
              onChange={(e) => {
                const d = e.target.value;
                setDistrictFilter(d);
                if (!d) {
                  if (!selectedSourceId && allSources.length > 0) {
                    const exceeded = allSources.find(
                      (s) => s.category_statuses.drinking_water === 'Exceeds configured criteria'
                    );
                    setSelectedSourceId((exceeded ?? allSources[0]).source_id);
                  }
                  return;
                }
                const current = allSources.find((s) => s.source_id === selectedSourceId);
                if (current && current.district === d) return;
                const distSources = allSources
                  .filter((s) => s.district === d)
                  .sort((a, b) => a.station.localeCompare(b.station));
                if (distSources[0]) {
                  setSelectedSourceId(distSources[0].source_id);
                } else {
                  setSelectedSourceId('');
                  setAlternatives(null);
                  setError(null);
                }
              }}
              className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm"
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
            <label htmlFor="alt-source" className="mb-1 block text-xs font-medium text-slate-600">
              Selected Water Source
            </label>
            <select
              id="alt-source"
              value={isEmptyDistrict ? '' : selectedSourceId}
              disabled={isEmptyDistrict}
              onChange={(e) => setSelectedSourceId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm disabled:bg-slate-50 disabled:text-slate-500"
            >
              {isEmptyDistrict ? (
                <option value="">No sources available in {districtFilter}</option>
              ) : (
                filteredSourceOptions.map((s) => (
                  <option key={s.source_id} value={s.source_id}>
                    {s.station} ({s.district} - {s.water_type})
                  </option>
                ))
              )}
            </select>
          </div>

          <div>
            <label htmlFor="alt-category" className="mb-1 block text-xs font-medium text-slate-600">
              Intended Water-Use Category
            </label>
            <select
              id="alt-category"
              value={category}
              onChange={(e) => setCategory(e.target.value as WaterUseCategoryKey)}
              className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm font-medium"
            >
              {(Object.keys(CATEGORY_LABELS) as WaterUseCategoryKey[]).map((k) => (
                <option key={k} value={k}>
                  {CATEGORY_LABELS[k]}
                </option>
              ))}
            </select>
          </div>
        </div>
      </section>

      {isEmptyDistrict && (
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-start gap-3">
            <Info className="mt-0.5 h-5 w-5 shrink-0 text-slate-500" />
            <div>
              <h3 className="text-base font-semibold text-slate-900">{districtFilter}</h3>
              <p className="mt-1 text-sm text-slate-600">
                No water-quality monitoring records are currently available for this district.
              </p>
            </div>
          </div>
        </section>
      )}

      {!isEmptyDistrict && loading && (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          Finding same-district alternative water sources...
        </div>
      )}

      {!isEmptyDistrict && error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>
      )}

      {!isEmptyDistrict && !loading && !error && alternatives && (
        <div className="space-y-6">
          {/* Selected Source Assessment Summary */}
          <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  Selected Source: {alternatives.selected_source.station}
                </h3>
                <p className="text-xs text-slate-500">
                  {alternatives.selected_source.source_id} &bull; {alternatives.selected_source.district} &bull;{' '}
                  {alternatives.selected_source.water_type} ({alternatives.selected_source.source_agency})
                </p>
              </div>
              <span
                className={`rounded-md border px-2.5 py-1 text-xs font-semibold ${getStatusBadgeClasses(
                  alternatives.selected_source.assessment_status
                )}`}
              >
                {CATEGORY_LABELS[category]}: {alternatives.selected_source.assessment_status}
              </span>
            </div>
            {(alternatives.selected_source.exceeded_parameters ?? []).length > 0 && (
              <div className="mt-2 text-xs text-red-700">
                Verified Exceedances: <strong>{(alternatives.selected_source.exceeded_parameters ?? []).join(', ')}</strong>
              </div>
            )}
            {category === 'domestic_non_drinking' && alternatives.domestic_proxy_disclaimer && (
              <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900">
                <strong>Domestic Criteria Basis:</strong> {alternatives.domestic_proxy_disclaimer}
              </div>
            )}
          </section>

          {/* Alternative Sources Table + Same-District Map */}
          {(() => {
            const hasSelectedCoords = isValidKarnatakaCoordinate(
              alternatives.selected_source.latitude,
              alternatives.selected_source.longitude
            );
            const eligibleWithCoords = alternatives.ranked_alternatives.filter(
              (alt) =>
                isValidKarnatakaCoordinate(alt.latitude, alt.longitude) &&
                alt.assessment_status === 'Meets configured criteria'
            );
            const rank1Alternative = alternatives.ranked_alternatives.find(
              (alt) => alt.rank === 1 && alt.assessment_status === 'Meets configured criteria'
            );
            const rank1AlternativeId = rank1Alternative?.source_id ?? null;
            const hasMapCoords = hasSelectedCoords || eligibleWithCoords.length > 0;
            return (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                {/* Ranking Table */}
                <section
                  className={`rounded-xl border border-slate-200 bg-white p-4 shadow-sm ${
                    hasMapCoords ? 'lg:col-span-7' : 'lg:col-span-12'
                  }`}
                >
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
                  <Compass className="h-4 w-4 text-emerald-600" />
                  Same-District Alternative Sources ({alternatives.district})
                </h3>
                <span className="text-xs text-slate-500">
                  Excluded (insufficient/incomparable): {alternatives.excluded_insufficient_or_incomparable_count}
                </span>
              </div>

              {alternatives.message ? (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
                  {alternatives.message}
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                      <tr>
                        <th className="px-2.5 py-2">Rank</th>
                        <th className="px-2.5 py-2">Water Source</th>
                        <th className="px-2.5 py-2">Water Type</th>
                        <th className="px-2.5 py-2">Purity / Impurity</th>
                        <th className="px-2.5 py-2">4-Use Suitability</th>
                        <th className="px-2.5 py-2 text-right">Verified Exceedances</th>
                        <th className="px-2.5 py-2 text-right">Data Coverage</th>
                        <th className="px-2.5 py-2 text-right">Distance</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {alternatives.ranked_alternatives.map((alt) => {
                        const distText =
                          alt.distance_display ??
                          (alt.distance_km !== null && alt.distance_km !== undefined
                            ? `${alt.distance_km.toFixed(2)} km`
                            : 'Distance unavailable');
                        const pi = alt.purity_and_impurity;
                        const cats = alt.all_category_statuses;
                        return (
                          <tr key={alt.source_id} className="hover:bg-slate-50 align-top">
                            <td className="px-2.5 py-2 font-bold text-slate-700">#{alt.rank}</td>
                            <td className="px-2.5 py-2">
                              <div className="font-medium text-slate-900">{alt.station}</div>
                              <div className="font-mono text-[10px] text-slate-400">{alt.source_agency}</div>
                              {alt.reasons?.[0] && (
                                <div className="mt-1 text-[10px] text-slate-600">{alt.reasons[0]}</div>
                              )}
                            </td>
                            <td className="whitespace-nowrap px-2.5 py-2 text-slate-700">{alt.water_type}</td>
                            <td className="whitespace-nowrap px-2.5 py-2">
                              {pi && pi.score_status === 'Computed' && pi.purity_pct !== null ? (
                                <div className="space-y-0.5 text-[10px]">
                                  <div className="font-semibold text-emerald-700">Purity: {pi.purity_pct}%</div>
                                  <div className="font-semibold text-red-700">Impurity: {pi.impurity_pct}%</div>
                                </div>
                              ) : (
                                <span className="text-[10px] text-slate-500">Insufficient Data</span>
                              )}
                            </td>
                            <td className="px-2.5 py-2">
                              <span
                                className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-medium ${getStatusBadgeClasses(
                                  alt.assessment_status
                                )}`}
                              >
                                {alt.assessment_status}
                              </span>
                              {cats && (
                                <div className="mt-1 grid grid-cols-2 gap-1 text-[9px] text-slate-600">
                                  <span>DW: {cats.drinking_water.split(' ')[0]}</span>
                                  <span>Dom: {cats.domestic_non_drinking.split(' ')[0]}</span>
                                  <span>Irr: {cats.agricultural_irrigation.split(' ')[0]}</span>
                                  <span>Aq: {cats.aquatic_life.split(' ')[0]}</span>
                                </div>
                              )}
                            </td>
                            <td className="px-2.5 py-2 text-right font-mono text-slate-800">
                              {alt.exceedance_count}
                            </td>
                            <td className="px-2.5 py-2 text-right font-mono text-slate-700">
                              {alt.data_completeness_pct}%
                            </td>
                            <td className="whitespace-nowrap px-2.5 py-2 text-right font-mono text-slate-700">
                              {distText}
                              {alt.distance_suspicious && (
                                <span
                                  title="Distance exceeds 150 km within the same district; verify coordinates."
                                  className="ml-1 text-amber-600"
                                >
                                  &#9888;
                                </span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="mt-3 flex items-start gap-1.5 text-[11px] text-slate-500">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <div className="space-y-1">
                  <div>{alternatives.ranking_explanation}</div>
                  {(alternatives.excluded_missing_coordinates_count ?? 0) > 0 && (
                    <div className="text-amber-700">
                      Excluded due to missing/invalid coordinates:{' '}
                      <strong>{alternatives.excluded_missing_coordinates_count}</strong> source(s).
                    </div>
                  )}
                </div>
              </div>
            </section>

            {/* Same-District Map */}
            {hasMapCoords && (
              <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-5">
                <h3 className="mb-2 text-base font-semibold text-slate-900">
                  Alternative Sources Map ({alternatives.district})
                </h3>
                <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px] text-slate-600">
                  <span className="inline-flex items-center gap-2">
                    <span
                      className="inline-block h-3.5 w-3.5 rounded-full border-2 border-white bg-[#2563eb]"
                      style={{ boxShadow: '0 0 0 3px rgba(37, 99, 235, 0.35)' }}
                    />
                    <span>Blue glow &mdash; Selected Water Source</span>
                  </span>
                  <span className="inline-flex items-center gap-2">
                    <span
                      className="inline-block h-3.5 w-3.5 rounded-full border-2 border-white bg-[#16a34a]"
                      style={{ boxShadow: '0 0 0 3px rgba(74, 222, 128, 0.55), 0 0 6px 1px rgba(74, 222, 128, 0.45)' }}
                    />
                    <span>Light-green glow &mdash; Rank #1 Alternative</span>
                  </span>
                  <span className="inline-flex items-center gap-2">
                    <span
                      className="inline-block h-3 w-3 rounded-full border-2 border-white bg-[#16a34a]"
                      style={{ boxShadow: '0 1px 3px rgba(0, 0, 0, 0.35)' }}
                    />
                    <span>Normal green &mdash; Other Eligible Alternatives</span>
                  </span>
                </div>
                <div className="h-[360px] w-full overflow-hidden rounded-lg border border-slate-200">
                  <MapContainer
                    key={`${alternatives.selected_source.source_id}-${category}-${alternatives.water_quality_dataset_version}-${rank1AlternativeId ?? 'none'}`}
                    center={[
                      hasSelectedCoords
                        ? (alternatives.selected_source.latitude as number)
                        : (eligibleWithCoords[0].latitude as number),
                      hasSelectedCoords
                        ? (alternatives.selected_source.longitude as number)
                        : (eligibleWithCoords[0].longitude as number),
                    ]}
                    zoom={10}
                    className="h-full w-full"
                  >
                    <TileLayer
                      attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                      url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                    />
                    {/* Selected Source */}
                    {hasSelectedCoords && (
                      <Marker
                        position={[
                          alternatives.selected_source.latitude as number,
                          alternatives.selected_source.longitude as number,
                        ]}
                        icon={createMarkerIcon('#2563eb', true)}
                        zIndexOffset={1000}
                      >
                        <Popup>
                          <div className="text-xs">
                            <strong>Selected: {alternatives.selected_source.station}</strong>
                            <div>{alternatives.selected_source.assessment_status}</div>
                          </div>
                        </Popup>
                      </Marker>
                    )}

                    {/* Ranked Eligible GREEN Alternatives */}
                    {eligibleWithCoords.map((alt) => {
                      const isRank1 = rank1AlternativeId !== null && alt.source_id === rank1AlternativeId;
                      const distText =
                        alt.distance_display ??
                        (alt.distance_km !== null && alt.distance_km !== undefined
                          ? `${alt.distance_km.toFixed(2)} km`
                          : 'Distance unavailable');
                      const pi = alt.purity_and_impurity;
                      return (
                        <Marker
                          key={`${alt.source_id}-${isRank1 ? 'rank1' : 'eligible'}`}
                          position={[alt.latitude as number, alt.longitude as number]}
                          icon={
                            isRank1
                              ? createMarkerIcon(
                                  getStatusColor(alt.assessment_status),
                                  false,
                                  'rgba(74, 222, 128, 0.5)'
                                )
                              : createMarkerIcon(getStatusColor(alt.assessment_status), false)
                          }
                          zIndexOffset={isRank1 ? 500 : 0}
                        >
                          <Popup>
                            <div className="space-y-0.5 text-xs">
                              <div>
                                <strong>{alt.station}</strong>
                              </div>
                              <div>
                                Rank: <strong>#{alt.rank}</strong>
                              </div>
                              <div>District: {alt.district}</div>
                              <div>Water Type: {alt.water_type}</div>
                              <div>
                                {CATEGORY_LABELS[category]}: <strong>{alt.assessment_status}</strong>
                              </div>
                              {pi && pi.score_status === 'Computed' && pi.purity_pct !== null && (
                                <div>
                                  Purity: <strong>{pi.purity_pct}%</strong> &bull; Impurity:{' '}
                                  <strong>{pi.impurity_pct}%</strong>
                                </div>
                              )}
                              <div>
                                Distance: <strong>{distText}</strong>
                              </div>
                            </div>
                          </Popup>
                        </Marker>
                      );
                    })}
                  </MapContainer>
                </div>
              </section>
            )}
              </div>
            );
          })()}
        </div>
      )}
    </div>
  );
};
