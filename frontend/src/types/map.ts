export type WaterUseCategoryKey =
  | 'drinking_water'
  | 'domestic_non_drinking'
  | 'agricultural_irrigation'
  | 'aquatic_life';

export type AssessmentStatus =
  | 'Meets configured criteria'
  | 'Exceeds configured criteria'
  | 'Insufficient data'
  | 'Criteria not configured';

export interface MapSourceItem {
  source_id: string;
  station: string;
  district: string;
  water_type: string;
  source_agency: string;
  latitude: number;
  longitude: number;
  observation_count: number;
  measured_parameters_count: number;
  category_statuses: Record<WaterUseCategoryKey, AssessmentStatus>;
}

export interface MapSourcesResponse {
  dataset_version: number;
  cache_generation: number;
  last_sync_at: string | null;
  total_observations: number;
  unique_station_names: number;
  unique_composite_sources: number;
  unique_coordinate_pairs: number;
  excluded_invalid_coordinates_count: number;
  map_sources_count: number;
  items: MapSourceItem[];
}

export interface WaterQualityObservation {
  row_index: number;
  source_id: string;
  station: string | null;
  district: string | null;
  water_type: string | null;
  source_agency: string | null;
  latitude: number | null;
  longitude: number | null;
  measured_parameters_count: number;
  measurements: Record<string, number | null>;
  anomaly_flags: Array<{ column: string; value: number; flag: string; detail: string }>;
}

export interface WaterSourceDetailResponse {
  source: {
    source_id: string;
    station: string;
    state?: string | null;
    district: string;
    district_lgd_code: number | null;
    tehsil?: string | null;
    block?: string | null;
    village?: string | null;
    water_type: string;
    source_agency: string;
    river: string | null;
    local_river: string | null;
    latitude: number | null;
    longitude: number | null;
    coordinate_valid: boolean;
    observation_count: number;
    measured_parameters_count: number;
  };
  observations: WaterQualityObservation[];
  sampling_date_available: boolean;
}

export interface ParameterEvaluation {
  parameter_column: string;
  standard_parameter: string;
  measured_value: number | null;
  unit: string | null;
  status: string;
  acceptable_limit: string | null;
  permissible_limit: string | null;
  within_acceptable: boolean | null;
  within_permissible: boolean | null;
  explanation: string;
  reference_standard: string | null;
}

export interface CategoryAssessment {
  category: WaterUseCategoryKey;
  category_label: string;
  assessment_status: AssessmentStatus;
  parameters_assessed: number;
  applicable_parameters_total: number;
  missing_measurements: number;
  unconfigured_criteria: number;
  coverage_pct: number;
  exceeded_parameters: string[];
  parameter_evaluations: ParameterEvaluation[];
  triggered_rules: Array<Record<string, unknown>>;
  limitations_and_warnings: string[];
}

export interface PurityAndImpurity {
  score_status: 'Computed' | 'Insufficient Data';
  basis_category: string;
  water_quality_score: number | null;
  purity_pct: number | null;
  impurity_pct: number | null;
  criteria_passed_pct: number | null;
  passed_count: number;
  failed_count: number;
  unassessed_count: number;
  assessed_count: number;
  critical_exceedance_capped: boolean;
  scoring_method_note: string;
  criteria_pass_note: string;
}

export interface MultiUseAssessmentResponse {
  source_id: string;
  observation_id: number | null;
  station: string | null;
  district: string | null;
  water_type: string | null;
  source_agency: string | null;
  sampling_date_available: boolean;
  dataset_version?: number;
  purity_and_impurity?: PurityAndImpurity | null;
  regulatory_use_status?: string | null;
  domestic_proxy_disclaimer?: string | null;
  categories: Record<WaterUseCategoryKey, CategoryAssessment>;
  disclaimer: string;
}

export interface AIAlgorithmResponse {
  algorithm: string;
  status: string;
  model_version: string;
  source_id: string | null;
  observation_id: number | null;
  result: Record<string, unknown>;
  evidence_and_explanations: string[];
  limitations_and_warnings: string[];
}

export interface PurificationRecommendationItem {
  target_contaminant: string;
  measured_value: number | null;
  unit: string;
  applicable_reference_criterion: string;
  treatment_method: string;
  purification_substance_or_medium: string;
  reason_for_recommendation: string;
  treatment_mechanism: string;
  operating_conditions: string;
  dosage: string;
  contact_time: string;
  expected_removal_efficiency: string;
  limitations: string;
  safety_considerations: string;
  reference_information: string;
  domestic_use_assessment_status?: string;
  domestic_use_criteria_source?: string;
  source_version_difference_flag?: string;
  drinking_threshold_conflict_status?: string;
  master_audit_status?: string;
  regulatory_use_status?: string;
  official_reference_urls_checked?: string;
}

