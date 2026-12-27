import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from '../App';
import * as api from '../services/api';

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => <div data-testid="leaflet-map">{children}</div>,
  TileLayer: () => null,
  CircleMarker: ({ children }: { children: React.ReactNode }) => <div data-testid="circle-marker">{children}</div>,
  Marker: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  Popup: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  useMap: () => ({ fitBounds: vi.fn() }),
}));

describe('Phase 10 Analytics & Eight AI Techniques UI', () => {
  it('navigates to Analytics and AI Techniques tabs and executes algorithms', async () => {
    vi.spyOn(api, 'subscribeToDataEvents').mockImplementation((_onUpd, onStatus) => {
      onStatus?.(true);
      return () => {};
    });

    vi.spyOn(api, 'fetchMapSources').mockResolvedValue({
      dataset_version: 1,
      cache_generation: 1,
      last_sync_at: '2026-11-28T06:00:00Z',
      total_observations: 2342,
      unique_composite_sources: 2342,
      unique_station_names: 2311,
      unique_coordinate_pairs: 2300,
      excluded_invalid_coordinates_count: 0,
      map_sources_count: 1,
      items: [
        {
          source_id: 'KA-BLR-GW-1',
          district: 'Bangalore Urban',
          water_type: 'Groundwater',
          source_agency: 'CGWB',
          station: 'Test Station A',
          latitude: 12.97,
          longitude: 77.59,
          measured_parameters_count: 10,
          observation_count: 1,
          category_statuses: {
            drinking_water: 'Exceeds configured criteria',
            domestic_non_drinking: 'Criteria not configured',
            agricultural_irrigation: 'Meets configured criteria',
            aquatic_life: 'Insufficient data',
          },
        },
      ],
    });

    vi.spyOn(api, 'fetchAnalyticsOverview').mockResolvedValue({
      dataset_version: 1,
      total_observations: 2342,
      total_columns: 60,
      numeric_columns_count: 41,
      categorical_columns_count: 14,
      total_missing_cells: 1000,
      duplicate_rows: 0,
      unique_stations: 2311,
      represented_districts: 29,
      available_parameters: [
        'State LGD Code',
        'Potential of Hydrogen (pH)',
        'Electric Conductivity (I 1/4 S/cm)',
        'Turbidity (NTU)',
        'Dynamic Custom Ion (mg/L)',
      ],
      categorical_columns: ['District', 'Water_Type'],
      workflow_stages: [{ stage: 1, name: 'Data collection and integration', status: 'implemented' }],
    });
    vi.spyOn(api, 'fetchAnalyticsSchema').mockResolvedValue({
      dataset_version: 1,
      total_columns: 60,
      numeric_columns_count: 41,
      categorical_columns_count: 14,
      categorical_columns: ['District', 'Water_Type'],
      columns: [{ column: 'Arsenic (mg/L)', missing_count: 2000, missing_pct: 85.4 }],
    });
    vi.spyOn(api, 'fetchDataQuality').mockResolvedValue({
      unique_station_names: 2311,
      exact_duplicate_rows: 0,
      negative_measurement_columns: [],
      handling_policy: 'Missing values preserved as null/NaN.',
    });
    vi.spyOn(api, 'fetchDistrictDistribution').mockResolvedValue({
      represented_districts_count: 29,
      districts: [{ district: 'Bangalore Urban', observation_count: 120 }],
      all_31_districts: [
        { district: 'Bangalore Urban', observation_count: 120 },
        { district: 'Chikkaballapura', observation_count: 0 },
        { district: 'Vijayanagara', observation_count: 0 },
      ],
    });
    vi.spyOn(api, 'fetchWaterTypeDistribution').mockResolvedValue({
      items: [{ water_type: 'Groundwater', observation_count: 2029, share_pct: 86.6 }],
    });
    vi.spyOn(api, 'fetchAgencyDistribution').mockResolvedValue({
      items: [{ agency: 'CGWB', observation_count: 2029, share_pct: 86.6 }],
    });
    vi.spyOn(api, 'fetchWaterUseSummary').mockResolvedValue({
      categories: [
        {
          category_key: 'drinking_water',
          category_label: 'Drinking Water',
          'Meets configured criteria': 1000,
          'Exceeds configured criteria': 500,
          'Insufficient data': 842,
          'Criteria not configured': 0,
        },
      ],
    });
    vi.spyOn(api, 'fetchParameterStatistics').mockResolvedValue({
      parameters: [
        {
          parameter: 'Potential of Hydrogen (pH)',
          display_name: 'Potential of Hydrogen (pH)',
          valid_count: 2300,
          valid_pct: 98.2,
          missing_count: 42,
          zero_count: 0,
          mean: 7.4,
          median: 7.4,
          std: 0.4,
          min: 5.5,
          q1: 7.1,
          q3: 7.7,
          max: 9.1,
          extreme_skew: false,
          data_quality_note: null,
        },
        {
          parameter: 'Electric Conductivity (I 1/4 S/cm)',
          display_name: 'Electric Conductivity (µS/cm)',
          unit: 'µS/cm',
          valid_count: 2031,
          valid_pct: 86.72,
          missing_count: 311,
          zero_count: 0,
          mean: 1172.38,
          median: 983.0,
          std: 890.0,
          min: 40.0,
          q1: 580.0,
          q3: 1500.0,
          max: 10950.0,
          extreme_skew: true,
          data_quality_note: "Source header contains character-encoding artifact 'I 1/4 S/cm'; displayed as µS/cm without modifying values.",
        },
      ],
    });
    vi.spyOn(api, 'fetchDataAvailability').mockResolvedValue({
      total_observations: 2342,
      total_parameters: 2,
      explanation:
        'Not every monitoring station has measurements for every water-quality parameter. Missing measurements mean that the parameter was not recorded or is unavailable in the dataset.',
      items: [
        {
          parameter: 'Potential of Hydrogen (pH)',
          display_name: 'Potential of Hydrogen (pH)',
          available_count: 2300,
          missing_count: 42,
          availability_pct: 98.2,
          missing_pct: 1.8,
        },
        {
          parameter: 'Electric Conductivity (I 1/4 S/cm)',
          display_name: 'Electric Conductivity (µS/cm)',
          available_count: 2031,
          missing_count: 311,
          availability_pct: 86.72,
          missing_pct: 13.28,
        },
      ],
    });
    vi.spyOn(api, 'fetchWaterQualityConcerns').mockResolvedValue({
      category: 'drinking_water',
      category_label: 'Drinking Water',
      total_observations: 2342,
      regulatory_use_status: 'DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED',
      items: [
        {
          parameter_column: 'Iron(mg/L)',
          parameter: 'Iron',
          display_name: 'Iron(mg/L)',
          total_observations: 2342,
          assessed_count: 803,
          exceeded_count: 218,
          meeting_count: 585,
          insufficient_data_count: 1539,
          exceedance_pct: 27.15,
          criteria_configured: true,
          criteria_provenance: '<= 0.3 mg/L — BIS IS 10500:2012',
        },
      ],
    });
    vi.spyOn(api, 'fetchKeyInsights').mockResolvedValue({
      total_observations: 2342,
      insights: [
        {
          id: 'district-coverage',
          title: 'Highest Monitoring Coverage',
          metric: '142',
          description: 'Observations recorded in Bangalore Urban.',
          text: 'Observations recorded in Bangalore Urban.',
        },
        {
          id: 'water-type-mix',
          title: 'Groundwater Records',
          metric: '86.64%',
          description: 'Of all 2,342 recorded observations.',
          text: 'Of all 2,342 recorded observations.',
        },
      ],
    });
    vi.spyOn(api, 'fetchDistributions').mockResolvedValue({
      histogram: [{ label: '7.0–7.5', count: 500 }],
    });
    vi.spyOn(api, 'fetchCategoricalDistribution').mockResolvedValue({
      items: [{ category: 'Bangalore Urban', count: 120, share_pct: 5.1 }],
    });
    vi.spyOn(api, 'fetchCorrelation').mockResolvedValue({
      features: ['EC', 'TDS'],
      heatmap_pairs: [{ x: 'EC', y: 'TDS', correlation: 0.96, sample_count: 1800 }],
    });
    vi.spyOn(api, 'fetchPCA').mockResolvedValue({
      complete_case_rows: 1580,
      explained_variance_ratio: [{ component: 'PC1', variance_ratio_pct: 42.5 }],
    });
    vi.spyOn(api, 'fetchClusters').mockResolvedValue({
      silhouette_0_9630_diagnosis: { root_cause_summary: 'Extreme Sulphate=8598.0 mg/L singleton cluster.' },
      disclaimer: 'Exploratory clustering only.',
    });
    vi.spyOn(api, 'fetchModelEvaluation').mockResolvedValue({
      models: {
        random_forest: { algorithm: 'Random Forest', target: 'water_type', test_metrics: { accuracy: 0.92 } },
      },
      disclaimer: 'Experimental models only.',
    });
    vi.spyOn(api, 'fetchOutliers').mockImplementation(async (param?: string) => {
      if (param === 'Turbidity (NTU)') {
        return {
          parameter: 'Turbidity (NTU)',
          statistical_summary: {
            parameter: 'Turbidity (NTU)',
            unit: 'NTU',
            valid_count: 500,
            missing_count: 1842,
            zero_count: 10,
            q1: 1.0,
            median: 2.5,
            q3: 5.0,
            lower_fence: -5.0,
            upper_fence: 11.0,
            flagged_count: 1,
            insufficient_data: false,
          },
          distribution_bins: [{ label: '0–5', count: 499 }],
          flagged_records: [
            {
              station: 'Turbid Station',
              district: 'Mysore',
              water_type: 'Surface water',
              parameter: 'Turbidity (NTU)',
              measured_value: 25.0,
              unit: 'NTU',
              reason: 'Statistical outlier (above upper fence)',
            },
          ],
          regulatory_evaluation: {
            configured: false,
            message: 'Regulatory threshold not configured',
            thresholds: [],
            exceedance_count: 0,
            sample_exceedances: [],
          },
        };
      }
      return {
        parameter: 'Potential of Hydrogen (pH)',
        statistical_summary: {
          parameter: 'Potential of Hydrogen (pH)',
          unit: 'pH',
          valid_count: 2300,
          missing_count: 42,
          zero_count: 0,
          q1: 7.1,
          median: 7.4,
          q3: 7.7,
          lower_fence: 6.2,
          upper_fence: 8.6,
          flagged_count: 1,
          insufficient_data: false,
        },
        distribution_bins: [{ label: '7.0–7.5', count: 500 }],
        flagged_records: [
          {
            station: 'Alkaline Well',
            district: 'Bagalkote',
            water_type: 'Groundwater',
            parameter: 'Potential of Hydrogen (pH)',
            measured_value: 9.2,
            unit: 'pH',
            reason: 'Statistical outlier (above upper fence)',
          },
        ],
        regulatory_evaluation: {
          configured: true,
          message: '10 observation(s) exceed configured regulatory criteria.',
          thresholds: ['Drinking Water (BIS IS 10500:2012): min 6.5, acceptable max 8.5 pH'],
          exceedance_count: 10,
          sample_exceedances: [],
        },
      };
    });

    vi.spyOn(api, 'fetchAIAlgorithms').mockResolvedValue({
      count: 8,
      explainability_tool: 'SHAP (not counted as a 9th algorithm)',
      algorithms: [
        { id: 'forward_chaining', name: 'Forward Chaining', group: 'Water-quality reasoning', status: 'operational' },
        { id: 'genetic_algorithm', name: 'Genetic Algorithm', group: 'Purification optimization', status: 'requires_external_cost_efficiency_inputs' },
        { id: 'random_forest', name: 'Random Forest', group: 'Experimental ML', status: 'operational' },
        { id: 'k_means', name: 'K-Means Clustering', group: 'Exploratory ML', status: 'operational' },
        { id: 'xgboost', name: 'XGBoost', group: 'Experimental ML', status: 'operational' },
      ],
    });
    vi.spyOn(api, 'fetchModelStatus').mockResolvedValue({ model_registry: [] });
    vi.spyOn(api, 'runGeneticAlgorithm').mockResolvedValue({
      algorithm: 'Genetic Algorithm',
      status: 'unavailable',
      model_version: 'ga-v1.0.0',
      source_id: 'KA-BLR-GW-1',
      observation_id: 0,
      result: { optimization_executed: false },
      evidence_and_explanations: ['Optimization not executed without cost/efficiency tables.'],
      limitations_and_warnings: ['No synthetic costs manufactured.'],
    });

    vi.spyOn(api, 'runForwardChaining').mockResolvedValue({
      algorithm: 'Forward Chaining',
      status: 'completed',
      model_version: 'fc-v1.0.0',
      source_id: 'KA-BLR-GW-1',
      observation_id: 0,
      result: {
        categories: {
          drinking_water: {
            category: 'drinking_water',
            category_label: 'Drinking Water',
            assessment_status: 'Exceeds configured criteria',
            parameters_assessed: 2,
            applicable_parameters_total: 24,
            missing_measurements: 22,
            coverage_pct: 8.3,
            exceeded_parameters: ['Total Coliform'],
            parameter_evaluations: [
              {
                parameter_column: 'Total Coliform (MPN/100mL)',
                measured_value: 240,
                unit: 'MPN/100mL',
                status: 'Exceeds configured criteria',
                criterion_applied: 'Absent / 0 MPN/100mL',
                reason: 'Exceeds drinking-water limit.',
              },
            ],
          },
          domestic_non_drinking: {
            category: 'domestic_non_drinking',
            category_label: 'Domestic Non-Drinking Use',
            assessment_status: 'Criteria not configured',
            parameters_assessed: 0,
            applicable_parameters_total: 0,
            missing_measurements: 0,
            coverage_pct: 0,
            exceeded_parameters: [],
            parameter_evaluations: [],
          },
        },
      },
      evidence_and_explanations: ['Evaluated 4 water-use categories independently.'],
      limitations_and_warnings: ['Automated screening is not a potability certification.'],
    });

    render(<App />);

    await waitFor(() => expect(screen.getByRole('button', { name: /Explore Water Map/i })).toBeInTheDocument());
    expect(screen.queryByText('Water intelligence. Made simple.')).not.toBeInTheDocument();
    expect(screen.getByText(/AquaSense AI — Karnataka Water Quality Monitoring/i)).toBeInTheDocument();
    expect(screen.getByText('Explore water quality across Karnataka.')).toBeInTheDocument();
    expect(screen.queryByText(/\bV2\b/)).not.toBeInTheDocument();

    // Four KPI cards (rendered once backend data loads) & six 3-column feature cards
    await waitFor(() => expect(screen.getByText('Total Observations')).toBeInTheDocument());
    expect(screen.getByText('Unique Water Sources')).toBeInTheDocument();
    expect(screen.getByText('Criteria Met')).toBeInTheDocument();
    expect(screen.getByText('Districts Covered')).toBeInTheDocument();
    expect(screen.getByText('Explore water sources across Karnataka.')).toBeInTheDocument();
    expect(screen.getByText('Find better nearby sources.')).toBeInTheDocument();
    expect(screen.getByText('View treatment recommendations.')).toBeInTheDocument();
    expect(screen.getByText('Explore water-quality data.')).toBeInTheDocument();
    expect(screen.getByText('Authorized Administration')).toBeInTheDocument();
    expect(screen.getByText('Manage datasets and monitor updates.')).toBeInTheDocument();

    expect(screen.queryByRole('button', { name: /^AI Techniques$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^AI Purification Assistant$/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByText(/Statewide Analytics Overview/i));

    await waitFor(() => expect(screen.getByText(/Karnataka Water Quality Analytics/i)).toBeInTheDocument());
    expect(screen.getAllByText(/Total Observations/i).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Filtered Markers Shown/i)).not.toBeInTheDocument();
    const distHeading = screen.getByText(/Water Quality Data Distribution/i);
    const paramsHeading = screen.getByText('Water Quality Parameters');
    expect(
      distHeading.compareDocumentPosition(paramsHeading) & Node.DOCUMENT_POSITION_FOLLOWING
    ).toBeTruthy();
    expect(screen.queryByText(/Key Water Quality Insights/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Highest Monitoring Coverage/i)).not.toBeInTheDocument();
    expect(screen.getByText(/Water Quality Data Availability/i)).toBeInTheDocument();
    expect(screen.getByText(/Not every monitoring station has measurements for every water-quality parameter/i)).toBeInTheDocument();
    expect(screen.getByText(/Frequently Reported Water Quality Concerns/i)).toBeInTheDocument();
    expect(screen.getByText(/Understanding Water Quality Across Four Independent Uses/i)).toBeInTheDocument();
    expect(screen.getByText(/Detailed Descriptive Statistics/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Electric Conductivity \(µS\/cm\)/i).length).toBeGreaterThan(0);

    // Correlation Analysis must be completely absent from AnalyticsPage
    expect(screen.queryByText(/Advanced Statistical Analysis/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Relationships Between Parameters/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Compare Any Two Parameters/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^spearman$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^pearson$/i })).not.toBeInTheDocument();

    // Removed components must NOT appear in Analytics
    expect(screen.queryByText(/Compare Two Districts/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Explore Any Categorical Column/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/AI & Machine Learning Insights/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/IQR & Z-Score Outlier Method Switch/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/State LGD Code/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/I 1\/4 S\/cm/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Principal Component Analysis/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Unusual Measurements & Data Quality Warnings/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Clustering & ML Model Diagnostics/i)).not.toBeInTheDocument();

    // Ensure no raw JSON is rendered in the normal UI
    expect(screen.queryByText(/"test_metrics"/i)).not.toBeInTheDocument();
  });
});
