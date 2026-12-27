import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from '../App';
import * as api from '../services/api';

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => <div data-testid="leaflet-map">{children}</div>,
  TileLayer: () => null,
  CircleMarker: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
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
    map_sources_count: 1,
    items: [
      {
        source_id: 'KA-GW-TEST1',
        station: 'Begur',
        district: 'Bangalore Urban',
        water_type: 'Groundwater',
        source_agency: 'CGWB',
        latitude: 12.88,
        longitude: 77.62,
        observation_count: 1,
        measured_parameters_count: 14,
        category_statuses: {
          drinking_water: 'Meets configured criteria',
          domestic_non_drinking: 'Criteria not configured',
          agricultural_irrigation: 'Meets configured criteria',
          aquatic_life: 'Insufficient data',
        },
      },
    ],
  }),
  subscribeToDataEvents: vi.fn().mockReturnValue(() => {}),
  fetchSourceDetail: vi.fn().mockResolvedValue({
    source: {
      source_id: 'KA-GW-TEST1',
      station: 'Begur',
      district: 'Bangalore Urban',
      district_lgd_code: 525,
      water_type: 'Groundwater',
      source_agency: 'CGWB',
      river: null,
      local_river: null,
      latitude: 12.88,
      longitude: 77.62,
      coordinate_valid: true,
      observation_count: 1,
      measured_parameters_count: 2,
    },
    observations: [
      {
        row_index: 0,
        source_id: 'KA-GW-TEST1',
        station: 'Begur',
        district: 'Bangalore Urban',
        water_type: 'Groundwater',
        source_agency: 'CGWB',
        latitude: 12.88,
        longitude: 77.62,
        measured_parameters_count: 2,
        measurements: { 'Fluoride (mg/L)': 2.4, 'Arsenic (mg/L)': null },
        anomaly_flags: [],
      },
    ],
    sampling_date_available: false,
  }),
  assessSource: vi.fn().mockResolvedValue({
    source_id: 'KA-GW-TEST1',
    observation_id: 0,
    station: 'Begur',
    district: 'Bangalore Urban',
    water_type: 'Groundwater',
    source_agency: 'CGWB',
    sampling_date_available: false,
    purity_and_impurity: {
      score_status: 'Insufficient Data',
      basis_category: 'drinking_water',
      water_quality_score: null,
      purity_pct: null,
      impurity_pct: null,
      criteria_passed_pct: 0,
      passed_count: 0,
      failed_count: 1,
      unassessed_count: 1,
      assessed_count: 1,
      critical_exceedance_capped: false,
      scoring_method_note: 'Insufficient assessed parameters.',
      criteria_pass_note: 'Criteria pass % only.',
    },
    categories: {
      drinking_water: {
        category: 'drinking_water',
        category_label: 'Drinking Water',
        assessment_status: 'Exceeds configured criteria',
        parameters_assessed: 1,
        applicable_parameters_total: 24,
        missing_measurements: 23,
        unconfigured_criteria: 0,
        coverage_pct: 4.2,
        exceeded_parameters: ['Fluoride'],
        parameter_evaluations: [
          {
            parameter_column: 'Fluoride (mg/L)',
            standard_parameter: 'Fluoride',
            measured_value: 2.4,
            unit: 'mg/L',
            status: 'Exceeds configured criteria',
            acceptable_limit: '1.0 mg/L',
            permissible_limit: '1.5 mg/L',
            within_acceptable: false,
            within_permissible: false,
            explanation: 'Exceeds permissible limit.',
            reference_standard: 'BIS IS 10500:2012',
          },
        ],
        triggered_rules: [],
        limitations_and_warnings: [],
      },
    },
    disclaimer: 'Screening only.',
  }),
  fetchPurificationRecommendations: vi.fn().mockResolvedValue({
    recommendation_id: 'REC-1',
    generated_at: '2026-12-13T09:00:00Z',
    water_quality_dataset_version: 1,
    purification_dataset_version: 1,
    source_id: 'KA-GW-TEST1',
    station: 'Begur',
    district: 'Bangalore Urban',
    water_type: 'Groundwater',
    intended_water_use: 'drinking_water',
    intended_water_use_label: 'Drinking Water',
    scale: 'community',
    assessment_status: 'Exceeds configured criteria',
    exceeded_parameters: ['Fluoride'],
    insufficient_evidence_parameters: [],
    recommendations: [
      {
        target_contaminant: 'Fluoride',
        measured_value: 2.4,
        unit: 'mg/L',
        applicable_reference_criterion: '1.5 mg/L',
        treatment_method: 'Adsorption; Reverse Osmosis',
        purification_substance_or_medium: 'Activated Alumina',
        reason_for_recommendation: 'Exceeds drinking-water criterion.',
        treatment_mechanism: 'Adsorption onto activated alumina.',
        operating_conditions: 'pH 5.5-6.5',
        dosage: 'Not specified in supplied reference',
        contact_time: 'Not specified',
        expected_removal_efficiency: 'Not specified',
        limitations: 'Requires regeneration and lab testing.',
        safety_considerations: 'Verify post-treatment fluoride.',
        reference_information: 'BIS IS 10500:2012',
      },
    ],
    compatibility_and_sequencing: {
      csp_satisfied_constraints: [],
      csp_unsatisfied_constraints: [],
      excluded_options: [],
      multi_contaminant_notes: [],
      forward_chaining_rules_count: 1,
    },
    limitations_and_warnings: [],
    disclaimer: 'Lab verification required.',
  }),
  downloadSourcePdfReport: vi.fn().mockResolvedValue(undefined),
  downloadPurificationPdfReport: vi.fn().mockResolvedValue(undefined),
  fetchAlternativeSources: vi.fn(),
  fetchKnowledgeStatus: vi.fn().mockResolvedValue({
    index_version: 1,
    purification_dataset_version: 1,
    embedding_model_version: 'tfidf-dense-v1.0.0',
    indexed_records_count: 90,
    last_indexed_at: '2026-11-27T12:00:00Z',
  }),
  listConversations: vi.fn().mockResolvedValue([]),
  deleteConversation: vi.fn().mockResolvedValue(undefined),
  sendChatMessage: vi.fn().mockResolvedValue({
    conversation_id: 'CONV-TEST1',
    mode: 'general',
    answer: 'Fluoride purification methods: Adsorption; Nalgonda treatment; reverse osmosis.',
    dataset_facts: ['Fluoride: Adsorption; reverse osmosis'],
    assessment_facts: [],
    unavailable_information: ['Universal dosages not specified.'],
    citations: [
      {
        record_id: 'PUR-018',
        source_dataset: 'AquaSense_AI_Master_Purification_Knowledge_DRAFT.csv',
        parameter: 'Fluoride',
        treatment_method: 'Adsorption; Nalgonda treatment; reverse osmosis',
        reference_field: 'Purification_Methods',
        excerpt: 'Activated alumina; alum; lime',
        similarity_score: 0.72,
      },
    ],
    insufficient_evidence: false,
    knowledge_index_version: 1,
    purification_dataset_version: 1,
    water_quality_dataset_version: 1,
    disclaimer: 'Grounded in retrieved records.',
  }),
}));

