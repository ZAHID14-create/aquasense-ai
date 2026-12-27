import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from '../App';
import { AlternativeSourcesPage } from '../components/AlternativeSourcesPage';
import * as api from '../services/api';

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => <div data-testid="leaflet-map">{children}</div>,
  TileLayer: () => null,
  CircleMarker: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  Marker: ({ children, icon }: { children: React.ReactNode; icon?: { options?: { html?: string } } }) => (
    <div data-testid="leaflet-marker" data-marker-html={icon?.options?.html ?? ''}>
      {children}
    </div>
  ),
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
        source_id: 'KA-GW-EXCEED1',
        station: 'Test Impure Station',
        district: 'Bangalore Urban',
        water_type: 'Groundwater',
        source_agency: 'CGWB',
        latitude: 12.97,
        longitude: 77.59,
        observation_count: 1,
        measured_parameters_count: 14,
        category_statuses: {
          drinking_water: 'Exceeds configured criteria',
          domestic_non_drinking: 'Criteria not configured',
          agricultural_irrigation: 'Meets configured criteria',
          aquatic_life: 'Insufficient data',
        },
      },
    ],
  }),
  subscribeToDataEvents: vi.fn().mockReturnValue(() => {}),
  fetchSourceDetail: vi.fn(),
  assessSource: vi.fn(),
  runForwardChaining: vi.fn(),
  runConstraintSatisfaction: vi.fn(),
  fetchPurificationRecommendations: vi.fn().mockResolvedValue({
    recommendation_id: 'REC-TEST123',
    generated_at: '2026-11-27T12:00:00Z',
    water_quality_dataset_version: 1,
    purification_dataset_version: 1,
    source_id: 'KA-GW-EXCEED1',
    station: 'Test Impure Station',
    district: 'Bangalore Urban',
    water_type: 'Groundwater',
    intended_water_use: 'drinking_water',
    intended_water_use_label: 'Drinking Water (BIS IS 10500)',
    scale: 'community',
    assessment_status: 'Exceeds configured criteria',
    exceeded_parameters: ['Chloride'],
    insufficient_evidence_parameters: [],
    recommendations: [
      {
        target_contaminant: 'Chloride',
        measured_value: 1200,
        unit: 'mg/L',
        applicable_reference_criterion: '≤ 1000 mg/L',
        treatment_method: 'Reverse osmosis (RO); nanofiltration',
        purification_substance_or_medium: 'Membrane media',
        reason_for_recommendation: 'Exceeds permissible limit',
        treatment_mechanism: 'Salinity removal',
        operating_conditions: 'Select after pilot testing',
        dosage: 'Not specified in supplied reference — Requires engineering design and laboratory validation',
        contact_time: 'Not specified in supplied reference — Requires engineering design and laboratory validation',
        expected_removal_efficiency: 'Not specified in supplied reference — Requires engineering design and laboratory validation',
        limitations: 'Requires brine management',
        safety_considerations: 'Verify mineral balance',
        reference_information: 'BIS IS 10500:2012',
      },
    ],
    compatibility_and_sequencing: {
      csp_satisfied_constraints: ['Matched verified treatment guidance'],
      csp_unsatisfied_constraints: [],
      excluded_options: [],
      multi_contaminant_notes: [],
      forward_chaining_rules_count: 1,
    },
    limitations_and_warnings: [],
  }),
  fetchAlternativeSources: vi.fn().mockResolvedValue({
    water_quality_dataset_version: 1,
    purification_dataset_version: 1,
    water_use_category: 'drinking_water',
    same_district_restricted: true,
    district: 'Bangalore Urban',
    selected_source: {
      source_id: 'KA-GW-EXCEED1',
      station: 'Test Impure Station',
      district: 'Bangalore Urban',
      water_type: 'Groundwater',
      source_agency: 'CGWB',
      latitude: 12.97,
      longitude: 77.59,
      assessment_status: 'Exceeds configured criteria',
      exceedance_count: 1,
      severity_score: 0.2,
      key_measurements: { 'Chloride (mg/L)': 1200 },
    },
    message: null,
    excluded_insufficient_or_incomparable_count: 2,
    ranked_alternatives: [
      {
        rank: 1,
        source_id: 'KA-GW-CLEAN1',
        station: 'Begur Clean',
        district: 'Bangalore Urban',
        water_type: 'Groundwater',
        source_agency: 'CGWB',
        latitude: 12.88,
        longitude: 77.62,
        distance_km: 10.5,
        sampling_date: null,
        assessment_status: 'Meets configured criteria',
        exceedance_count: 0,
        exceeded_parameters: [],
        severity_score: 0,
        parameters_assessed: 12,
        applicable_parameters_total: 24,
        missing_measurements: 12,
        data_completeness_pct: 50,
        shared_measured_parameters: 10,
        reasons: ['Meets configured criteria for the selected use category.'],
        limitations: ['Sampling dates are absent.'],
        key_measurements: { 'Chloride (mg/L)': 85 },
      },
    ],
    ranking_explanation: 'Ranked strictly within Bangalore Urban.',
  }),
}));

