import axios from 'axios';
import { API_BASE_URL, buildApiUrl } from '../config/apiBase';
import type {
  AIAlgorithmResponse,
  AlternativeSourcesResponse,
  ChatCitation,
  ChatMessageResponse,
  ConversationSummary,
  KnowledgeStatus,
  MapSourcesResponse,
  MultiUseAssessmentResponse,
  PurificationRecommendationResponse,
  WaterSourceDetailResponse,
  WaterUseCategoryKey,
} from '../types/map';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
});

export async function fetchMapSources(): Promise<MapSourcesResponse> {
  const { data } = await apiClient.get<MapSourcesResponse>('/water-quality/map-sources');
  return data;
}

export interface DistrictSummaryItem {
  district: string;
  district_lgd_code: number | null;
  total_records: number;
  water_type_counts: Record<string, number>;
  agency_counts: Record<string, number>;
}

export async function fetchDistricts(): Promise<DistrictSummaryItem[]> {
  const { data } = await apiClient.get<DistrictSummaryItem[]>('/water-quality/districts');
  return data;
}

export async function fetchSourceDetail(sourceId: string): Promise<WaterSourceDetailResponse> {
  const { data } = await apiClient.get<WaterSourceDetailResponse>(`/water-quality/sources/${encodeURIComponent(sourceId)}`);
  return data;
}

export async function assessSource(sourceId: string): Promise<MultiUseAssessmentResponse> {
  const { data } = await apiClient.post<MultiUseAssessmentResponse>(`/assessment/source/${encodeURIComponent(sourceId)}`);
  return data;
}

export async function runForwardChaining(sourceId: string): Promise<AIAlgorithmResponse> {
  const { data } = await apiClient.post<AIAlgorithmResponse>('/ai/forward-chaining', { source_id: sourceId });
  return data;
}

export async function runConstraintSatisfaction(
  sourceId: string,
  scale: 'community' | 'household' = 'community'
): Promise<AIAlgorithmResponse> {
  const { data } = await apiClient.post<AIAlgorithmResponse>('/ai/constraint-satisfaction', {
    source_id: sourceId,
    scale,
  });
  return data;
}

export async function fetchPurificationRecommendations(
  sourceId: string,
  water_use_category: WaterUseCategoryKey
): Promise<PurificationRecommendationResponse> {
  const { data } = await apiClient.post<PurificationRecommendationResponse>(
    `/purification/recommendations/source/${encodeURIComponent(sourceId)}`,
    { water_use_category, scale: 'community' }
  );
  return data;
}

export async function fetchAlternativeSources(
  sourceId: string,
  water_use_category: WaterUseCategoryKey,
  max_results: number = 10
): Promise<AlternativeSourcesResponse> {
  const { data } = await apiClient.post<AlternativeSourcesResponse>(
    `/alternatives/source/${encodeURIComponent(sourceId)}`,
    { water_use_category, max_results }
  );
  return data;
}

export async function sendChatMessage(payload: {
  conversation_id?: string | null;
  message: string;
  source_id?: string | null;
  water_use_category: WaterUseCategoryKey;
}): Promise<ChatMessageResponse> {
  const { data } = await apiClient.post<ChatMessageResponse>('/chat/message', payload);
  return data;
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const { data } = await apiClient.get<ConversationSummary[]>('/chat/conversations');
  return data;
}

export async function fetchKnowledgeStatus(): Promise<KnowledgeStatus> {
  const { data } = await apiClient.get<KnowledgeStatus>('/chat/knowledge/status');
  return data;
}

export async function fetchConversation(conversationId: string): Promise<{
  conversation_id: string;
  messages: Array<{
    role: 'user' | 'assistant';
    content?: string;
    answer?: string;
    citations?: ChatCitation[];
    insufficient_evidence?: boolean;
    mode?: 'general' | 'selected_source';
  }>;
}> {
  const { data } = await apiClient.get(`/chat/conversations/${encodeURIComponent(conversationId)}`);
  return data;
}