export interface PurificationRecommendationResponse {
  recommendation_id: string;
  generated_at: string;
  water_quality_dataset_version: number;
  purification_dataset_version: number;
  source_id: string;
  station: string | null;
  district: string | null;
  water_type: string | null;
  intended_water_use: WaterUseCategoryKey;
  intended_water_use_label: string;
  scale: 'community' | 'household';
  assessment_status: AssessmentStatus;
  exceeded_parameters: string[];
  insufficient_evidence_parameters: string[];
  regulatory_use_status?: string | null;
  domestic_proxy_disclaimer?: string | null;
  recommendations: PurificationRecommendationItem[];
  compatibility_and_sequencing: {
    csp_satisfied_constraints: string[];
    csp_unsatisfied_constraints: string[];
    excluded_options: Array<{ parameter: string; methods: string; reason: string }>;
    multi_contaminant_notes: string[];
    forward_chaining_rules_count: number;
  };
  limitations_and_warnings: string[];
}

export interface AlternativeParameterEvaluation {
  dataset_column: string;
  standard_parameter: string;
  unit?: string;
  measured_value: number | null;
  status: string;
  criterion_applied?: string;
  reason?: string;
}

export interface AlternativeCandidate {
  rank: number;
  source_id: string;
  station: string;
  district: string;
  water_type: string;
  source_agency: string;
  latitude: number | null;
  longitude: number | null;
  coordinate_valid?: boolean;
  distance_km: number | null;
  distance_display?: string;
  distance_suspicious?: boolean;
  sampling_date: string | null;
  assessment_status: AssessmentStatus;
  exceedance_count: number;
  exceeded_parameters: string[];
  severity_score: number;
  parameters_assessed: number;
  applicable_parameters_total: number;
  missing_measurements: number;
  data_completeness_pct: number;
  shared_measured_parameters: number;
  reasons: string[];
  limitations: string[];
  purity_and_impurity?: PurityAndImpurity | null;
  all_category_statuses?: Record<WaterUseCategoryKey, AssessmentStatus>;
  parameter_evaluations?: AlternativeParameterEvaluation[];
  key_measurements: Record<string, number | null>;
}

export interface AlternativeSourcesResponse {
  water_quality_dataset_version: number;
  purification_dataset_version: number;
  water_use_category: WaterUseCategoryKey;
  water_use_category_label?: string;
  regulatory_use_status?: string | null;
  domestic_proxy_disclaimer?: string | null;
  same_district_restricted: boolean;
  district?: string;
  district_boundary_available?: boolean;
  selected_source: {
    source_id: string;
    station: string;
    district: string;
    water_type: string;
    source_agency: string;
    latitude: number | null;
    longitude: number | null;
    coordinate_valid?: boolean;
    assessment_status: AssessmentStatus;
    exceedance_count: number;
    exceeded_parameters?: string[];
    severity_score: number;
    parameters_assessed?: number;
    applicable_parameters_total?: number;
    data_completeness_pct?: number;
    parameter_evaluations?: AlternativeParameterEvaluation[];
    key_measurements?: Record<string, number | null>;
  };
  message: string | null;
  total_same_district_candidates?: number;
  qualifying_alternatives_count?: number;
  excluded_insufficient_or_incomparable_count: number;
  excluded_missing_coordinates_count?: number;
  excluded_reasons?: string[];
  ranked_alternatives: AlternativeCandidate[];
  ranking_explanation?: string;
}

export interface ChatCitation {
  record_id: string;
  source_dataset: string;
  parameter: string;
  treatment_method: string;
  reference_field: string;
  excerpt: string;
  similarity_score: number;
}

export interface ChatMessageResponse {
  conversation_id: string;
  mode: 'general' | 'selected_source';
  answer: string;
  dataset_facts: string[];
  assessment_facts: string[];
  unavailable_information: string[];
  citations: ChatCitation[];
  insufficient_evidence: boolean;
  knowledge_index_version: number;
  purification_dataset_version: number;
  water_quality_dataset_version: number;
  disclaimer: string;
}

export interface ConversationSummary {
  conversation_id: string;
  title: string;
  source_id: string | null;
  water_use_category: WaterUseCategoryKey;
  message_count: number;
  updated_at: string;
}

export interface KnowledgeStatus {
  index_version: number;
  purification_dataset_version: number;
  embedding_model_version: string;
  indexed_records_count: number;
  last_indexed_at: string | null;
}
