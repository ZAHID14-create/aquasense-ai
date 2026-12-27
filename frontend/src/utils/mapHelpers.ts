import L from 'leaflet';
import type { AssessmentStatus, WaterUseCategoryKey } from '../types/map';

export const KARNATAKA_CENTER: [number, number] = [14.8, 76.2];
export const KARNATAKA_ZOOM = 7;
export const KARNATAKA_BOUNDS: [[number, number], [number, number]] = [
  [11.5, 74.0],
  [18.6, 78.6],
];

// Canonical master list of all 31 Karnataka districts (29 in dataset + Chikkaballapura & Vijayanagara)
export const KARNATAKA_DISTRICTS: readonly string[] = [
  'Bagalkote',
  'Bangalore Rural',
  'Bangalore Urban',
  'Belgaum',
  'Bellary',
  'Bidar',
  'Bijapur',
  'Chamarajanagara',
  'Chikkaballapura',
  'Chikkamagaluru',
  'Chitradurga',
  'Dakshin Kannada',
  'Davanagere',
  'Dharwad',
  'Gadag',
  'Hassan',
  'Haveri',
  'Kalaburagi',
  'Kodagu',
  'Kolar',
  'Koppal',
  'Mandya',
  'Mysore',
  'Raichur',
  'Ramanagar',
  'Shivamogga',
  'Tumkur',
  'Udupi',
  'Uttara Kannada',
  'Vijayanagara',
  'Yadgir',
];

export function buildDistrictOptions(extraDistricts: string[] = []): string[] {
  const merged = new Set<string>(KARNATAKA_DISTRICTS);
  for (const d of extraDistricts) {
    const trimmed = d?.trim();
    if (trimmed) merged.add(trimmed);
  }
  return Array.from(merged).sort((a, b) => a.localeCompare(b));
}

export const CATEGORY_LABELS: Record<WaterUseCategoryKey, string> = {
  drinking_water: 'Drinking Water (BIS IS 10500)',
  domestic_non_drinking: 'Domestic Non-Drinking',
  agricultural_irrigation: 'Agricultural Irrigation (FAO / CPCB E)',
  aquatic_life: 'Aquatic Life (CPCB Class D)',
};

export function isValidKarnatakaCoordinate(lat: number | null | undefined, lon: number | null | undefined): boolean {
  if (typeof lat !== 'number' || typeof lon !== 'number') return false;
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return false;
  return lat >= 11.5 && lat <= 18.6 && lon >= 74.0 && lon <= 78.6;
}

export function getStatusColor(status: AssessmentStatus | string): string {
  switch (status) {
    case 'Meets configured criteria':
      return '#16a34a'; // Green
    case 'Exceeds configured criteria':
      return '#dc2626'; // Red
    case 'Insufficient data':
      return '#eab308'; // Yellow
    case 'Criteria not configured':
    default:
      return '#64748b'; // Grey
  }
}

export function getStatusBadgeClasses(status: AssessmentStatus | string): string {
  switch (status) {
    case 'Meets configured criteria':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    case 'Exceeds configured criteria':
      return 'bg-red-50 text-red-700 border-red-200';
    case 'Insufficient data':
      return 'bg-amber-50 text-amber-800 border-amber-200';
    case 'Criteria not configured':
    default:
      return 'bg-slate-100 text-slate-700 border-slate-300';
  }
}

export function createMarkerIcon(
  color: string,
  isSelected: boolean,
  glowColor?: string
): L.DivIcon {
  const size = isSelected ? 18 : glowColor ? 16 : 13;
  const ring = glowColor
    ? `box-shadow: 0 0 0 5px ${glowColor}, 0 0 10px 2px ${glowColor};`
    : isSelected
      ? 'box-shadow: 0 0 0 4px rgba(37, 99, 235, 0.35);'
      : 'box-shadow: 0 1px 3px rgba(0,0,0,0.35);';
  return L.divIcon({
    className: 'aquasense-marker-icon',
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html: `<div style="width:${size}px;height:${size}px;border-radius:9999px;background:${color};border:2px solid #ffffff;${ring}"></div>`,
  });
}