export async function deleteConversation(conversationId: string): Promise<void> {
  await apiClient.delete(`/chat/conversations/${encodeURIComponent(conversationId)}`);
}

export const PHASE9_SSE_EVENTS = [
  'dataset_updated',
  'dataset_validation_completed',
  'dataset_validation_failed',
  'assessment_updated',
  'analytics_updated',
  'map_updated',
  'recommendations_updated',
  'alternatives_updated',
  'model_training_started',
  'model_training_completed',
  'model_training_failed',
  'model_version_approved',
  'knowledge_index_updated',
  'knowledge_index_failed',
  'synchronization_completed',
  'synchronization_failed',
] as const;

// --- Phase 10 Integration: All 8 AI Techniques & Analytics APIs ---

export async function fetchAIAlgorithms(): Promise<{
  count: number;
  explainability_tool: string;
  algorithms: Array<{ id: string; name: string; group: string; status: string }>;
}> {
  const { data } = await apiClient.get('/ai/algorithms');
  return data;
}

export async function fetchModelStatus(): Promise<Record<string, unknown>> {
  const { data } = await apiClient.get('/ai/model-status');
  return data;
}

export async function runBayesianNetwork(sourceId: string): Promise<AIAlgorithmResponse> {
  const { data } = await apiClient.post<AIAlgorithmResponse>('/ai/bayesian-network', { source_id: sourceId });
  return data;
}

export async function runCaseBasedReasoning(
  sourceId: string,
  topK: number = 5,
  sameWaterTypeOnly: boolean = true
): Promise<AIAlgorithmResponse> {
  const { data } = await apiClient.post<AIAlgorithmResponse>('/ai/case-based-reasoning', {
    source_id: sourceId,
    top_k: topK,
    same_water_type_only: sameWaterTypeOnly,
  });
  return data;
}

export async function runGeneticAlgorithm(
  sourceId: string,
  stageCostTable?: Record<string, number>,
  stageEfficiencyTable?: Record<string, number>
): Promise<AIAlgorithmResponse> {
  const { data } = await apiClient.post<AIAlgorithmResponse>('/ai/genetic-algorithm', {
    source_id: sourceId,
    stage_cost_table: stageCostTable ?? null,
    stage_efficiency_table: stageEfficiencyTable ?? null,
  });
  return data;
}

export async function runRandomForest(
  target: string = 'water_type',
  computeShap: boolean = true,
  sourceId?: string
): Promise<AIAlgorithmResponse> {
  const { data } = await apiClient.post<AIAlgorithmResponse>('/ai/random-forest', {
    target,
    compute_shap: computeShap,
    source_id: sourceId ?? null,
  });
  return data;
}

export async function runKMeans(
  waterTypeFilter: string = 'Groundwater',
  kMin: number = 2,
  kMax: number = 6,
  sourceId?: string
): Promise<AIAlgorithmResponse> {
  const { data } = await apiClient.post<AIAlgorithmResponse>('/ai/k-means', {
    water_type_filter: waterTypeFilter,
    k_min: kMin,
    k_max: kMax,
    source_id: sourceId ?? null,
  });
  return data;
}

export async function runXGBoost(
  target: string = 'chloride_high',
  computeShap: boolean = true,
  sourceId?: string
): Promise<AIAlgorithmResponse> {
  const { data } = await apiClient.post<AIAlgorithmResponse>('/ai/xgboost', {
    target,
    compute_shap: computeShap,
    source_id: sourceId ?? null,
  });
  return data;
}

export async function fetchAnalyticsOverview(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/overview');
  return data;
}

export async function fetchAnalyticsSchema(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/schema');
  return data;
}

export async function fetchCategoricalDistribution(
  column: string,
  topN: number = 25
): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/categorical-distribution', {
    params: { column, top_n: topN },
  });
  return data;
}

export async function fetchModelEvaluation(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/model-evaluation');
  return data;
}

