export type DatasetKey = 'water_quality' | 'purification_knowledge';

export interface TableResponse {
  dataset_key: DatasetKey;
  version: number;
  checksum_sha256?: string;
  total_rows: number;
  filtered_rows: number;
  offset: number;
  limit: number;
  columns: string[];
  rows: Record<string, unknown>[];
}

export interface AuditLogRow {
  id?: number;
  audit_id?: string;
  username: string;
  user_role: string;
  operation?: string;
  action?: string;
  dataset?: string;
  dataset_key?: string;
  record_id: string | null;
  changed_fields?: string[];
  field_name?: string | null;
  version_before?: number | null;
  before_version?: number | null;
  version_after?: number | null;
  after_version?: number | null;
  notes?: string | null;
  timestamp?: string;
  created_at?: string;
}

export interface ColumnImpactResponse {
  dataset_key: string;
  column_name: string;
  can_delete: boolean;
  is_protected_core: boolean;
  non_null_count: number;
  dependent_modules: string[];
  consequences: string[];
}

export interface ImportPreviewDiffRow {
  key: string;
  label: string;
  changes: Array<{ column: string; old: unknown; new: unknown }>;
}

export interface ImportPreviewResponse {
  preview_token: string;
  dataset_key: DatasetKey;
  expected_version: number;
  checksum_sha256: string;
  row_count: number;
  column_count: number;
  added_columns: string[];
  removed_columns: string[];
  added_rows_count: number;
  deleted_rows_count: number;
  modified_rows_count: number;
  unchanged_rows_count: number;
  sample_modified: ImportPreviewDiffRow[];
  sample_added: string[];
  sample_deleted: string[];
  validation_errors: string[];
  warnings: string[];
  can_commit: boolean;
}

export interface CellCoord {
  rowKey: string; // '__new__:<idx>' for staged new rows, or String(rowIndex) for existing rows
  col: string;
}

export interface SortSpec {
  column: string;
  direction: 'asc' | 'desc';
}

export interface UndoSnapshot {
  cellEdits: Record<string, unknown>;
  addedRows: Record<string, unknown>[];
  deletedRowIndices: number[];
  columnOrder: string[] | null;
}

export const DEFAULT_FROZEN_WQ = ['Station', 'District'];
export const DEFAULT_FROZEN_PUR = ['Parameter', 'Purification_Methods'];

export function isMissingValue(value: unknown): boolean {
  if (value === null || value === undefined || value === '') return true;
  if (typeof value === 'number' && Number.isNaN(value)) return true;
  if (typeof value === 'string' && value.trim().toLowerCase() === 'nan') return true;
  return false;
}

export function formatCellValue(value: unknown): string {
  if (isMissingValue(value)) return '-';
  if (typeof value === 'number') {
    if (Object.is(value, -0)) return '0';
    return String(value);
  }
  return String(value);
}

export function cellEditKey(rowKey: string, column: string): string {
  return `${rowKey}::${column}`;
}

export function compareCellValues(a: unknown, b: unknown, direction: 'asc' | 'desc'): number {
  const aMissing = isMissingValue(a);
  const bMissing = isMissingValue(b);
  if (aMissing && bMissing) return 0;
  if (aMissing) return 1; // missing always sorts last
  if (bMissing) return -1;

  const numA = typeof a === 'number' ? a : Number(String(a).trim());
  const numB = typeof b === 'number' ? b : Number(String(b).trim());
  let cmp = 0;
  if (!Number.isNaN(numA) && !Number.isNaN(numB) && String(a).trim() !== '' && String(b).trim() !== '') {
    cmp = numA - numB;
  } else {
    cmp = String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: 'base' });
  }
  return direction === 'asc' ? cmp : -cmp;
}

export function parseClipboardGrid(text: string): string[][] {
  const normalized = text.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  const lines = normalized.endsWith('\n') ? normalized.slice(0, -1).split('\n') : normalized.split('\n');
  return lines.map((line) => line.split('\t'));
}

export function formatApiError(e: unknown, fallback: string): string {
  const err = e as { response?: { data?: { detail?: unknown; message?: string } }; message?: string };
  const detail = err?.response?.data?.detail;
  if (Array.isArray(detail)) {
    return detail.map((d: { msg?: string }) => d?.msg || JSON.stringify(d)).join('; ');
  }
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (typeof err?.response?.data?.message === 'string') return err.response.data.message;
  if (typeof err?.message === 'string') return err.message;
  return fallback;
}
