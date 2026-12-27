import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { getStatusColor, isValidKarnatakaCoordinate, KARNATAKA_DISTRICTS } from '../utils/mapHelpers';
import { KarnatakaMap } from '../components/KarnatakaMap';
import { SourceInspectionPanel } from '../components/SourceInspectionPanel';
import * as api from '../services/api';
import App from '../App';
import type { MapSourceItem } from '../types/map';

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children, preferCanvas }: { children: React.ReactNode; preferCanvas?: boolean }) => (
    <div data-testid="leaflet-map" data-prefer-canvas={String(Boolean(preferCanvas))}>
      {children}
    </div>
  ),
  TileLayer: () => null,
  CircleMarker: ({
    center,
    radius,
    pathOptions,
    eventHandlers,
    children,
  }: {
    center: [number, number];
    radius: number;
    pathOptions?: { fillColor?: string };
    eventHandlers?: { click?: () => void };
    children?: React.ReactNode;
  }) => (
    <div
      data-testid="individual-circle-marker"
      data-lat={center[0]}
      data-lon={center[1]}
      data-radius={radius}
      data-fill={pathOptions?.fillColor}
      onClick={() => eventHandlers?.click?.()}
    >
      {children}
    </div>
  ),
  Marker: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  Popup: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  useMap: () => ({ fitBounds: vi.fn() }),
}));

vi.mock('../services/api', () => ({
  fetchMapSources: vi.fn().mockResolvedValue({
    dataset_version: 1,
    cache_generation: 1,
    last_sync_at: '2026-11-27T12:00:00Z',
    total_observations: 2342,
    unique_station_names: 2311,
    unique_composite_sources: 2342,
    unique_coordinate_pairs: 1800,
    excluded_invalid_coordinates_count: 0,
    map_sources_count: 2,
    items: [
      {
        source_id: 'KA-GW-TEST1',
        station: 'Begur',
        district: 'Bangalore Urban',
        water_type: 'Groundwater',
        source_agency: 'CGWB',
        latitude: 12.8833,
        longitude: 77.6214,
        observation_count: 1,
        measured_parameters_count: 14,
        category_statuses: {
          drinking_water: 'Meets configured criteria',
          domestic_non_drinking: 'Criteria not configured',
          agricultural_irrigation: 'Meets configured criteria',
          aquatic_life: 'Insufficient data',
        },
      },
      {
        source_id: 'KA-SW-TEST2',
        station: 'Kaveri Point',
        district: 'Mysore',
        water_type: 'Surface water',
        source_agency: 'CPCB',
        latitude: 12.2958,
        longitude: 76.6394,
        observation_count: 1,
        measured_parameters_count: 10,
        category_statuses: {
          drinking_water: 'Exceeds configured criteria',
          domestic_non_drinking: 'Criteria not configured',
          agricultural_irrigation: 'Meets configured criteria',
          aquatic_life: 'Meets configured criteria',
        },
      },
    ],
  }),
  subscribeToDataEvents: vi.fn().mockReturnValue(() => {}),
  fetchSourceDetail: vi.fn().mockResolvedValue({
    source_id: 'KA-GW-TEST1',
    observations: [{ measurements: { 'Potential of Hydrogen (pH)': 7.2 }, anomaly_flags: [] }],
  }),
  assessSource: vi.fn(),
  runForwardChaining: vi.fn(),
  runConstraintSatisfaction: vi.fn(),
}));