export async function fetchWaterUseSummary(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/water-use-summary');
  return data;
}

export async function fetchDataAvailability(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/data-availability');
  return data;
}

export async function fetchWaterQualityConcerns(
  category: 'drinking_water' | 'domestic_non_drinking' | 'agricultural_irrigation' | 'aquatic_life' = 'drinking_water'
): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/water-quality-concerns', {
    params: { category },
  });
  return data;
}

export async function fetchKeyInsights(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/insights');
  return data;
}

export async function fetchDataQuality(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/data-quality');
  return data;
}

export async function fetchDistrictDistribution(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/district-distribution');
  return data;
}

async function downloadBlobPdf(endpointPath: string, filename: string): Promise<void> {
  const response = await apiClient.get(endpointPath, {
    responseType: 'blob',
  });
  const blob = new Blob([response.data], { type: 'application/pdf' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function downloadSourcePdfReport(sourceId: string, stationName?: string): Promise<void> {
  const safeName = (stationName || sourceId).replace(/[^a-zA-Z0-9_-]+/g, '_');
  await downloadBlobPdf(`/reports/source/${encodeURIComponent(sourceId)}/pdf`, `AquaSense_Report_${safeName}.pdf`);
}

export async function downloadPurificationPdfReport(sourceId: string, stationName?: string): Promise<void> {
  const safeName = (stationName || sourceId).replace(/[^a-zA-Z0-9_-]+/g, '_');
  await downloadBlobPdf(
    `/reports/source/${encodeURIComponent(sourceId)}/purification-pdf`,
    `AquaSense_Purification_Report_${safeName}.pdf`
  );
}

export async function fetchWaterTypeDistribution(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/water-type-distribution');
  return data;
}

export async function fetchAgencyDistribution(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/agency-distribution');
  return data;
}

export async function fetchParameterStatistics(params?: {
  district?: string;
  water_type?: string;
}): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/parameter-statistics', { params });
  return data;
}

export async function fetchDistributions(
  parameter: string,
  waterType?: string,
  bins: number = 12
): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/distributions', {
    params: { parameter, water_type: waterType || undefined, bins },
  });
  return data;
}

export async function fetchCorrelation(
  method: 'spearman' | 'pearson' = 'spearman',
  waterType?: string
): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/correlation', {
    params: { method, water_type: waterType || undefined },
  });
  return data;
}

export async function fetchPCA(waterType: string = 'Groundwater'): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/pca', { params: { water_type: waterType } });
  return data;
}

export async function fetchClusters(): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/clusters');
  return data;
}

export async function fetchOutliers(
  parameter?: string,
  method: 'iqr' | 'zscore' = 'iqr',
  limit: number = 25
): Promise<Record<string, any>> {
  const { data } = await apiClient.get('/analytics/outliers', {
    params: { parameter: parameter || undefined, method, limit },
  });
  return data;
}

export function subscribeToDataEvents(
  onUpdate: (eventType?: string, payload?: Record<string, unknown>) => void,
  onStatusChange?: (connected: boolean) => void
): () => void {
  if (typeof EventSource === 'undefined') {
    onStatusChange?.(false);
    return () => {};
  }
  const source = new EventSource(buildApiUrl('/data/events'));
  let hadDisconnect = false;

  source.addEventListener('connected', () => {
    onStatusChange?.(true);
    if (hadDisconnect) {
      hadDisconnect = false;
      onUpdate('reconnected_recovery', { recovered: true });
    }
  });

  for (const evName of PHASE9_SSE_EVENTS) {
    source.addEventListener(evName, (evt: MessageEvent) => {
      try {
        const parsed = evt.data ? JSON.parse(evt.data) : {};
        onUpdate(evName, parsed.data || parsed);
      } catch {
        onUpdate(evName, {});
      }
    });
  }

  source.onerror = () => {
    hadDisconnect = true;
    onStatusChange?.(false);
  };
  return () => {
    source.close();
  };
}
