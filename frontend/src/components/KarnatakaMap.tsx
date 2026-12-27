import React, { memo, useCallback, useEffect, useMemo } from 'react';
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet';
import type { PathOptions } from 'leaflet';
import type { AssessmentStatus, MapSourceItem, WaterUseCategoryKey } from '../types/map';
import {
  CATEGORY_LABELS,
  getStatusBadgeClasses,
  getStatusColor,
  isValidKarnatakaCoordinate,
  KARNATAKA_BOUNDS,
  KARNATAKA_CENTER,
  KARNATAKA_ZOOM,
} from '../utils/mapHelpers';

interface KarnatakaMapProps {
  sources: MapSourceItem[];
  category: WaterUseCategoryKey;
  selectedSourceId: string | null;
  onSelectSource: (source: MapSourceItem) => void;
  fitTrigger: number;
}

const FitBoundsController: React.FC<{ fitTrigger: number }> = ({ fitTrigger }) => {
  const map = useMap();
  useEffect(() => {
    if (fitTrigger > 0) {
      map.fitBounds(KARNATAKA_BOUNDS, { padding: [20, 20] });
    }
  }, [fitTrigger, map]);
  return null;
};

const BASE_RADIUS = 5;
const SELECTED_RADIUS = 7;

const PATH_OPTIONS_CACHE: Record<string, PathOptions> = {};

function getCirclePathOptions(status: AssessmentStatus | string, isSelected: boolean): PathOptions {
  const key = `${status}|${isSelected ? '1' : '0'}`;
  if (!PATH_OPTIONS_CACHE[key]) {
    const fillColor = getStatusColor(status);
    PATH_OPTIONS_CACHE[key] = {
      color: isSelected ? '#1d4ed8' : '#ffffff',
      weight: isSelected ? 2.5 : 1.5,
      opacity: 1,
      fillColor,
      fillOpacity: 0.9,
    };
  }
  return PATH_OPTIONS_CACHE[key];
}

interface IndividualSourceMarkerProps {
  src: MapSourceItem;
  status: AssessmentStatus | string;
  isSelected: boolean;
  onSelectSource: (source: MapSourceItem) => void;
}

const IndividualSourceMarker = memo<IndividualSourceMarkerProps>(
  ({ src, status, isSelected, onSelectSource }) => {
    const center = useMemo<[number, number]>(
      () => [src.latitude, src.longitude],
      [src.latitude, src.longitude]
    );
    const pathOptions = useMemo(
      () => getCirclePathOptions(status, isSelected),
      [status, isSelected]
    );
    const eventHandlers = useMemo(
      () => ({
        click: () => onSelectSource(src),
      }),
      [onSelectSource, src]
    );

    return (
      <CircleMarker
        center={center}
        radius={isSelected ? SELECTED_RADIUS : BASE_RADIUS}
        pathOptions={pathOptions}
        eventHandlers={eventHandlers}
      >
        <Popup>
          <div className="min-w-[210px] space-y-1.5 text-xs">
            <div className="font-semibold text-slate-900">{src.station}</div>
            <div className="font-mono text-[11px] text-slate-500">{src.source_id}</div>
            <div className="text-slate-700">
              {src.district} &bull; {src.water_type} ({src.source_agency})
            </div>
            <div>
              <span
                className={`inline-block rounded border px-1.5 py-0.5 text-[11px] font-medium ${getStatusBadgeClasses(
                  status
                )}`}
              >
                {status}
              </span>
            </div>
            <div className="text-[11px] text-slate-500">
              Measured params: {src.measured_parameters_count} &bull; Obs: {src.observation_count}
            </div>
          </div>
        </Popup>
      </CircleMarker>
    );
  }
);

IndividualSourceMarker.displayName = 'IndividualSourceMarker';

export const KarnatakaMap: React.FC<KarnatakaMapProps> = ({
  sources,
  category,
  selectedSourceId,
  onSelectSource,
  fitTrigger,
}) => {
  const validSources = useMemo(
    () => sources.filter((s) => isValidKarnatakaCoordinate(s.latitude, s.longitude)),
    [sources]
  );

  const handleSelect = useCallback(
    (src: MapSourceItem) => {
      onSelectSource(src);
    },
    [onSelectSource]
  );

  return (
    <div className="relative h-[560px] w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100 shadow-sm lg:h-[680px]">
      <MapContainer
        center={KARNATAKA_CENTER}
        zoom={KARNATAKA_ZOOM}
        scrollWheelZoom={true}
        preferCanvas={true}
        className="h-full w-full"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <FitBoundsController fitTrigger={fitTrigger} />
        {validSources.map((src) => {
          const status = src.category_statuses[category] ?? 'Criteria not configured';
          return (
            <IndividualSourceMarker
              key={src.source_id}
              src={src}
              status={status}
              isSelected={src.source_id === selectedSourceId}
              onSelectSource={handleSelect}
            />
          );
        })}
      </MapContainer>

      {/* Map Legend */}
      <div className="pointer-events-auto absolute bottom-4 left-4 z-[500] rounded-lg border border-slate-200 bg-white/95 p-3 text-xs shadow-md backdrop-blur">
        <div className="mb-1.5 font-semibold text-slate-800">
          Status Legend ({CATEGORY_LABELS[category]})
        </div>
        <div className="space-y-1 text-slate-700">
          <div className="flex items-center gap-2">
            <span className="h-3 w-3 rounded-full border border-white bg-emerald-600 shadow-sm" />
            <span>Meets configured criteria</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="h-3 w-3 rounded-full border border-white bg-red-600 shadow-sm" />
            <span>Exceeds configured criteria</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="h-3 w-3 rounded-full border border-white bg-amber-500 shadow-sm" />
            <span>Insufficient data / incomplete</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="h-3 w-3 rounded-full border border-white bg-slate-500 shadow-sm" />
            <span>Criteria not configured</span>
          </div>
        </div>
      </div>
    </div>
  );
};
