import React, { useState } from 'react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Columns3,
  FileSpreadsheet,
  Lock,
  Pin,
  PinOff,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { authAxios } from '../../context/AuthContext';
import {
  formatApiError,
  type ColumnImpactResponse,
  type DatasetKey,
  type ImportPreviewResponse,
} from './spreadsheetTypes';

interface ColumnManagerModalProps {
  datasetKey: DatasetKey;
  version: number;
  columns: string[];
  frozenColumns: string[];
  colWidths: Record<string, number>;
  isAdmin: boolean;
  onReorderColumns: (newOrder: string[]) => void;
  onToggleFrozen: (col: string) => void;
  onResizeColumn: (col: string, width: number) => void;
  onColumnDeleted: (msg: string) => void;
  onClose: () => void;
}

export const ColumnManagerModal: React.FC<ColumnManagerModalProps> = ({
  datasetKey,
  version,
  columns,
  frozenColumns,
  colWidths,
  isAdmin,
  onReorderColumns,
  onToggleFrozen,
  onResizeColumn,
  onColumnDeleted,
  onClose,
}) => {
  const [searchCol, setSearchCol] = useState('');
  const [impact, setImpact] = useState<ColumnImpactResponse | null>(null);
  const [checkingImpact, setCheckingImpact] = useState(false);
  const [deletingCol, setDeletingCol] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const visibleCols = columns.filter((c) => c.toLowerCase().includes(searchCol.trim().toLowerCase()));

  const moveCol = (col: string, delta: -1 | 1) => {
    const idx = columns.indexOf(col);
    const target = idx + delta;
    if (idx < 0 || target < 0 || target >= columns.length) return;
    const copy = [...columns];
    [copy[idx], copy[target]] = [copy[target], copy[idx]];
    onReorderColumns(copy);
  };

  const inspectDeleteImpact = async (col: string) => {
    setErr(null);
    setCheckingImpact(true);
    try {
      const res = await authAxios.get<ColumnImpactResponse>(
        `/data-management/${datasetKey}/columns/${encodeURIComponent(col)}/impact`
      );
      setImpact(res.data);
    } catch (e) {
      setErr(formatApiError(e, `Failed to inspect dependencies for ${col}`));
    } finally {
      setCheckingImpact(false);
    }
  };

  const confirmDeleteColumn = async () => {
    if (!impact || !impact.can_delete) return;
    setDeletingCol(true);
    setErr(null);
    try {
      await authAxios.delete(
        `/data-management/${datasetKey}/columns/${encodeURIComponent(impact.column_name)}`,
        {
          params: { expected_version: version, confirm: true },
        }
      );
      const deletedName = impact.column_name;
      setImpact(null);
      onColumnDeleted(`Column "${deletedName}" deleted and downstream datasets synchronized.`);
    } catch (e) {
      setErr(formatApiError(e, `Failed to delete column "${impact.column_name}"`));
    } finally {
      setDeletingCol(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Manage Columns"
    >
      <div className="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-xl border border-slate-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Columns3 className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-bold text-slate-900">
              Manage Columns ({columns.length}) — Reorder, Freeze, Resize & Delete
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            aria-label="Close Column Manager"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-3 overflow-y-auto p-5">
          {err && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {err}
            </div>
          )}

          {impact && (
            <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs">
              <div className="flex items-start justify-between gap-3">
                <div className="space-y-1.5">
                  <div className="flex items-center gap-1.5 font-bold text-amber-900">
                    <AlertTriangle className="h-4 w-4 text-amber-600" />
                    Delete Column Impact Check: &ldquo;{impact.column_name}&rdquo;
                  </div>
                  <div className="text-amber-800">
                    Non-null records affected: <span className="font-semibold">{impact.non_null_count}</span>
                  </div>
                  {impact.dependent_modules.length > 0 && (
                    <div className="text-amber-800">
                      Dependent modules:{' '}
                      <span className="font-medium">{impact.dependent_modules.join(', ')}</span>
                    </div>
                  )}
                  <ul className="list-disc pl-4 text-amber-900">
                    {impact.consequences.map((c, idx) => (
                      <li key={idx}>{c}</li>
                    ))}
                  </ul>
                </div>
                <button
                  type="button"
                  onClick={() => setImpact(null)}
                  className="rounded p-1 text-amber-700 hover:bg-amber-100"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="mt-3 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setImpact(null)}
                  className="rounded border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                {impact.can_delete ? (
                  <button
                    type="button"
                    disabled={deletingCol}
                    onClick={confirmDeleteColumn}
                    className="rounded bg-red-600 px-3 py-1 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-60"
                  >
                    {deletingCol ? 'Deleting...' : `Confirm Delete "${impact.column_name}"`}
                  </button>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded bg-slate-200 px-2.5 py-1 text-[11px] font-semibold text-slate-700">
                    <Lock className="h-3 w-3" /> Protected Core Column
                  </span>
                )}
              </div>
            </div>
          )}

          <input
            type="text"
            value={searchCol}
            onChange={(e) => setSearchCol(e.target.value)}
            placeholder="Filter columns by name..."
            className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
          />

          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50">
                <tr>
                  <th className="px-3 py-2 text-left font-semibold text-slate-600">Column Name</th>
                  <th className="px-3 py-2 text-left font-semibold text-slate-600">Width (px)</th>
                  <th className="px-3 py-2 text-left font-semibold text-slate-600">Freeze Left</th>
                  <th className="px-3 py-2 text-left font-semibold text-slate-600">Reorder</th>
                  {isAdmin && (
                    <th className="px-3 py-2 text-right font-semibold text-slate-600">Delete</th>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {visibleCols.map((col) => {
                  const isFrozen = frozenColumns.includes(col);
                  const width = colWidths[col] ?? 150;
                  const idx = columns.indexOf(col);
                  return (
                    <tr key={col} className="hover:bg-slate-50">
                      <td className="px-3 py-1.5 font-medium text-slate-800">{col}</td>
                      <td className="px-3 py-1.5">
                        <input
                          type="number"
                          min={90}
                          max={480}
                          step={10}
                          value={width}
                          aria-label={`Width for ${col}`}
                          onChange={(e) => {
                            const val = Number(e.target.value);
                            if (!Number.isNaN(val)) {
                              onResizeColumn(col, Math.max(90, Math.min(480, val)));
                            }
                          }}
                          className="w-20 rounded border border-slate-300 px-2 py-0.5 text-xs"
                        />
                      </td>
                      <td className="px-3 py-1.5">
                        <button
                          type="button"
                          onClick={() => onToggleFrozen(col)}
                          className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-medium ${
                            isFrozen
                              ? 'bg-blue-100 text-blue-800 hover:bg-blue-200'
                              : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                          }`}
                        >
                          {isFrozen ? <Pin className="h-3 w-3" /> : <PinOff className="h-3 w-3" />}
                          {isFrozen ? 'Frozen' : 'Freeze'}
                        </button>
                      </td>
                      <td className="px-3 py-1.5">
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            disabled={idx <= 0}
                            onClick={() => moveCol(col, -1)}
                            title="Move earlier"
                            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-100 disabled:opacity-30"
                          >
                            <ArrowUp className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            disabled={idx >= columns.length - 1}
                            onClick={() => moveCol(col, 1)}
                            title="Move later"
                            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-100 disabled:opacity-30"
                          >
                            <ArrowDown className="h-3 w-3" />
                          </button>
                        </div>
                      </td>
                      {isAdmin && (
                        <td className="px-3 py-1.5 text-right">
                          <button
                            type="button"
                            disabled={checkingImpact}
                            onClick={() => inspectDeleteImpact(col)}
                            className="inline-flex items-center gap-1 rounded border border-red-200 px-2 py-0.5 text-[11px] font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
                          >
                            <Trash2 className="h-3 w-3" />
                            Delete
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};

interface XlsxImportModalProps {
  datasetKey: DatasetKey;
  version: number;
  onCommitted: (msg: string) => void;
  onClose: () => void;
}

export const XlsxImportModal: React.FC<XlsxImportModalProps> = ({
  datasetKey,
  version,
  onCommitted,
  onClose,
}) => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreviewResponse | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const handleFileChange = async (file: File | null) => {
    setSelectedFile(file);
    setPreview(null);
    setErr(null);
    if (!file) return;

    setLoadingPreview(true);
    try {
      const buffer = await file.arrayBuffer();
      const res = await authAxios.post<ImportPreviewResponse>(
        `/data-management/${datasetKey}/import/preview`,
        buffer,
        {
          headers: {
            'Content-Type':
              'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
          },
        }
      );
      setPreview(res.data);
    } catch (e) {
      setErr(formatApiError(e, 'Failed to parse or validate uploaded XLSX file.'));
    } finally {
      setLoadingPreview(false);
    }
  };

  const handleCommit = async () => {
    if (!preview || !preview.can_commit) return;
    setCommitting(true);
    setErr(null);
    try {
      await authAxios.post(`/data-management/${datasetKey}/import/commit`, {
        preview_token: preview.preview_token,
        expected_version: preview.expected_version ?? version,
      });
      onCommitted(
        `Imported "${selectedFile?.name || 'XLSX'}" (${preview.row_count} rows, ${preview.column_count} cols) and synchronized downstream modules.`
      );
    } catch (e) {
      setErr(formatApiError(e, 'Failed to commit XLSX import.'));
    } finally {
      setCommitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Import XLSX"
    >
      <div className="flex max-h-[88vh] w-full max-w-3xl flex-col rounded-xl border border-slate-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
            <h3 className="text-sm font-bold text-slate-900">
              Import Excel (.xlsx) —{' '}
              {datasetKey === 'water_quality'
                ? 'Water Quality Dataset'
                : 'Purification Knowledge Dataset'}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            aria-label="Close Import Modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 overflow-y-auto p-5 text-xs">
          <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-center">
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#142D4E] px-4 py-2 font-semibold text-white hover:bg-[#1C3D6A]">
              <Upload className="h-4 w-4" />
              <span>{loadingPreview ? 'Validating XLSX...' : 'Select .xlsx Workbook'}</span>
              <input
                type="file"
                accept=".xlsx"
                className="hidden"
                aria-label="Upload XLSX file"
                onChange={(e) => handleFileChange(e.target.files?.[0] ?? null)}
              />
            </label>
            <p className="mt-2 text-[11px] text-slate-500">
              All uploads run schema, numeric range, geographic bounds, and formula-injection
              validation and generate a full old-vs-new diff before changing any active data.
            </p>
            {selectedFile && (
              <div className="mt-1 font-semibold text-slate-700">Selected: {selectedFile.name}</div>
            )}
          </div>

          {err && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-red-700">
              {err}
            </div>
          )}

          {preview && (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                  <div className="text-[11px] text-slate-500">Workbook Rows</div>
                  <div className="text-base font-bold text-slate-900">{preview.row_count}</div>
                </div>
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-2.5">
                  <div className="text-[11px] text-emerald-700">Added Rows</div>
                  <div className="text-base font-bold text-emerald-900">
                    +{preview.added_rows_count}
                  </div>
                </div>
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5">
                  <div className="text-[11px] text-amber-700">Modified Rows</div>
                  <div className="text-base font-bold text-amber-900">
                    {preview.modified_rows_count}
                  </div>
                </div>
                <div className="rounded-lg border border-red-200 bg-red-50 p-2.5">
                  <div className="text-[11px] text-red-700">Deleted Rows</div>
                  <div className="text-base font-bold text-red-900">
                    -{preview.deleted_rows_count}
                  </div>
                </div>
              </div>

              {(preview.added_columns.length > 0 || preview.removed_columns.length > 0) && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-1">
                  {preview.added_columns.length > 0 && (
                    <div>
                      <span className="font-semibold text-emerald-700">Added Columns:</span>{' '}
                      {preview.added_columns.join(', ')}
                    </div>
                  )}
                  {preview.removed_columns.length > 0 && (
                    <div>
                      <span className="font-semibold text-red-700">Removed Columns:</span>{' '}
                      {preview.removed_columns.join(', ')}
                    </div>
                  )}
                </div>
              )}

              {preview.validation_errors.length > 0 && (
                <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-red-800">
                  <div className="font-bold">Validation Errors (Commit Blocked):</div>
                  <ul className="mt-1 list-disc pl-4 space-y-0.5">
                    {preview.validation_errors.map((eMsg, idx) => (
                      <li key={idx}>{eMsg}</li>
                    ))}
                  </ul>
                </div>
              )}

              {preview.warnings.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-800">
                  <div className="font-bold">Warnings:</div>
                  <ul className="mt-1 list-disc pl-4 space-y-0.5">
                    {preview.warnings.map((wMsg, idx) => (
                      <li key={idx}>{wMsg}</li>
                    ))}
                  </ul>
                </div>
              )}

              {preview.sample_modified.length > 0 && (
                <div className="rounded-lg border border-slate-200 p-3">
                  <div className="mb-1.5 font-semibold text-slate-800">
                    Sample Modified Rows ({preview.modified_rows_count} total):
                  </div>
                  <div className="max-h-40 space-y-1.5 overflow-y-auto">
                    {preview.sample_modified.map((item, idx) => (
                      <div key={idx} className="rounded bg-slate-50 px-2.5 py-1.5">
                        <div className="font-semibold text-slate-900">{item.label}</div>
                        <div className="text-[11px] text-slate-600">
                          {item.changes
                            .map((ch) => `${ch.column}: ${ch.old ?? '-'} -> ${ch.new ?? '-'}`)
                            .join(' | ')}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="flex items-center justify-between border-t border-slate-200 pt-3">
                <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
                  {preview.can_commit ? (
                    <>
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                      <span>Validation passed — ready to commit & synchronize.</span>
                    </>
                  ) : (
                    <>
                      <AlertTriangle className="h-4 w-4 text-red-600" />
                      <span>Resolve validation errors before importing.</span>
                    </>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={onClose}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    disabled={!preview.can_commit || committing}
                    onClick={handleCommit}
                    className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {committing ? 'Importing & Syncing...' : 'Confirm & Import Dataset'}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