describe('Water Purification Page & Removed Public Chatbot/AI Nav', () => {
  it('hides AI Techniques and AI Purification Assistant from public nav and renders Water Purification with PDF button', async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByText('Dataset v1')).toBeInTheDocument());

    expect(screen.queryByText('AI Techniques')).not.toBeInTheDocument();
    expect(screen.queryByText('AI Purification Assistant')).not.toBeInTheDocument();

    fireEvent.click(screen.getAllByRole('button', { name: /^Water Purification$/i })[0]);

    await waitFor(() => {
      expect(screen.getByText(/Water Purification & Drinking-Water Treatment Guidance/i)).toBeInTheDocument();
      expect(screen.getAllByText(/Activated Alumina/i).length).toBeGreaterThan(0);
    });

    // Missing Arsenic (null) must be hidden from available measurements
    expect(screen.queryByText('Arsenic (mg/L)')).not.toBeInTheDocument();
    expect(screen.getByText('Fluoride (mg/L)')).toBeInTheDocument();

    const purBtn = screen.getByRole('button', { name: /Generate Water Purification Report \(PDF\)/i });
    expect(purBtn).toBeInTheDocument();
    expect(
      screen.getByText(
        /Generate a detailed Water Purification Report containing source details, recorded water parameters, drinking-water assessment, purification methods, substances, treatment mechanisms, operating conditions, safety considerations and post-treatment verification requirements\./i
      )
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Generate Water Quality Report \(PDF\)/i })).not.toBeInTheDocument();
    fireEvent.click(purBtn);
    await waitFor(() => {
      expect(vi.mocked(api.downloadPurificationPdfReport)).toHaveBeenCalledWith('KA-GW-TEST1', 'Begur');
    });
    expect(vi.mocked(api.downloadSourcePdfReport)).not.toHaveBeenCalled();
    expect(screen.queryByLabelText('Treatment Scale')).not.toBeInTheDocument();
    expect(screen.queryByText(/Household \/ Point-of-Use Scale/i)).not.toBeInTheDocument();
    expect(vi.mocked(api.fetchPurificationRecommendations)).toHaveBeenCalledWith('KA-GW-TEST1', 'drinking_water');

    // District dropdown displays All Districts (31) and includes Chikkaballapura and Vijayanagara alphabetically
    const distSelect = screen.getByLabelText('District') as HTMLSelectElement;
    expect(distSelect.options[0].textContent).toBe('All Districts (31)');
    const distValues = Array.from(distSelect.options).map((o) => o.value).filter(Boolean);
    expect(distValues).toHaveLength(31);
    expect(distValues).toContain('Chikkaballapura');
    expect(distValues).toContain('Vijayanagara');
    expect([...distValues].sort((a, b) => a.localeCompare(b))).toEqual(distValues);

    // Selecting Chikkaballapura keeps district visible, disables source control, and hides measurements/recommendations
    fireEvent.change(distSelect, { target: { value: 'Chikkaballapura' } });
    expect(distSelect.value).toBe('Chikkaballapura');
    expect(
      screen.getByText('No water-quality sources are currently available for this district.')
    ).toBeInTheDocument();
    expect(screen.getByLabelText('Water Source')).toBeDisabled();
    expect(screen.queryByLabelText('Treatment Scale')).not.toBeInTheDocument();
    expect(screen.queryByText(/Available Water-Quality Measurements/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Purification Recommendations \(Drinking-Water Target\)/i)).not.toBeInTheDocument();

    // Selecting Vijayanagara also displays the empty state
    fireEvent.change(distSelect, { target: { value: 'Vijayanagara' } });
    expect(distSelect.value).toBe('Vijayanagara');
    expect(
      screen.getByText('No water-quality sources are currently available for this district.')
    ).toBeInTheDocument();
    expect(screen.getByLabelText('Water Source')).toBeDisabled();

    // Selecting Bangalore Urban restores source, enabled controls, measurements, and purification recommendations
    fireEvent.change(distSelect, { target: { value: 'Bangalore Urban' } });
    await waitFor(() => {
      expect(screen.getByLabelText('Water Source')).not.toBeDisabled();
      expect(screen.queryByLabelText('Treatment Scale')).not.toBeInTheDocument();
      expect(screen.getByText('Fluoride (mg/L)')).toBeInTheDocument();
      expect(screen.getAllByText(/Activated Alumina/i).length).toBeGreaterThan(0);
    });
  });

  it('normalizes EC name, formats measurements to max 2 decimals, flags Arsenic=0 uncertainty, and shows regulatory notice once', async () => {
    vi.mocked(api.fetchSourceDetail).mockResolvedValueOnce({
      source: {
        source_id: 'KA-GW-TEST1',
        station: 'Begur',
        district: 'Bangalore Urban',
        district_lgd_code: 525,
        water_type: 'Groundwater',
        source_agency: 'CGWB',
        river: null,
        local_river: null,
        latitude: 12.88,
        longitude: 77.62,
        coordinate_valid: true,
        observation_count: 1,
        measured_parameters_count: 5,
      },
      observations: [
        {
          row_index: 0,
          source_id: 'KA-GW-TEST1',
          station: 'Begur',
          district: 'Bangalore Urban',
          water_type: 'Groundwater',
          source_agency: 'CGWB',
          latitude: 12.88,
          longitude: 77.62,
          measured_parameters_count: 5,
          measurements: {
            'Electric Conductivity (I 1/4 S/cm)': 1648.2472727272727,
            'Total Dissolved Solids (mg/L)': 1876.6666666666667,
            'Chloride (mg/L)': 1870.9499999999998,
            'Arsenic (mg/L)': 0,
            'Uranium(mg/L)': null,
          },
          anomaly_flags: [],
        },
      ],
      sampling_date_available: false,
    });

    vi.mocked(api.assessSource).mockResolvedValueOnce({
      source_id: 'KA-GW-TEST1',
      observation_id: 0,
      station: 'Begur',
      district: 'Bangalore Urban',
      water_type: 'Groundwater',
      source_agency: 'CGWB',
      sampling_date_available: false,
      regulatory_use_status: 'DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED.',
      categories: {
        drinking_water: {
          category: 'drinking_water',
          category_label: 'Drinking Water',
          assessment_status: 'Exceeds configured criteria',
          parameters_assessed: 2,
          applicable_parameters_total: 24,
          missing_measurements: 21,
          unconfigured_criteria: 1,
          coverage_pct: 8.3,
          exceeded_parameters: ['Chloride'],
          parameter_evaluations: [
            {
              parameter_column: 'Arsenic (mg/L)',
              standard_parameter: 'Arsenic',
              measured_value: 0,
              unit: 'mg/L',
              status: 'Qualified / Requires verification',
              acceptable_limit: '≤ 0.01 mg/L',
              permissible_limit: '≤ 0.05 mg/L',
              within_acceptable: null,
              within_permissible: null,
              explanation:
                'Recorded value is 0 mg/L; detection limits and encoding are unverified in the dataset.',
              reference_standard: 'BIS IS 10500:2012',
            },
          ],
          triggered_rules: [],
          limitations_and_warnings: [],
        },
      } as any,
      disclaimer: 'Screening only.',
    });

    vi.mocked(api.fetchPurificationRecommendations).mockResolvedValueOnce({
      recommendation_id: 'REC-2',
      generated_at: '2026-12-13T09:00:00Z',
      water_quality_dataset_version: 1,
      purification_dataset_version: 1,
      source_id: 'KA-GW-TEST1',
      station: 'Begur',
      district: 'Bangalore Urban',
      water_type: 'Groundwater',
      intended_water_use: 'drinking_water',
      intended_water_use_label: 'Drinking Water',
      scale: 'community',
      regulatory_use_status: 'DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED.',
      assessment_status: 'Exceeds configured criteria',
      exceeded_parameters: ['Chloride', 'Total Dissolved Solids (TDS)'],
      insufficient_evidence_parameters: [],
      recommendations: [
        {
          target_contaminant: 'Chloride',
          measured_value: 1870.9499999999998,
          unit: 'mg/L',
          applicable_reference_criterion: '≤ 1000 mg/L',
          treatment_method: 'Reverse osmosis (RO)',
          purification_substance_or_medium: 'RO membrane',
          reason_for_recommendation: 'Exceeds limit.',
          treatment_mechanism: 'Membrane separation.',
          operating_conditions: 'Pre-filtration required.',
          dosage: 'Engineering design required',
          contact_time: 'Not specified',
          expected_removal_efficiency: 'Not specified',
          limitations: 'Generates brine reject.',
          safety_considerations: 'Verify permeate mineral stability.',
          reference_information: 'BIS IS 10500:2012',
          master_audit_status: 'VALIDATED',
          regulatory_use_status: 'DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED.',
        },
        {
          target_contaminant: 'Total Dissolved Solids (TDS)',
          measured_value: 1876.6666666666667,
          unit: 'mg/L',
          applicable_reference_criterion: '≤ 2000 mg/L',
          treatment_method: 'Reverse osmosis (RO)',
          purification_substance_or_medium: 'Membrane filtration',
          reason_for_recommendation: 'Elevated TDS.',
          treatment_mechanism: 'Desalination.',
          operating_conditions: 'Monitor feed conductivity.',
          dosage: 'Engineering design required',
          contact_time: 'Not specified',
          expected_removal_efficiency: 'Not specified',
          limitations: 'Requires remineralization.',
          safety_considerations: 'Avoid corrosive low-TDS permeate.',
          reference_information: 'WHO Annex 5',
          master_audit_status: 'VALIDATED',
          regulatory_use_status: 'DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED.',
        },
      ],
      compatibility_and_sequencing: {
        csp_satisfied_constraints: [],
        csp_unsatisfied_constraints: [],
        excluded_options: [],
        multi_contaminant_notes: [],
        forward_chaining_rules_count: 2,
      },
      limitations_and_warnings: [],
    });

    render(<App />);
    await waitFor(() => expect(screen.getByText('Dataset v1')).toBeInTheDocument());
    fireEvent.click(screen.getAllByRole('button', { name: /^Water Purification$/i })[0]);

    await waitFor(() => {
      expect(screen.getByText('Electrical Conductivity (µS/cm)')).toBeInTheDocument();
    });

    expect(screen.queryByText(/I 1\/4 S\/cm/)).not.toBeInTheDocument();
    expect(screen.getByText('1648.25')).toBeInTheDocument();
    expect(screen.getByText('1876.67')).toBeInTheDocument();
    expect(screen.getByText('1870.95')).toBeInTheDocument();
    expect(screen.getByText('Zero value — verification required')).toBeInTheDocument();
    expect(screen.getByText(/detection limits and encoding are unverified/i)).toBeInTheDocument();
    // Regulatory draft banner shown ONLY once near the top, not repeated inside both cards
    expect(screen.getAllByText(/DRAFT FOR TECHNICAL\/REGULATORY REVIEW/i)).toHaveLength(1);
    expect(screen.getByText(/Verify permeate mineral stability/i)).toBeInTheDocument();
    expect(screen.getByText(/Generates brine reject/i)).toBeInTheDocument();
  });
});