describe('Karnataka Map Helpers & App', () => {
  it('validates Karnataka coordinates and excludes invalid ones', () => {
    expect(isValidKarnatakaCoordinate(12.9716, 77.5946)).toBe(true);
    expect(isValidKarnatakaCoordinate(28.6139, 77.209)).toBe(false);
    expect(isValidKarnatakaCoordinate(null, 77.5)).toBe(false);
    expect(isValidKarnatakaCoordinate(NaN, 77.5)).toBe(false);
  });

  it('maps assessment statuses to exact marker colors', () => {
    expect(getStatusColor('Meets configured criteria')).toBe('#16a34a');
    expect(getStatusColor('Exceeds configured criteria')).toBe('#dc2626');
    expect(getStatusColor('Insufficient data')).toBe('#eab308');
    expect(getStatusColor('Criteria not configured')).toBe('#64748b');
  });

  it('renders heading, dataset version, and source/observation counts, and filters still work', async () => {
    render(<App />);
    expect(screen.getByText('AquaSense AI')).toBeInTheDocument();
    expect(screen.getByText('Karnataka Water Quality Monitoring')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('Dataset v1')).toBeInTheDocument();
    });
    fireEvent.click(screen.getAllByRole('button', { name: /Karnataka Water Map/i })[0]);
    await waitFor(() => {
      expect(screen.getByText('2,311')).toBeInTheDocument();
    });

    // Both markers rendered individually without clustering
    expect(screen.getAllByTestId('individual-circle-marker')).toHaveLength(2);

    // Filter by district Mysore -> only 1 marker remains
    const districtSelect = screen.getByLabelText('District') as HTMLSelectElement;
    expect(screen.getByRole('option', { name: 'All Districts (31)' })).toBeInTheDocument();
    expect(KARNATAKA_DISTRICTS).toHaveLength(31);
    expect(KARNATAKA_DISTRICTS).toContain('Chikkaballapura');
    expect(KARNATAKA_DISTRICTS).toContain('Vijayanagara');

    // Verify all 31 districts + default option (32 total options) and alphabetical order
    const optionValues = Array.from(districtSelect.options).map((o) => o.value).filter(Boolean);
    expect(optionValues).toHaveLength(31);
    expect(optionValues).toEqual([...optionValues].sort((a, b) => a.localeCompare(b)));

    fireEvent.change(districtSelect, { target: { value: 'Mysore' } });
    expect(screen.getAllByTestId('individual-circle-marker')).toHaveLength(1);
    expect(screen.getByTestId('individual-circle-marker')).toHaveAttribute('data-lat', '12.2958');

    // Selecting Chikkaballapura -> map remains mounted & visible with 0 markers + non-blocking message
    fireEvent.change(districtSelect, { target: { value: 'Chikkaballapura' } });
    expect(districtSelect.value).toBe('Chikkaballapura');
    expect(screen.getByTestId('leaflet-map')).toBeInTheDocument();
    expect(screen.queryAllByTestId('individual-circle-marker')).toHaveLength(0);
    expect(
      screen.getByText('No water-quality observations are currently available for this district.')
    ).toBeInTheDocument();

    // Selecting Vijayanagara -> map remains mounted & visible with 0 markers + non-blocking message
    fireEvent.change(districtSelect, { target: { value: 'Vijayanagara' } });
    expect(districtSelect.value).toBe('Vijayanagara');
    expect(screen.getByTestId('leaflet-map')).toBeInTheDocument();
    expect(screen.queryAllByTestId('individual-circle-marker')).toHaveLength(0);
    expect(
      screen.getByText('No water-quality observations are currently available for this district.')
    ).toBeInTheDocument();

    // Resetting back to All Districts (31) restores markers on the same map
    fireEvent.change(districtSelect, { target: { value: '' } });
    expect(screen.getByTestId('leaflet-map')).toBeInTheDocument();
    expect(screen.getAllByTestId('individual-circle-marker')).toHaveLength(2);
  });

  it('renders all 2,342 observations individually at exact coordinates without clustering or numeric icons', () => {
    const bulkSources: MapSourceItem[] = Array.from({ length: 2342 }, (_, idx) => ({
      source_id: `KA-OBS-${idx + 1}`,
      station: `Station ${idx + 1}`,
      district: 'Bangalore Urban',
      water_type: 'Groundwater',
      source_agency: 'CGWB',
      latitude: 12.5 + (idx % 500) * 0.005,
      longitude: 75.5 + Math.floor(idx / 500) * 0.1,
      observation_count: 1,
      measured_parameters_count: 10,
      category_statuses: {
        drinking_water: idx % 2 === 0 ? 'Meets configured criteria' : 'Exceeds configured criteria',
        domestic_non_drinking: 'Criteria not configured',
        agricultural_irrigation: 'Meets configured criteria',
        aquatic_life: 'Insufficient data',
      },
    }));

    const onSelect = vi.fn();
    render(
      <KarnatakaMap
        sources={bulkSources}
        category="drinking_water"
        selectedSourceId="KA-OBS-1"
        onSelectSource={onSelect}
        fitTrigger={0}
      />
    );

    const markers = screen.getAllByTestId('individual-circle-marker');
    expect(markers).toHaveLength(2342);
    expect(screen.getByTestId('leaflet-map')).toBeInTheDocument();

    // Selected marker uses radius 7, unselected uses fixed radius 5, exact coordinates preserved
    expect(markers[0]).toHaveAttribute('data-radius', '7');
    expect(markers[0]).toHaveAttribute('data-lat', String(bulkSources[0].latitude));
    expect(markers[0]).toHaveAttribute('data-lon', String(bulkSources[0].longitude));
    expect(markers[1]).toHaveAttribute('data-radius', '5');

    // Clicking marker triggers onSelectSource with exact source
    fireEvent.click(markers[1]);
    expect(onSelect).toHaveBeenCalledWith(bulkSources[1]);
  });

  it('organizes SourceInspectionPanel into exactly Inspect, Assessment, and Suitability tabs and refreshes across sources', async () => {
    const sankeySource: MapSourceItem = {
      source_id: 'KA-SW-SANKEY',
      station: 'SANKEY TANK',
      district: 'Bangalore Urban',
      water_type: 'Surface water',
      source_agency: 'CPCB',
      latitude: 13.0086,
      longitude: 77.5736,
      observation_count: 1,
      measured_parameters_count: 3,
      category_statuses: {
        drinking_water: 'Exceeds configured criteria',
        domestic_non_drinking: 'Insufficient data',
        agricultural_irrigation: 'Insufficient data',
        aquatic_life: 'Meets configured criteria',
      },
    };
    const begurSource: MapSourceItem = {
      source_id: 'KA-GW-BEGUR',
      station: 'Begur',
      district: 'Bangalore Urban',
      water_type: 'Groundwater',
      source_agency: 'CGWB',
      latitude: 12.8833,
      longitude: 77.6214,
      observation_count: 1,
      measured_parameters_count: 2,
      category_statuses: {
        drinking_water: 'Meets configured criteria',
        domestic_non_drinking: 'Meets configured criteria',
        agricultural_irrigation: 'Meets configured criteria',
        aquatic_life: 'Insufficient data',
      },
    };

    vi.spyOn(api, 'fetchSourceDetail').mockImplementation(async (sid: string) => {
      if (sid === 'KA-SW-SANKEY') {
        return {
          source: { station: 'SANKEY TANK', district: 'Bangalore Urban', water_type: 'Surface water', source_agency: 'CPCB' },
          sampling_date_available: false,
          observations: [
            {
              measurements: {
                'Potential of Hydrogen (pH)': 7.8,
                'Total Coliform (MPN/100mL)': 2161283,
                'Iron(mg/L)': 0,
                'Turbidity (NTU)': null,
                'Arsenic (mg/L)': Number.NaN,
              },
              anomaly_flags: [],
            },
          ],
        } as any;
      }
      return {
        source: { station: 'Begur', district: 'Bangalore Urban', water_type: 'Groundwater', source_agency: 'CGWB' },
        sampling_date_available: false,
        observations: [
          {
            measurements: {
              'Electric Conductivity (I 1/4 S/cm)': 940,
              'Iron(mg/L)': 0,
              'Turbidity (NTU)': null,
            },
            anomaly_flags: [],
          },
        ],
      } as any;
    });

    vi.spyOn(api, 'assessSource').mockImplementation(async (sid: string) => {
      const isSankey = sid === 'KA-SW-SANKEY';
      return {
        source_id: sid,
        observation_id: 0,
        station: isSankey ? 'SANKEY TANK' : 'Begur',
        district: 'Bangalore Urban',
        water_type: isSankey ? 'Surface water' : 'Groundwater',
        source_agency: isSankey ? 'CPCB' : 'CGWB',
        sampling_date_available: false,
        regulatory_use_status: 'DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED',
        domestic_proxy_disclaimer: 'Irrigation_Limit_or_Guidance (project-configured proxy; not an official domestic standard)',
        purity_and_impurity: {
          score_status: 'Computed',
          basis_category: 'drinking_water',
          water_quality_score: isSankey ? 49.0 : 92.5,
          purity_pct: isSankey ? 49.0 : 92.5,
          impurity_pct: isSankey ? 51.0 : 7.5,
          criteria_passed_pct: isSankey ? 66.7 : 100.0,
          passed_count: isSankey ? 2 : 5,
          failed_count: isSankey ? 1 : 0,
          unassessed_count: isSankey ? 21 : 19,
          assessed_count: isSankey ? 3 : 5,
          critical_exceedance_capped: isSankey,
          scoring_method_note: 'Severity-weighted screening score (0-100).',
          criteria_pass_note: 'Percentage of applicable criteria satisfied.',
        },
        categories: {
          drinking_water: {
            category: 'drinking_water',
            category_label: 'Drinking Water',
            assessment_status: isSankey ? 'Exceeds configured criteria' : 'Meets configured criteria',
            parameters_assessed: isSankey ? 3 : 5,
            applicable_parameters_total: 24,
            missing_measurements: isSankey ? 21 : 19,
            unconfigured_criteria: 0,
            coverage_pct: isSankey ? 12.5 : 20.8,
            exceeded_parameters: isSankey ? ['Total Coliform'] : [],
            parameter_evaluations: [],
            triggered_rules: [],
            limitations_and_warnings: ['Automated screening only.'],
          },
          domestic_non_drinking: {
            category: 'domestic_non_drinking',
            category_label: 'Domestic Non-Drinking Use',
            assessment_status: isSankey ? 'Insufficient data' : 'Meets configured criteria',
            parameters_assessed: isSankey ? 1 : 4,
            applicable_parameters_total: 16,
            missing_measurements: isSankey ? 15 : 12,
            unconfigured_criteria: 0,
            coverage_pct: isSankey ? 6.25 : 25.0,
            exceeded_parameters: [],
            parameter_evaluations: [],
            triggered_rules: [],
            limitations_and_warnings: ['Uses Irrigation_Limit_or_Guidance as a proxy.'],
          },
          agricultural_irrigation: {
            category: 'agricultural_irrigation',
            category_label: 'Agricultural Irrigation',
            assessment_status: isSankey ? 'Insufficient data' : 'Meets configured criteria',
            parameters_assessed: isSankey ? 1 : 4,
            applicable_parameters_total: 16,
            missing_measurements: isSankey ? 15 : 12,
            unconfigured_criteria: 0,
            coverage_pct: isSankey ? 6.25 : 25.0,
            exceeded_parameters: [],
            parameter_evaluations: [],
            triggered_rules: [],
            limitations_and_warnings: ['Irrigation guidance depends on crop tolerance.'],
          },
          aquatic_life: {
            category: 'aquatic_life',
            category_label: 'Aquatic Life',
            assessment_status: isSankey ? 'Meets configured criteria' : 'Insufficient data',
            parameters_assessed: isSankey ? 3 : 1,
            applicable_parameters_total: 3,
            missing_measurements: isSankey ? 0 : 2,
            unconfigured_criteria: 0,
            coverage_pct: isSankey ? 100 : 33.3,
            exceeded_parameters: [],
            parameter_evaluations: [],
            triggered_rules: [],
            limitations_and_warnings: ['CPCB Class D ecological criteria.'],
          },
        },
        disclaimer: 'Automated screening only.',
      } as any;
    });

    const { rerender } = render(
      <SourceInspectionPanel selectedSource={sankeySource} activeCategory="drinking_water" onClose={vi.fn()} />
    );

    // Wait for SANKEY TANK to finish loading
    await waitFor(() => expect(screen.getByText(/Available measured parameters:/i)).toBeInTheDocument());

    // Exact 3 tabs in exact order: Inspect -> Assessment -> Suitability; NO Purification or History tabs
    const tabs = screen.getAllByRole('tab');
    expect(tabs.map((t) => t.textContent?.trim())).toEqual(['Inspect', 'Assessment', 'Suitability']);
    expect(screen.queryByRole('button', { name: /Purification/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /History/i })).not.toBeInTheDocument();

    // Inspect tab: valid measurements + valid recorded zero preserved; null/NaN hidden; no Purity or Suitability blocks
    expect(screen.getByText('Potential of Hydrogen')).toBeInTheDocument();
    expect(screen.getByText('Total Coliform')).toBeInTheDocument();
    expect(screen.getByText('Iron')).toBeInTheDocument();
    expect(screen.queryByText(/Turbidity/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Arsenic/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Purity & Impurity Assessment/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Water Suitability \(4 Independent Categories\)/i)).not.toBeInTheDocument();

    // Switch to Assessment tab -> ONLY Purity & Impurity Assessment
    fireEvent.click(tabs[1]);
    expect(screen.getByText('Purity & Impurity Assessment')).toBeInTheDocument();
    expect(screen.getByText('Purity: 49%')).toBeInTheDocument();
    expect(screen.getByText('Impurity: 51%')).toBeInTheDocument();
    expect(screen.getByText('Score: 49 / 100')).toBeInTheDocument();
    expect(screen.getByText('66.7%')).toBeInTheDocument();
    expect(screen.getByText('Severity-weighted screening score (0-100).')).toBeInTheDocument();
    expect(screen.queryByText(/Available measured parameters:/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Water Suitability \(4 Independent Categories\)/i)).not.toBeInTheDocument();

    // Switch to Suitability tab -> ONLY 4 Independent Categories + domestic proxy & regulatory review disclaimers
    fireEvent.click(tabs[2]);
    expect(screen.getByText('Water Suitability (4 Independent Categories)')).toBeInTheDocument();
    expect(screen.getByText('Drinking Water')).toBeInTheDocument();
    expect(screen.getByText('Domestic Non-Drinking Use')).toBeInTheDocument();
    expect(screen.getByText('Agricultural Irrigation')).toBeInTheDocument();
    expect(screen.getByText('Aquatic Life')).toBeInTheDocument();
    expect(
      screen.getByText(/Domestic Non-Drinking uses irrigation criteria as a project-configured proxy, not an official domestic-water standard\./i)
    ).toBeInTheDocument();
    expect(screen.getByText(/DRAFT FOR TECHNICAL\/REGULATORY REVIEW/i)).toBeInTheDocument();
    expect(screen.queryByText('Purity & Impurity Assessment')).not.toBeInTheDocument();

    // Switch selected source -> Begur refreshes all 3 tabs
    rerender(<SourceInspectionPanel selectedSource={begurSource} activeCategory="drinking_water" onClose={vi.fn()} />);
    await waitFor(() => expect(screen.getByText('Water Suitability (4 Independent Categories)')).toBeInTheDocument());
    expect(screen.queryByText(/Total Coliform/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Assessment' }));
    expect(screen.getByText('Purity: 92.5%')).toBeInTheDocument();
    expect(screen.getByText('Score: 92.5 / 100')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Inspect' }));
    expect(screen.getByText(/Electric Conductivity/i)).toBeInTheDocument();
    expect(screen.getByText(/940 µS\/cm/i)).toBeInTheDocument();
    expect(screen.getByText('Iron')).toBeInTheDocument();
  });
});