describe('Phase 6 Alternative Water Sources & Purification UI', () => {
  it('switches to Alternative Water Sources page and renders ranked alternatives without comparison or purification UI', async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByText('Dataset v1')).toBeInTheDocument());

    fireEvent.click(screen.getAllByText('Alternative Water Sources')[0]);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Alternative Water Sources' })).toBeInTheDocument();
      expect(screen.getByText(/Find nearby water sources that meet the selected water-use criteria\./i)).toBeInTheDocument();
      expect(screen.queryByText('Intelligent Purification Recommendations')).not.toBeInTheDocument();
      expect(screen.queryByLabelText('Treatment Scale (CSP)')).not.toBeInTheDocument();
      expect(screen.queryByText('Side-by-Side Source Comparison')).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /Compare/i })).not.toBeInTheDocument();
      expect(screen.getByText('All Districts (31)')).toBeInTheDocument();
      expect(screen.getAllByText('Begur Clean').length).toBeGreaterThanOrEqual(2);
      expect(screen.getAllByText(/10\.50 km/).length).toBeGreaterThanOrEqual(2);
      expect(screen.getByText(/Blue glow — Selected Water Source/i)).toBeInTheDocument();
      expect(screen.getByText(/Light-green glow — Rank #1 Alternative/i)).toBeInTheDocument();
      expect(screen.getByText(/Normal green — Other Eligible Alternatives/i)).toBeInTheDocument();
    });
  });

  it('keeps selected source synchronized with dropdown, district changes, and category switches even when initialSourceId is set', async () => {
    const multiSources = [
      {
        source_id: 'KA-CHM-SW-1',
        station: 'CAUVERY AT AJJIBORE (BANGALORE)',
        district: 'Chamarajanagara',
        water_type: 'Surface water',
        source_agency: 'CPCB',
        latitude: 12.1,
        longitude: 77.3,
        observation_count: 1,
        measured_parameters_count: 10,
        category_statuses: {
          drinking_water: 'Exceeds configured criteria' as const,
          domestic_non_drinking: 'Criteria not configured' as const,
          agricultural_irrigation: 'Meets configured criteria' as const,
          aquatic_life: 'Meets configured criteria' as const,
        },
      },
      {
        source_id: 'KA-BLR-SW-1',
        station: 'ABBIGERE LAKE',
        district: 'Bangalore Urban',
        water_type: 'Surface water',
        source_agency: 'CPCB',
        latitude: 13.08,
        longitude: 77.52,
        observation_count: 1,
        measured_parameters_count: 12,
        category_statuses: {
          drinking_water: 'Exceeds configured criteria' as const,
          domestic_non_drinking: 'Criteria not configured' as const,
          agricultural_irrigation: 'Meets configured criteria' as const,
          aquatic_life: 'Meets configured criteria' as const,
        },
      },
      {
        source_id: 'KA-BLR-SW-2',
        station: 'SANKEY TANK',
        district: 'Bangalore Urban',
        water_type: 'Surface water',
        source_agency: 'CPCB',
        latitude: 13.01,
        longitude: 77.57,
        observation_count: 1,
        measured_parameters_count: 14,
        category_statuses: {
          drinking_water: 'Exceeds configured criteria' as const,
          domestic_non_drinking: 'Criteria not configured' as const,
          agricultural_irrigation: 'Meets configured criteria' as const,
          aquatic_life: 'Meets configured criteria' as const,
        },
      },
    ];

    vi.mocked(api.fetchAlternativeSources).mockImplementation(async (sid: string, cat: string) => {
      const src = multiSources.find((s) => s.source_id === sid) ?? multiSources[0];
      return {
        water_quality_dataset_version: 1,
        purification_dataset_version: 1,
        water_use_category: cat as any,
        regulatory_use_status:
          'DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED; do not use as sole basis for public-health or regulatory pass/fail decisions.',
        same_district_restricted: true,
        district: src.district,
        selected_source: {
          source_id: src.source_id,
          station: src.station,
          district: src.district,
          water_type: src.water_type,
          source_agency: src.source_agency,
          latitude: src.latitude,
          longitude: src.longitude,
          assessment_status: src.category_statuses[cat as keyof typeof src.category_statuses],
          exceedance_count: 1,
          severity_score: 0.2,
          key_measurements: {},
        },
        message: null,
        excluded_insufficient_or_incomparable_count: 0,
        ranked_alternatives: [
          {
            rank: 1,
            source_id: 'KA-BLR-GW-CLEAN',
            station: 'Begur Clean',
            district: src.district,
            water_type: 'Groundwater',
            source_agency: 'CGWB',
            latitude: 12.88,
            longitude: 77.62,
            distance_km: 8.25,
            sampling_date: null,
            assessment_status: 'Meets configured criteria',
            exceedance_count: 0,
            exceeded_parameters: [],
            severity_score: 0,
            parameters_assessed: 12,
            applicable_parameters_total: 24,
            missing_measurements: 12,
            data_completeness_pct: 50,
            shared_measured_parameters: 8,
            purity_and_impurity: {
              score_status: 'Computed' as const,
              basis_category: cat,
              water_quality_score: 92,
              purity_pct: 92,
              impurity_pct: 8,
              criteria_passed_pct: 100,
              passed_count: 12,
              failed_count: 0,
              unassessed_count: 12,
              assessed_count: 12,
              critical_exceedance_capped: false,
              scoring_method_note: 'Test note',
              criteria_pass_note: 'Test pass note',
            },
            reasons: ['Meets configured criteria.'],
            limitations: [],
            key_measurements: {},
          },
          {
            rank: 2,
            source_id: 'KA-BLR-GW-SECOND',
            station: 'HSR Clean',
            district: src.district,
            water_type: 'Groundwater',
            source_agency: 'CGWB',
            latitude: 12.91,
            longitude: 77.64,
            distance_km: 12.4,
            sampling_date: null,
            assessment_status: 'Meets configured criteria',
            exceedance_count: 0,
            exceeded_parameters: [],
            severity_score: 0,
            parameters_assessed: 12,
            applicable_parameters_total: 24,
            missing_measurements: 12,
            data_completeness_pct: 50,
            shared_measured_parameters: 8,
            purity_and_impurity: {
              score_status: 'Computed' as const,
              basis_category: cat,
              water_quality_score: 90,
              purity_pct: 90,
              impurity_pct: 10,
              criteria_passed_pct: 100,
              passed_count: 12,
              failed_count: 0,
              unassessed_count: 12,
              assessed_count: 12,
              critical_exceedance_capped: false,
              scoring_method_note: 'Test note',
              criteria_pass_note: 'Test pass note',
            },
            reasons: ['Meets configured criteria.'],
            limitations: [],
            key_measurements: {},
          },
        ],
        ranking_explanation: 'Ranked strictly within district.',
      };
    });

    render(
      <AlternativeSourcesPage
        allSources={multiSources}
        initialSourceId="KA-CHM-SW-1"
        datasetVersion={1}
      />
    );

    await waitFor(() =>
      expect(screen.getByText('Selected Source: CAUVERY AT AJJIBORE (BANGALORE)')).toBeInTheDocument()
    );

    // Change district to Bangalore Urban -> updates to first source in Bangalore Urban (ABBIGERE LAKE) and does NOT snap back
    fireEvent.change(screen.getByLabelText('Filter Source List by District'), {
      target: { value: 'Bangalore Urban' },
    });
    await waitFor(() =>
      expect(screen.getByText('Selected Source: ABBIGERE LAKE')).toBeInTheDocument()
    );
    expect((screen.getByLabelText('Selected Water Source') as HTMLSelectElement).value).toBe('KA-BLR-SW-1');

    // Select SANKEY TANK -> updates panel to SANKEY TANK and stays synchronized
    fireEvent.change(screen.getByLabelText('Selected Water Source'), {
      target: { value: 'KA-BLR-SW-2' },
    });
    await waitFor(() =>
      expect(screen.getByText('Selected Source: SANKEY TANK')).toBeInTheDocument()
    );

    // Switch category -> selected source remains SANKEY TANK and no comparison UI appears
    fireEvent.change(screen.getByLabelText('Intended Water-Use Category'), {
      target: { value: 'agricultural_irrigation' },
    });
    expect(screen.queryByLabelText('Treatment Scale (CSP)')).not.toBeInTheDocument();
    expect(screen.queryByText('Side-by-Side Source Comparison')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Compare/i })).not.toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByText('Selected Source: SANKEY TANK')).toBeInTheDocument()
    );
    expect(screen.queryByText(/Regulatory Use Status:/i)).not.toBeInTheDocument();

    // Verify selected blue glow, Rank #1 light-green glow, Rank #2 normal green, and Rank #1 popup details
    const markers = screen.getAllByTestId('leaflet-marker');
    expect(markers).toHaveLength(3);
    expect(markers[0].getAttribute('data-marker-html')).toContain('rgba(37, 99, 235, 0.35)');
    expect(markers[1].getAttribute('data-marker-html')).toContain('rgba(74, 222, 128, 0.5)');
    expect(markers[1].getAttribute('data-marker-html')).toContain('#16a34a');
    expect(markers[2].getAttribute('data-marker-html')).toContain('0 1px 3px rgba(0,0,0,0.35)');
    expect(markers[2].getAttribute('data-marker-html')).not.toContain('rgba(74, 222, 128');
    expect(markers[1].textContent).toContain('Begur Clean');
    expect(markers[1].textContent).toContain('#1');
    expect(markers[1].textContent).toContain('Bangalore Urban');
    expect(markers[1].textContent).toContain('Groundwater');
    expect(markers[1].textContent).toContain('Purity: 92%');
    expect(markers[1].textContent).toContain('Impurity: 8%');
    expect(markers[1].textContent).toContain('8.25 km');

    // District dropdown displays "All Districts (31)" + all 31 Karnataka districts including Chikkaballapura and Vijayanagara
    const distSelect = screen.getByLabelText('Filter Source List by District') as HTMLSelectElement;
    expect(distSelect.options[0].textContent).toBe('All Districts (31)');
    const distValues = Array.from(distSelect.options).map((o) => o.value).filter(Boolean);
    expect(distValues).toHaveLength(31);
    expect(distValues).toContain('Chikkaballapura');
    expect(distValues).toContain('Vijayanagara');
    expect([...distValues].sort((a, b) => a.localeCompare(b))).toEqual(distValues);

    // Select Chikkaballapura -> shows empty state and hides map/fake sources
    fireEvent.change(distSelect, { target: { value: 'Chikkaballapura' } });
    expect(distSelect.value).toBe('Chikkaballapura');
    expect(
      screen.getByText('No water-quality monitoring records are currently available for this district.')
    ).toBeInTheDocument();
    expect(screen.queryByText(/Selected Source:/i)).not.toBeInTheDocument();
    expect(screen.queryByTestId('leaflet-map')).not.toBeInTheDocument();

    // Select Vijayanagara -> shows empty state and hides map/fake sources
    fireEvent.change(distSelect, { target: { value: 'Vijayanagara' } });
    expect(distSelect.value).toBe('Vijayanagara');
    expect(
      screen.getByText('No water-quality monitoring records are currently available for this district.')
    ).toBeInTheDocument();
    expect(screen.queryByTestId('leaflet-map')).not.toBeInTheDocument();

    // Switch back to Bangalore Urban -> restores source list, alternatives table, and map without Regulatory Use Status banner
    fireEvent.change(distSelect, { target: { value: 'Bangalore Urban' } });
    await waitFor(() =>
      expect(screen.getByText('Selected Source: ABBIGERE LAKE')).toBeInTheDocument()
    );
    expect(screen.getByTestId('leaflet-map')).toBeInTheDocument();
    expect(screen.queryByText(/Regulatory Use Status:/i)).not.toBeInTheDocument();
  });
});
