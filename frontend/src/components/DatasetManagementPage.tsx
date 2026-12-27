import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  CheckCircle2,
  ClipboardCopy,
  ClipboardPaste,
  Columns3,
  Download,
  FileSpreadsheet,
  History,
  Lock,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  ShieldCheck,
  Table2,
  Trash2,
  Undo2,
  Upload,
  X,
} from 'lucide-react';
import { buildApiUrl } from '../config/apiBase';
import { authAxios, useAuth } from '../context/AuthContext';
import { buildDistrictOptions } from '../utils/mapHelpers';
import { ColumnManagerModal, XlsxImportModal } from './spreadsheet/SpreadsheetModals';
import {
  cellEditKey,
  compareCellValues,
  DEFAULT_FROZEN_PUR,
  DEFAULT_FROZEN_WQ,
  formatApiError,
  formatCellValue,
  isMissingValue,
  parseClipboardGrid,
  type AuditLogRow,
  type CellCoord,
  type DatasetKey,
  type SortSpec,
  type UndoSnapshot,
} from './spreadsheet/spreadsheetTypes';

interface DatasetManagementPageProps {
  syncTrigger?: number;
}

interface RawRecordItem {
  row_index?: number;
  raw_values?: Record<string, unknown>;
  [key: string]: unknown;
}

interface DisplayRow {
  rowKey: string;
  existingRowIndex: number | null;
  isNewDraft: boolean;
  newDraftIdx?: number;
  raw: Record<string, unknown>;
}

interface DatasetMetaState {
  version: number;
  checksum_sha256?: string;
  total_rows: number;
  total_columns: number;
  district_count?: number;
}

const ROW_HEIGHT = 38;
const VIEWPORT_HEIGHT = 540;
const OVERSCAN_ROWS = 10;

export const DatasetManagementPage: React.FC<DatasetManagementPageProps> = ({ syncTrigger = 0 }) => {
  const { isAdmin, isEditorOrAdmin } = useAuth();
  const canEdit = isEditorOrAdmin;

  const [activeTab, setActiveTab] = useState<DatasetKey>('water_quality');
  const [wqMeta, setWqMeta] = useState<DatasetMetaState>({ version: 1, total_rows: 0, total_columns: 0 });
  const [purMeta, setPurMeta] = useState<DatasetMetaState>({ version: 1, total_rows: 0, total_columns: 0 });

  const [columnsByTab, setColumnsByTab] = useState<Record<DatasetKey, string[]>>({
    water_quality: [],
    purification_knowledge: [],
  });
  const [rowsByTab, setRowsByTab] = useState<Record<DatasetKey, RawRecordItem[]>>({
    water_quality: [],
    purification_knowledge: [],
  });
  const [filteredTotalByTab, setFilteredTotalByTab] = useState<Record<DatasetKey, number>>({
    water_quality: 0,
    purification_knowledge: 0,
  });

  // Filters & sorting
  const [searchText, setSearchText] = useState('');
  const [selectedDistrict, setSelectedDistrict] = useState('');
  const [sortSpec, setSortSpec] = useState<SortSpec | null>(null);

  // Loading & banners
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Spreadsheet draft state (per active tab; cleared or prompted when switching tabs if clean)
  const [cellEdits, setCellEdits] = useState<Record<string, unknown>>({});
  const [addedRows, setAddedRows] = useState<Record<string, unknown>[]>([]);
  const [deletedRowIndices, setDeletedRowIndices] = useState<number[]>([]);
  const [columnOrder, setColumnOrder] = useState<string[] | null>(null);
  const [undoStack, setUndoStack] = useState<UndoSnapshot[]>([]);

  // Spreadsheet UI state: selection, inline editing, frozen columns, column widths
  const [activeCell, setActiveCell] = useState<CellCoord | null>(null);
  const [selectionAnchor, setSelectionAnchor] = useState<CellCoord | null>(null);
  const [selectionFocus, setSelectionFocus] = useState<CellCoord | null>(null);
  const [editingCell, setEditingCell] = useState<CellCoord | null>(null);
  const [editingValue, setEditingValue] = useState<string>('');
  const [formulaBarValue, setFormulaBarValue] = useState<string>('');
  const [bulkFillValue, setBulkFillValue] = useState<string>('');

  const [frozenByTab, setFrozenByTab] = useState<Record<DatasetKey, string[]>>({
    water_quality: DEFAULT_FROZEN_WQ,
    purification_knowledge: DEFAULT_FROZEN_PUR,
  });
  const [colWidths, setColWidths] = useState<Record<string, number>>({});

  // Modals & collapsible forms
  const [showColumnManager, setShowColumnManager] = useState(false);
  const [showImportModal, setShowImportModal] = useState(false);
  const [showAddForm, setShowAddForm] = useState(false);
  const [showAddColForm, setShowAddColForm] = useState(false);
  const [showAuditLogs, setShowAuditLogs] = useState(false);
  const [auditLogs, setAuditLogs] = useState<AuditLogRow[]>([]);

  // Add column form state
  const [newColName, setNewColName] = useState('');
  const [newColDescription, setNewColDescription] = useState('');
  const [newColType, setNewColType] = useState<'float' | 'int' | 'string'>('float');
  const [newColCategory, setNewColCategory] = useState<'custom_unconfigured' | 'metadata'>('custom_unconfigured');
  const [newColUnit, setNewColUnit] = useState('');
  const [newColDefault, setNewColDefault] = useState('');

  // Quick Add Observation / Reference form state
  const [newWqStation, setNewWqStation] = useState('');
  const [newWqDistrict, setNewWqDistrict] = useState('Bangalore Urban');
  const [newWqType, setNewWqType] = useState<'Groundwater' | 'Surface water' | 'Suspended sediments'>('Groundwater');
  const [newWqAgency, setNewWqAgency] = useState<'CGWB' | 'CPCB' | 'CWC'>('CGWB');
  const [newWqLat, setNewWqLat] = useState('12.9716');
  const [newWqLon, setNewWqLon] = useState('77.5946');
  const [newWqPh, setNewWqPh] = useState('');
  const [newPurParam, setNewPurParam] = useState('');
  const [newPurUnit, setNewPurUnit] = useState('mg/L');
  const [newPurRole, setNewPurRole] = useState('chemical_contaminant');
  const [newPurMethods, setNewPurMethods] = useState('');
  const [newPurSubstances, setNewPurSubstances] = useState('');
  const [newPurDrinkingLimit, setNewPurDrinkingLimit] = useState('Not configured');
  const [newPurIrrLimit, setNewPurIrrLimit] = useState('Not configured');
  const [newPurAquLimit, setNewPurAquLimit] = useState('Not configured');
  const [newPurConditions, setNewPurConditions] = useState('Engineering validation required');
  const [newPurNotes, setNewPurNotes] = useState('Verified reference record');
  const [newPurRef, setNewPurRef] = useState('BIS IS 10500 / CPCB');

  // Virtualization scroll state
  const tableScrollRef = useRef<HTMLDivElement | null>(null);
  const [scrollTop, setScrollTop] = useState(0);

  const activeMeta = activeTab === 'water_quality' ? wqMeta : purMeta;
  const activeVersion = activeMeta.version;
  const baseColumns = columnsByTab[activeTab];
  const orderedColumns = useMemo(() => {
    if (!columnOrder) return baseColumns;
    const baseSet = new Set(baseColumns);
    const valid = columnOrder.filter((c) => baseSet.has(c));
    const missing = baseColumns.filter((c) => !valid.includes(c));
    return [...valid, ...missing];
  }, [baseColumns, columnOrder]);

  const hasUnsavedChanges = useMemo(() => {
    return (
      Object.keys(cellEdits).length > 0 ||
      addedRows.length > 0 ||
      deletedRowIndices.length > 0 ||
      columnOrder !== null
    );
  }, [cellEdits, addedRows, deletedRowIndices, columnOrder]);

  const pendingChangeCount =
    Object.keys(cellEdits).length +
    addedRows.length +
    deletedRowIndices.length +
    (columnOrder ? 1 : 0);

  const districtOptions = useMemo(() => {
    const rawDistricts = rowsByTab.water_quality
      .map((r) => {
        const raw = r.raw_values && typeof r.raw_values === 'object' ? r.raw_values : r;
        return String(raw.District ?? r.district ?? '').trim();
      })
      .filter(Boolean);
    return buildDistrictOptions(rawDistricts);
  }, [rowsByTab.water_quality]);

  const resetDraftState = useCallback(() => {
    setCellEdits({});
    setAddedRows([]);
    setDeletedRowIndices([]);
    setColumnOrder(null);
    setUndoStack([]);
    setEditingCell(null);
    setActiveCell(null);
    setSelectionAnchor(null);
    setSelectionFocus(null);
    setFormulaBarValue('');
  }, []);

  const pushUndoSnapshot = useCallback(() => {
    setUndoStack((prev) => [
      ...prev.slice(-29),
      {
        cellEdits: { ...cellEdits },
        addedRows: addedRows.map((r) => ({ ...r })),
        deletedRowIndices: [...deletedRowIndices],
        columnOrder: columnOrder ? [...columnOrder] : null,
      },
    ]);
  }, [cellEdits, addedRows, deletedRowIndices, columnOrder]);

  const handleUndo = useCallback(() => {
    if (undoStack.length === 0) return;
    const prev = undoStack[undoStack.length - 1];
    setUndoStack((s) => s.slice(0, -1));
    setCellEdits(prev.cellEdits);
    setAddedRows(prev.addedRows);
    setDeletedRowIndices(prev.deletedRowIndices);
    setColumnOrder(prev.columnOrder);
    setEditingCell(null);
  }, [undoStack]);

  const loadAllData = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const wqParams: Record<string, string | boolean> = { all: true };
      if (selectedDistrict) wqParams.district = selectedDistrict;
      if (searchText.trim()) wqParams.search = searchText.trim();

      const purParams: Record<string, string | boolean> = { all: true };
      if (searchText.trim()) purParams.search = searchText.trim();

      const requests: Promise<unknown>[] = [
        authAxios.get('/water-quality/records', { params: wqParams }),
        authAxios.get('/purification/records', { params: purParams }),
        authAxios.get('/water-quality/summary').catch(() => ({ data: null })),
        authAxios.get('/purification/summary').catch(() => ({ data: null })),
        authAxios.get('/data/status').catch(() => ({ data: null })),
      ];
      if (canEdit) {
        requests.push(
          authAxios
            .get('/data-management/audit-history', { params: { limit: 40 } })
            .catch(() => ({ data: [] }))
        );
      }

      const [wqRes, purRes, wqSumRes, purSumRes, statusRes, auditRes] = (await Promise.all(
        requests
      )) as Array<{ data: any }>;

      const wqData = wqRes.data || {};
      const purData = purRes.data || {};

      setColumnsByTab({
        water_quality: Array.isArray(wqData.columns) ? wqData.columns : [],
        purification_knowledge: Array.isArray(purData.columns) ? purData.columns : [],
      });
      setRowsByTab({
        water_quality: Array.isArray(wqData.items) ? wqData.items : [],
        purification_knowledge: Array.isArray(purData.items) ? purData.items : [],
      });
      setFilteredTotalByTab({
        water_quality: wqData.pagination?.total_items ?? (wqData.items?.length || 0),
        purification_knowledge: purData.pagination?.total_items ?? (purData.items?.length || 0),
      });

      const statusDatasets: Array<{
        dataset_key: string;
        version?: number;
        checksum_sha256?: string;
        row_count?: number;
        column_count?: number;
      }> = statusRes?.data?.datasets || [];
      const wqStatus = statusDatasets.find((d) => d.dataset_key === 'water_quality');
      const purStatus = statusDatasets.find((d) => d.dataset_key === 'purification_knowledge');

      const wqSum = wqSumRes?.data;
      const purSum = purSumRes?.data;

      setWqMeta({
        version: wqStatus?.version ?? wqSum?.dataset_version ?? 1,
        checksum_sha256: wqStatus?.checksum_sha256,
        total_rows:
          wqStatus?.row_count ?? wqSum?.total_rows ?? wqData.pagination?.total_items ?? wqData.items?.length ?? 0,
        total_columns: wqStatus?.column_count ?? wqSum?.total_columns ?? wqData.columns?.length ?? 0,
        district_count: wqSum?.district_count,
      });

      setPurMeta({
        version: purStatus?.version ?? 1,
        checksum_sha256: purStatus?.checksum_sha256,
        total_rows:
          purStatus?.row_count ??
          purSum?.total_records ??
          purData.pagination?.total_items ??
          purData.items?.length ??
          0,
        total_columns: purStatus?.column_count ?? purSum?.total_columns ?? purData.columns?.length ?? 0,
      });

      if (canEdit && auditRes?.data) {
        setAuditLogs(Array.isArray(auditRes.data) ? auditRes.data : []);
      }
    } catch (e) {
      setErrorMsg(formatApiError(e, 'Failed to load dataset table from server.'));
    } finally {
      setLoading(false);
    }
  }, [canEdit, selectedDistrict, searchText]);

  useEffect(() => {
    void loadAllData();
  }, [loadAllData, syncTrigger]);

  // Reset scroll when tab/filter changes
  useEffect(() => {
    setScrollTop(0);
    if (tableScrollRef.current) {
      tableScrollRef.current.scrollTop = 0;
    }
  }, [activeTab, selectedDistrict, searchText]);

  const handleSwitchTab = (nextTab: DatasetKey) => {
    if (nextTab === activeTab) return;
    if (hasUnsavedChanges) {
      setErrorMsg('Please Save Changes or Cancel unsaved edits before switching datasets.');
      return;
    }
    setSortSpec(null);
    setShowAddForm(false);
    setShowAddColForm(false);
    resetDraftState();
    setActiveTab(nextTab);
  };

  // Build displayed rows (staged new rows on top + sorted existing rows)
  const displayedRows: DisplayRow[] = useMemo(() => {
    const newWrapped: DisplayRow[] = addedRows.map((rowObj, idx) => ({
      rowKey: `__new__:${idx}`,
      existingRowIndex: null,
      isNewDraft: true,
      newDraftIdx: idx,
      raw: rowObj,
    }));

    const existingItems = rowsByTab[activeTab] || [];
    const existingWrapped: DisplayRow[] = existingItems.map((item, idx) => {
      const rIdx = typeof item.row_index === 'number' ? item.row_index : idx;
      const raw =
        item.raw_values && typeof item.raw_values === 'object' ? item.raw_values : (item as Record<string, unknown>);
      return {
        rowKey: String(rIdx),
        existingRowIndex: rIdx,
        isNewDraft: false,
        raw,
      };
    });

    if (sortSpec && orderedColumns.includes(sortSpec.column)) {
      existingWrapped.sort((a, b) => {
        const valA =
          cellEditKey(a.rowKey, sortSpec.column) in cellEdits
            ? cellEdits[cellEditKey(a.rowKey, sortSpec.column)]
            : a.raw[sortSpec.column];
        const valB =
          cellEditKey(b.rowKey, sortSpec.column) in cellEdits
            ? cellEdits[cellEditKey(b.rowKey, sortSpec.column)]
            : b.raw[sortSpec.column];
        return compareCellValues(valA, valB, sortSpec.direction);
      });
    }

    return [...newWrapped, ...existingWrapped];
  }, [activeTab, addedRows, cellEdits, orderedColumns, rowsByTab, sortSpec]);

  const getCellRawValue = useCallback(
    (row: DisplayRow, col: string): unknown => {
      if (row.isNewDraft && typeof row.newDraftIdx === 'number') {
        const key = cellEditKey(row.rowKey, col);
        if (key in cellEdits) return cellEdits[key];
        return row.raw[col];
      }
      const key = cellEditKey(row.rowKey, col);
      if (key in cellEdits) return cellEdits[key];
      return row.raw[col];
    },
    [cellEdits]
  );

  // Sync formula bar with activeCell
  useEffect(() => {
    if (!activeCell) {
      setFormulaBarValue('');
      return;
    }
    const row = displayedRows.find((r) => r.rowKey === activeCell.rowKey);
    if (!row) return;
    const v = getCellRawValue(row, activeCell.col);
    setFormulaBarValue(isMissingValue(v) ? '' : String(v));
  }, [activeCell, displayedRows, getCellRawValue]);

  // Compute selected rectangular cells
  const selectedCellSet = useMemo(() => {
    const result = new Set<string>();
    if (!canEdit || !selectionAnchor) return result;
    const focus = selectionFocus || selectionAnchor;
    const r1 = displayedRows.findIndex((r) => r.rowKey === selectionAnchor.rowKey);
    const r2 = displayedRows.findIndex((r) => r.rowKey === focus.rowKey);
    const c1 = orderedColumns.indexOf(selectionAnchor.col);
    const c2 = orderedColumns.indexOf(focus.col);
    if (r1 < 0 || r2 < 0 || c1 < 0 || c2 < 0) return result;
    const rMin = Math.min(r1, r2);
    const rMax = Math.max(r1, r2);
    const cMin = Math.min(c1, c2);
    const cMax = Math.max(c1, c2);
    for (let r = rMin; r <= rMax; r++) {
      for (let c = cMin; c <= cMax; c++) {
        result.add(cellEditKey(displayedRows[r].rowKey, orderedColumns[c]));
      }
    }
    return result;
  }, [canEdit, displayedRows, orderedColumns, selectionAnchor, selectionFocus]);

  const selectedBounds = useMemo(() => {
    if (!selectionAnchor) return null;
    const focus = selectionFocus || selectionAnchor;
    const r1 = displayedRows.findIndex((r) => r.rowKey === selectionAnchor.rowKey);
    const r2 = displayedRows.findIndex((r) => r.rowKey === focus.rowKey);
    const c1 = orderedColumns.indexOf(selectionAnchor.col);
    const c2 = orderedColumns.indexOf(focus.col);
    if (r1 < 0 || r2 < 0 || c1 < 0 || c2 < 0) return null;
    return {
      rMin: Math.min(r1, r2),
      rMax: Math.max(r1, r2),
      cMin: Math.min(c1, c2),
      cMax: Math.max(c1, c2),
    };
  }, [displayedRows, orderedColumns, selectionAnchor, selectionFocus]);

  const stageCellEdit = useCallback(
    (row: DisplayRow, col: string, rawInput: string) => {
      if (!canEdit) return;
      const trimmed = rawInput.trim();
      const nextVal: unknown = trimmed === '' ? null : trimmed;

      const curVal = getCellRawValue(row, col);
      const curStr = isMissingValue(curVal) ? '' : String(curVal);
      if (trimmed === curStr) return;

      pushUndoSnapshot();
      if (row.isNewDraft && typeof row.newDraftIdx === 'number') {
        const draftIdx = row.newDraftIdx;
        setAddedRows((prev) =>
          prev.map((r, i) => (i === draftIdx ? { ...r, [col]: nextVal } : r))
        );
      } else {
        setCellEdits((prev) => ({
          ...prev,
          [cellEditKey(row.rowKey, col)]: nextVal,
        }));
      }
      setErrorMsg(null);
    },
    [canEdit, getCellRawValue, pushUndoSnapshot]
  );

  const commitInlineEdit = useCallback(
    (moveDir?: 'down' | 'right') => {
      if (!editingCell) return;
      const rowIdx = displayedRows.findIndex((r) => r.rowKey === editingCell.rowKey);
      const colIdx = orderedColumns.indexOf(editingCell.col);
      if (rowIdx >= 0) {
        stageCellEdit(displayedRows[rowIdx], editingCell.col, editingValue);
      }
      setEditingCell(null);

      if (moveDir === 'down' && rowIdx >= 0 && rowIdx + 1 < displayedRows.length) {
        const nextCoord = { rowKey: displayedRows[rowIdx + 1].rowKey, col: editingCell.col };
        setActiveCell(nextCoord);
        setSelectionAnchor(nextCoord);
        setSelectionFocus(nextCoord);
      } else if (moveDir === 'right' && colIdx >= 0 && colIdx + 1 < orderedColumns.length && rowIdx >= 0) {
        const nextCoord = { rowKey: displayedRows[rowIdx].rowKey, col: orderedColumns[colIdx + 1] };
        setActiveCell(nextCoord);
        setSelectionAnchor(nextCoord);
        setSelectionFocus(nextCoord);
      }
    },
    [displayedRows, editingCell, editingValue, orderedColumns, stageCellEdit]
  );

  const applyTsvPaste = useCallback(
    (text: string) => {
      if (!canEdit || !activeCell) return;
      const grid = parseClipboardGrid(text);
      if (grid.length === 0) return;

      const startRow = displayedRows.findIndex((r) => r.rowKey === activeCell.rowKey);
      const startCol = orderedColumns.indexOf(activeCell.col);
      if (startRow < 0 || startCol < 0) return;

      pushUndoSnapshot();
      const nextEdits = { ...cellEdits };
      const nextAdded = addedRows.map((r) => ({ ...r }));

      for (let rOff = 0; rOff < grid.length; rOff++) {
        const targetRow = displayedRows[startRow + rOff];
        if (!targetRow) break;
        const rowCells = grid[rOff];
        for (let cOff = 0; cOff < rowCells.length; cOff++) {
          const targetCol = orderedColumns[startCol + cOff];
          if (!targetCol) break;
          const valRaw = rowCells[cOff].trim();
          const val = valRaw === '' || valRaw === '-' ? null : valRaw;
          if (targetRow.isNewDraft && typeof targetRow.newDraftIdx === 'number') {
            nextAdded[targetRow.newDraftIdx][targetCol] = val;
          } else {
            nextEdits[cellEditKey(targetRow.rowKey, targetCol)] = val;
          }
        }
      }

      setCellEdits(nextEdits);
      setAddedRows(nextAdded);
      setSuccessMsg(`Pasted ${grid.length} row(s) into draft changes. Click Save Changes to commit.`);
    },
    [activeCell, addedRows, canEdit, cellEdits, displayedRows, orderedColumns, pushUndoSnapshot]
  );

  const handleCopySelection = useCallback(async () => {
    if (!canEdit || !selectedBounds) return;
    const lines: string[] = [];
    for (let r = selectedBounds.rMin; r <= selectedBounds.rMax; r++) {
      const row = displayedRows[r];
      const cells: string[] = [];
      for (let c = selectedBounds.cMin; c <= selectedBounds.cMax; c++) {
        const v = getCellRawValue(row, orderedColumns[c]);
        cells.push(isMissingValue(v) ? '' : String(v));
      }
      lines.push(cells.join('\t'));
    }
    const tsv = lines.join('\n');
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(tsv);
      }
      setSuccessMsg(
        `Copied ${selectedBounds.rMax - selectedBounds.rMin + 1}×${
          selectedBounds.cMax - selectedBounds.cMin + 1
        } cell(s) to clipboard.`
      );
    } catch {
      setErrorMsg('Clipboard write permission denied by browser.');
    }
  }, [canEdit, displayedRows, getCellRawValue, orderedColumns, selectedBounds]);

  const handlePasteFromClipboard = useCallback(async () => {
    if (!canEdit || !activeCell) return;
    try {
      if (navigator.clipboard?.readText) {
        const text = await navigator.clipboard.readText();
        if (text) applyTsvPaste(text);
      }
    } catch {
      setErrorMsg('Use Ctrl+V on a selected cell to paste spreadsheet data.');
    }
  }, [activeCell, applyTsvPaste, canEdit]);

  const handleBulkFillSelected = (clearValues = false) => {
    if (!canEdit || !selectedBounds) return;
    pushUndoSnapshot();
    const fillVal = clearValues || bulkFillValue.trim() === '' ? null : bulkFillValue.trim();
    const nextEdits = { ...cellEdits };
    const nextAdded = addedRows.map((r) => ({ ...r }));

    for (let r = selectedBounds.rMin; r <= selectedBounds.rMax; r++) {
      const row = displayedRows[r];
      if (!row) continue;
      for (let c = selectedBounds.cMin; c <= selectedBounds.cMax; c++) {
        const col = orderedColumns[c];
        if (!col) continue;
        if (row.isNewDraft && typeof row.newDraftIdx === 'number') {
          nextAdded[row.newDraftIdx][col] = fillVal;
        } else {
          nextEdits[cellEditKey(row.rowKey, col)] = fillVal;
        }
      }
    }
    setCellEdits(nextEdits);
    setAddedRows(nextAdded);
    setSuccessMsg(
      `${clearValues ? 'Cleared' : 'Updated'} ${selectedCellSet.size} selected cell(s) in draft.`
    );
  };

  const handleAddDraftRow = () => {
    if (!canEdit) return;
    pushUndoSnapshot();
    const blankRow: Record<string, unknown> = {};
    for (const c of orderedColumns) {
      blankRow[c] = null;
    }
    if (activeTab === 'water_quality') {
      blankRow['State'] = 'Karnataka';
      blankRow['State LGD Code'] = 29;
      if (selectedDistrict) blankRow['District'] = selectedDistrict;
    }
    setAddedRows((prev) => [...prev, blankRow]);
    const newKey = `__new__:${addedRows.length}`;
    const firstCol = orderedColumns[0] || (activeTab === 'water_quality' ? 'Station' : 'Parameter');
    setActiveCell({ rowKey: newKey, col: firstCol });
    setSelectionAnchor({ rowKey: newKey, col: firstCol });
    setSelectionFocus({ rowKey: newKey, col: firstCol });
    setSuccessMsg('Added blank draft row at top of table. Fill required fields and click Save Changes.');
  };

  const handleToggleDeleteRow = (row: DisplayRow) => {
    if (row.isNewDraft && typeof row.newDraftIdx === 'number') {
      pushUndoSnapshot();
      const idxToRemove = row.newDraftIdx;
      setAddedRows((prev) => prev.filter((_, i) => i !== idxToRemove));
      return;
    }
    if (!isAdmin || row.existingRowIndex === null) return;
    pushUndoSnapshot();
    const targetIdx = row.existingRowIndex;
    setDeletedRowIndices((prev) =>
      prev.includes(targetIdx) ? prev.filter((x) => x !== targetIdx) : [...prev, targetIdx]
    );
  };

  const handleSaveBatchChanges = async () => {
    if (!canEdit || !hasUnsavedChanges) return;
    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const cellEditPayload = Object.entries(cellEdits)
        .filter(([k]) => !k.startsWith('__new__:'))
        .map(([k, val]) => {
          const sep = k.indexOf('::');
          const rStr = k.slice(0, sep);
          const col = k.slice(sep + 2);
          return {
            row_index: Number(rStr),
            column: col,
            value: val,
          };
        })
        .filter((item) => !Number.isNaN(item.row_index));

      const res = await authAxios.post(`/data-management/${activeTab}/batch-commit`, {
        expected_version: activeVersion,
        cell_edits: cellEditPayload,
        added_rows: addedRows,
        deleted_row_indices: isAdmin ? deletedRowIndices : [],
        column_order: columnOrder,
        notes: 'Excel spreadsheet editor commit',
      });

      const d = res.data;
      resetDraftState();
      setSuccessMsg(
        `Saved to v${d.version}: ${d.edited_cells} cell edit(s), ${d.added_rows} added row(s), ${d.deleted_rows} deleted row(s). Downstream modules synchronized.`
      );
      await loadAllData();
    } catch (e) {
      setErrorMsg(formatApiError(e, 'Failed to save spreadsheet changes.'));
    } finally {
      setSaving(false);
    }
  };

  const handleAddColumnSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canEdit || !newColName.trim()) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const endpoint =
        activeTab === 'water_quality'
          ? '/data-management/water-quality/columns'
          : '/data-management/purification/columns';
      await authAxios.post(endpoint, {
        expected_version: activeVersion,
        column_name: newColName.trim(),
        description:
          newColDescription.trim().length >= 3
            ? newColDescription.trim()
            : `Custom ${newColType} column (${newColName.trim()})`,
        data_type: newColType,
        parameter_category: newColCategory,
        unit: newColUnit.trim() || null,
      });
      setNewColName('');
      setNewColDescription('');
      setNewColUnit('');
      setNewColDefault('');
      setShowAddColForm(false);
      setSuccessMsg(`Column "${newColName.trim()}" added cleanly and synchronized.`);
      await loadAllData();
    } catch (err) {
      setErrorMsg(formatApiError(err, 'Failed to add column.'));
    }
  };

  const handleAddSingleRecordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canEdit) return;
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      if (activeTab === 'water_quality') {
        const measurements: Record<string, number> = {};
        if (newWqPh.trim() !== '') {
          measurements['Potential of Hydrogen (pH)'] = Number(newWqPh);
        }
        await authAxios.post('/data-management/water-quality/records', {
          expected_version: activeVersion,
          district: newWqDistrict,
          water_type: newWqType,
          source_agency: newWqAgency,
          station: newWqStation.trim(),
          latitude: Number(newWqLat),
          longitude: Number(newWqLon),
          measurements,
        });
        setNewWqStation('');
        setNewWqPh('');
      } else {
        await authAxios.post('/data-management/purification/records', {
          expected_version: activeVersion,
          parameter: newPurParam.trim(),
          unit_or_reporting_basis: newPurUnit.trim(),
          parameter_role: newPurRole.trim(),
          drinking_water_limit: newPurDrinkingLimit.trim() || 'Not configured',
          irrigation_limit_or_guidance: newPurIrrLimit.trim() || 'Not configured',
          aquatic_life_limit_or_guidance: newPurAquLimit.trim() || 'Not configured',
          purification_methods: newPurMethods.trim(),
          purification_substances: newPurSubstances.trim(),
          treatment_conditions: newPurConditions.trim() || 'Engineering validation required',
          treatment_notes_and_limitations: newPurNotes.trim() || 'Verified reference record',
          reference_standard: newPurRef.trim() || 'BIS IS 10500 / CPCB',
        });
        setNewPurParam('');
        setNewPurMethods('');
        setNewPurSubstances('');
      }
      setShowAddForm(false);
      setSuccessMsg('New record added, validated, and synchronized.');
      await loadAllData();
    } catch (err) {
      setErrorMsg(formatApiError(err, 'Failed to add new record.'));
    }
  };

  // Column resize drag
  const handleStartColumnResize = (col: string, e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    const startX = e.clientX;
    const startW = colWidths[col] ?? 155;
    const onMove = (moveEv: MouseEvent) => {
      const nextW = Math.max(90, Math.min(480, startW + (moveEv.clientX - startX)));
      setColWidths((prev) => ({ ...prev, [col]: nextW }));
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  };

  const toggleSortColumn = (col: string) => {
    setSortSpec((prev) => {
      if (!prev || prev.column !== col) return { column: col, direction: 'asc' };
      if (prev.direction === 'asc') return { column: col, direction: 'desc' };
      return null;
    });
  };

  // Compute sticky left offsets for frozen columns (# always at left=0 width=56)
  const frozenSet = useMemo(() => new Set(frozenByTab[activeTab] || []), [activeTab, frozenByTab]);
  const stickyLeftByCol = useMemo(() => {
    const map: Record<string, number> = {};
    let offset = 56; // '#' column width
    for (const col of orderedColumns) {
      if (frozenSet.has(col)) {
        map[col] = offset;
        offset += colWidths[col] ?? 155;
      }
    }
    return map;
  }, [colWidths, frozenSet, orderedColumns]);

  // Virtualization window
  const totalDisplayed = displayedRows.length;
  const startIdx = Math.max(0, Math.floor(scrollTop / ROW_HEIGHT) - OVERSCAN_ROWS);
  const visibleCount = Math.ceil(VIEWPORT_HEIGHT / ROW_HEIGHT) + OVERSCAN_ROWS * 2;
  const endIdx = Math.min(totalDisplayed, startIdx + visibleCount);
  const visibleRows = displayedRows.slice(startIdx, endIdx);
  const topSpacerHeight = startIdx * ROW_HEIGHT;
  const bottomSpacerHeight = Math.max(0, (totalDisplayed - endIdx) * ROW_HEIGHT);

  const exportCsvHref =
    activeTab === 'water_quality'
      ? buildApiUrl(
          `/data-management/water-quality/export?format=csv${
            selectedDistrict ? `&district=${encodeURIComponent(selectedDistrict)}` : ''
          }${searchText.trim() ? `&search=${encodeURIComponent(searchText.trim())}` : ''}`
        )
      : buildApiUrl('/data-management/purification/export?format=csv');

  const exportXlsxHref =
    activeTab === 'water_quality'
      ? buildApiUrl(
          `/data-management/water-quality/export?format=xlsx${
            selectedDistrict ? `&district=${encodeURIComponent(selectedDistrict)}` : ''
          }${searchText.trim() ? `&search=${encodeURIComponent(searchText.trim())}` : ''}`
        )
      : buildApiUrl('/data-management/purification/export?format=xlsx');

  const wqTotalDisplay = wqMeta.total_rows || filteredTotalByTab.water_quality;
  const wqColsDisplay = wqMeta.total_columns || columnsByTab.water_quality.length;
  const purTotalDisplay = purMeta.total_rows || filteredTotalByTab.purification_knowledge;
  const purColsDisplay = purMeta.total_columns || columnsByTab.purification_knowledge.length;

  return (
    <div
      className="space-y-4"
      onPaste={(e) => {
        if (!canEdit || editingCell || !activeCell) return;
        const target = e.target as HTMLElement | null;
        if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA')) return;
        const pasted = e.clipboardData?.getData('text/plain');
        if (pasted) {
          e.preventDefault();
          applyTsvPaste(pasted);
        }
      }}
      onKeyDown={(e) => {
        if (!canEdit || editingCell) return;
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c' && selectionAnchor) {
          const target = e.target as HTMLElement | null;
          if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA')) return;
          e.preventDefault();
          void handleCopySelection();
        } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && undoStack.length > 0) {
          const target = e.target as HTMLElement | null;
          if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA')) return;
          e.preventDefault();
          handleUndo();
        }
      }}
    >
      {/* Header Summary Card */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Table2 className="h-5 w-5 text-[#142D4E]" />
              <h2 className="text-lg font-bold text-slate-900">
                {canEdit ? 'Dataset Management' : 'Datasets'}
              </h2>
              {canEdit ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  {isAdmin ? 'Administrator Spreadsheet Access' : 'Authorized Editor Spreadsheet Access'}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                  <Lock className="h-3.5 w-3.5" />
                  Read-Only Public Access
                </span>
              )}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              {canEdit
                ? 'Excel-style editor for both Karnataka monitoring observations and purification knowledge standards. Saving validates all changes, updates SHA-256 versions, and synchronizes all downstream analytics, maps, assessments, and PDFs.'
                : 'Read-only dataset explorer displaying all columns and records across the active water-quality and purification knowledge datasets.'}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 font-medium text-slate-700">
              WQ v{wqMeta.version} ({wqTotalDisplay.toLocaleString()} × {wqColsDisplay})
            </span>
            <span className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 font-medium text-slate-700">
              Purification v{purMeta.version} ({purTotalDisplay.toLocaleString()} × {purColsDisplay})
            </span>
            <button
              type="button"
              onClick={() => void loadAllData()}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
        </div>

        {/* Dataset Tabs + Toolbar Actions */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => handleSwitchTab('water_quality')}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                activeTab === 'water_quality'
                  ? 'bg-[#142D4E] text-white'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              Tab 1: Water Quality Dataset ({wqTotalDisplay.toLocaleString()} rows · {wqColsDisplay} cols)
            </button>
            <button
              type="button"
              onClick={() => handleSwitchTab('purification_knowledge')}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                activeTab === 'purification_knowledge'
                  ? 'bg-[#142D4E] text-white'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              Tab 2: Purification Knowledge Dataset ({purTotalDisplay.toLocaleString()} rows · {purColsDisplay} cols)
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <a
              href={exportCsvHref}
              download
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5 text-slate-600" />
              {activeTab === 'water_quality' && selectedDistrict
                ? `Download CSV (${selectedDistrict})`
                : 'Download CSV'}
            </a>

            {canEdit && (
              <>
                <a
                  href={exportXlsxHref}
                  download
                  className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5" />
                  Export XLSX
                </a>

                {isAdmin && (
                  <button
                    type="button"
                    onClick={() => setShowImportModal(true)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-blue-300 bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-800 hover:bg-blue-100"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    Import XLSX
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => setShowAddForm((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#142D4E] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#1C3D6A]"
                >
                  <Plus className="h-3.5 w-3.5" />
                  {activeTab === 'water_quality' ? 'Add Observation' : 'Add Reference Standard'}
                </button>

                <button
                  type="button"
                  onClick={handleAddDraftRow}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <Plus className="h-3.5 w-3.5 text-emerald-600" />
                  + Draft Row
                </button>

                <button
                  type="button"
                  onClick={() => setShowAddColForm((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <Plus className="h-3.5 w-3.5 text-blue-600" />
                  Add Column
                </button>

                <button
                  type="button"
                  onClick={() => setShowColumnManager(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <Columns3 className="h-3.5 w-3.5 text-slate-600" />
                  Columns
                </button>

                <button
                  type="button"
                  onClick={() => setShowAuditLogs((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <History className="h-3.5 w-3.5 text-slate-600" />
                  My Audit Logs ({auditLogs.length})
                </button>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Notifications */}
      {errorMsg && (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-800">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600" />
            <span>{errorMsg}</span>
          </div>
          <button type="button" onClick={() => setErrorMsg(null)} className="text-red-500 hover:text-red-800">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {successMsg && (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            <span>{successMsg}</span>
          </div>
          <button type="button" onClick={() => setSuccessMsg(null)} className="text-emerald-600 hover:text-emerald-900">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Collapsible Add Column Form (Editors + Admins) */}
      {canEdit && showAddColForm && (
        <form
          onSubmit={handleAddColumnSubmit}
          className="rounded-xl border border-blue-200 bg-white p-4 shadow-sm space-y-3"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900">Add Dynamic Column ({activeTab})</h3>
            <button type="button" onClick={() => setShowAddColForm(false)} className="text-slate-400 hover:text-slate-700">
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
            <label className="block text-xs">
              <span className="font-semibold text-slate-700">Column Name</span>
              <input
                type="text"
                required
                value={newColName}
                onChange={(e) => setNewColName(e.target.value)}
                placeholder="e.g. Microplastics (particles/L)"
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </label>
            <label className="block text-xs">
              <span className="font-semibold text-slate-700">Type</span>
              <select
                value={newColType}
                onChange={(e) => setNewColType(e.target.value as 'float' | 'int' | 'string')}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              >
                <option value="float">Float (numeric)</option>
                <option value="int">Integer</option>
                <option value="string">Text</option>
              </select>
            </label>
            <label className="block text-xs">
              <span className="font-semibold text-slate-700">Category</span>
              <select
                value={newColCategory}
                onChange={(e) =>
                  setNewColCategory(e.target.value as 'custom_unconfigured' | 'metadata')
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              >
                <option value="custom_unconfigured">Measured Parameter (Unconfigured)</option>
                <option value="metadata">Source Metadata</option>
              </select>
            </label>
            <label className="block text-xs">
              <span className="font-semibold text-slate-700">Unit</span>
              <input
                type="text"
                value={newColUnit}
                onChange={(e) => setNewColUnit(e.target.value)}
                placeholder="e.g. mg/L"
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </label>
            <label className="block text-xs">
              <span className="font-semibold text-slate-700">Description</span>
              <input
                type="text"
                value={newColDescription}
                onChange={(e) => setNewColDescription(e.target.value)}
                placeholder="e.g. Custom water-quality metric"
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </label>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowAddColForm(false)}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-lg bg-[#142D4E] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#1C3D6A]"
            >
              Create Column
            </button>
          </div>
        </form>
      )}

      {/* Collapsible Add Observation / Reference Standard Form */}
      {canEdit && showAddForm && (
        <form
          onSubmit={handleAddSingleRecordSubmit}
          className="rounded-xl border border-emerald-200 bg-white p-4 shadow-sm space-y-3"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900">
              {activeTab === 'water_quality'
                ? 'Add Validated Water-Quality Observation'
                : 'Add Purification Reference Standard'}
            </h3>
            <button type="button" onClick={() => setShowAddForm(false)} className="text-slate-400 hover:text-slate-700">
              <X className="h-4 w-4" />
            </button>
          </div>
          {activeTab === 'water_quality' ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
              <input
                type="text"
                required
                placeholder="Station Name"
                value={newWqStation}
                onChange={(e) => setNewWqStation(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <select
                value={newWqDistrict}
                onChange={(e) => setNewWqDistrict(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              >
                {districtOptions.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
              <select
                value={newWqType}
                onChange={(e) =>
                  setNewWqType(
                    e.target.value as 'Groundwater' | 'Surface water' | 'Suspended sediments'
                  )
                }
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              >
                <option value="Groundwater">Groundwater</option>
                <option value="Surface water">Surface water</option>
                <option value="Suspended sediments">Suspended sediments</option>
              </select>
              <select
                value={newWqAgency}
                onChange={(e) => setNewWqAgency(e.target.value as 'CGWB' | 'CPCB' | 'CWC')}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              >
                <option value="CGWB">CGWB</option>
                <option value="CPCB">CPCB</option>
                <option value="CWC">CWC</option>
              </select>
              <input
                type="number"
                step="any"
                required
                placeholder="Latitude (11.5 - 18.6)"
                value={newWqLat}
                onChange={(e) => setNewWqLat(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                type="number"
                step="any"
                required
                placeholder="Longitude (74.0 - 78.6)"
                value={newWqLon}
                onChange={(e) => setNewWqLon(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                type="number"
                step="any"
                placeholder="Initial pH (optional)"
                value={newWqPh}
                onChange={(e) => setNewWqPh(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                Add & Synchronize
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <input
                type="text"
                required
                placeholder="Parameter Name"
                value={newPurParam}
                onChange={(e) => setNewPurParam(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                type="text"
                required
                placeholder="Unit / Reporting Basis"
                value={newPurUnit}
                onChange={(e) => setNewPurUnit(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                type="text"
                required
                placeholder="Parameter Role"
                value={newPurRole}
                onChange={(e) => setNewPurRole(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                type="text"
                required
                placeholder="Purification Methods"
                value={newPurMethods}
                onChange={(e) => setNewPurMethods(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                type="text"
                required
                placeholder="Purification Substances / Media"
                value={newPurSubstances}
                onChange={(e) => setNewPurSubstances(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                Add Standard & Synchronize
              </button>
            </div>
          )}
        </form>
      )}

      {/* Search, Filter & Excel Formula/Action Bar */}
      <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-1 flex-wrap items-center gap-2 min-w-[260px]">
            <div className="relative flex-1 min-w-[200px] max-w-md">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
              <input
                type="text"
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                placeholder="Search across all columns..."
                aria-label="Search dataset table"
                className="w-full rounded-lg border border-slate-300 py-1.5 pl-8 pr-3 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>

            {activeTab === 'water_quality' && (
              <select
                aria-label="Filter dataset by district"
                value={selectedDistrict}
                onChange={(e) => setSelectedDistrict(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-blue-500 focus:outline-none"
              >
                <option value="">All Districts (31)</option>
                {districtOptions.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            )}
          </div>

          <div className="text-xs text-slate-600">
            Showing <span className="font-semibold text-slate-900">{displayedRows.length.toLocaleString()}</span> of{' '}
            <span className="font-semibold text-slate-900">{activeMeta.total_rows.toLocaleString()}</span> records
            {' · '}
            <span>{orderedColumns.length} columns</span>
          </div>
        </div>

        {/* Excel Formula Bar & Batch Edit Toolbar (Authorized Users Only) */}
        {canEdit && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-2.5 text-xs">
            <div className="flex flex-1 flex-wrap items-center gap-2 min-w-[260px]">
              <span className="rounded border border-slate-300 bg-slate-100 px-2 py-1 font-mono text-[11px] font-semibold text-slate-700">
                {activeCell ? activeCell.col : 'Select a cell'}
              </span>
              <input
                type="text"
                value={formulaBarValue}
                disabled={!activeCell}
                placeholder={activeCell ? 'Edit active cell value and press Enter...' : 'Double-click any cell or click to edit'}
                aria-label="Formula bar cell editor"
                onChange={(e) => setFormulaBarValue(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && activeCell) {
                    e.preventDefault();
                    const row = displayedRows.find((r) => r.rowKey === activeCell.rowKey);
                    if (row) stageCellEdit(row, activeCell.col, formulaBarValue);
                  }
                }}
                onBlur={() => {
                  if (!activeCell) return;
                  const row = displayedRows.find((r) => r.rowKey === activeCell.rowKey);
                  if (row) stageCellEdit(row, activeCell.col, formulaBarValue);
                }}
                className="flex-1 min-w-[180px] rounded-lg border border-slate-300 px-2.5 py-1 text-xs focus:border-blue-500 focus:outline-none disabled:bg-slate-50"
              />

              <button
                type="button"
                disabled={!selectionAnchor}
                onClick={() => void handleCopySelection()}
                title="Copy selected cells (Ctrl+C)"
                className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <ClipboardCopy className="h-3.5 w-3.5" />
                Copy
              </button>

              <button
                type="button"
                disabled={!activeCell}
                onClick={() => void handlePasteFromClipboard()}
                title="Paste TSV range (Ctrl+V)"
                className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <ClipboardPaste className="h-3.5 w-3.5" />
                Paste
              </button>

              {selectedCellSet.size > 1 && (
                <div className="flex items-center gap-1 rounded-lg border border-blue-200 bg-blue-50 px-2 py-0.5">
                  <span className="text-[11px] font-semibold text-blue-800">
                    {selectedCellSet.size} selected:
                  </span>
                  <input
                    type="text"
                    value={bulkFillValue}
                    onChange={(e) => setBulkFillValue(e.target.value)}
                    placeholder="Fill value..."
                    className="w-24 rounded border border-blue-300 bg-white px-1.5 py-0.5 text-[11px]"
                  />
                  <button
                    type="button"
                    onClick={() => handleBulkFillSelected(false)}
                    className="rounded bg-blue-600 px-2 py-0.5 text-[11px] font-semibold text-white hover:bg-blue-700"
                  >
                    Fill
                  </button>
                  <button
                    type="button"
                    onClick={() => handleBulkFillSelected(true)}
                    className="rounded border border-blue-300 bg-white px-2 py-0.5 text-[11px] font-medium text-blue-700 hover:bg-blue-100"
                  >
                    Clear
                  </button>
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={undoStack.length === 0}
                onClick={handleUndo}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <Undo2 className="h-3.5 w-3.5" />
                Undo
              </button>

              <button
                type="button"
                disabled={!hasUnsavedChanges || saving}
                onClick={resetDraftState}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Cancel
              </button>

              <button
                type="button"
                disabled={!hasUnsavedChanges || saving}
                onClick={() => void handleSaveBatchChanges()}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1 text-xs font-semibold text-white transition-colors disabled:opacity-40 ${
                  hasUnsavedChanges
                    ? 'bg-emerald-600 hover:bg-emerald-700'
                    : 'bg-slate-400'
                }`}
              >
                <Save className="h-3.5 w-3.5" />
                {saving
                  ? 'Saving & Syncing...'
                  : hasUnsavedChanges
                    ? `Save Changes (${pendingChangeCount})`
                    : 'Save Changes'}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Virtualized Excel-Style Spreadsheet Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div
          ref={tableScrollRef}
          onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}
          style={{ maxHeight: `${VIEWPORT_HEIGHT}px` }}
          className="overflow-auto"
        >
          <table className="min-w-full border-collapse text-xs">
            <thead className="sticky top-0 z-20 bg-slate-100 text-slate-700 shadow-sm">
              <tr>
                <th
                  style={{ width: 56, minWidth: 56, left: 0 }}
                  className="sticky left-0 z-30 border-b border-r border-slate-200 bg-slate-100 px-2 py-2.5 text-center font-bold"
                >
                  #
                </th>
                {orderedColumns.map((col) => {
                  const isFrozen = frozenSet.has(col);
                  const w = colWidths[col] ?? 155;
                  const stickyLeft = stickyLeftByCol[col];
                  const isSortedAsc = sortSpec?.column === col && sortSpec.direction === 'asc';
                  const isSortedDesc = sortSpec?.column === col && sortSpec.direction === 'desc';

                  return (
                    <th
                      key={col}
                      style={{
                        width: w,
                        minWidth: w,
                        maxWidth: w,
                        ...(isFrozen ? { left: stickyLeft } : {}),
                      }}
                      className={`group relative select-none border-b border-r border-slate-200 px-2.5 py-2.5 text-left font-semibold whitespace-nowrap ${
                        isFrozen ? 'sticky z-30 bg-slate-100' : 'bg-slate-100'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-1 pr-2">
                        <span className="truncate" title={col}>
                          {col}
                        </span>
                        <button
                          type="button"
                          onClick={() => toggleSortColumn(col)}
                          title={`Sort by ${col}`}
                          className="rounded p-0.5 text-slate-400 hover:bg-slate-200 hover:text-slate-800"
                        >
                          {isSortedAsc ? (
                            <ArrowUp className="h-3 w-3 text-blue-600" />
                          ) : isSortedDesc ? (
                            <ArrowDown className="h-3 w-3 text-blue-600" />
                          ) : (
                            <ArrowUpDown className="h-3 w-3 opacity-60" />
                          )}
                        </button>
                      </div>
                      <div
                        role="separator"
                        aria-orientation="vertical"
                        onMouseDown={(e) => handleStartColumnResize(col, e)}
                        title="Drag to resize column"
                        className="absolute top-0 right-0 h-full w-1.5 cursor-col-resize hover:bg-blue-400"
                      />
                    </th>
                  );
                })}
                {isAdmin && (
                  <th className="border-b border-slate-200 bg-slate-100 px-3 py-2.5 text-right font-semibold whitespace-nowrap">
                    Actions
                  </th>
                )}
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-100 bg-white">
              {topSpacerHeight > 0 && (
                <tr>
                  <td
                    colSpan={orderedColumns.length + (isAdmin ? 2 : 1)}
                    style={{ height: topSpacerHeight, padding: 0 }}
                  />
                </tr>
              )}

              {visibleRows.length === 0 ? (
                <tr>
                  <td
                    colSpan={orderedColumns.length + (isAdmin ? 2 : 1)}
                    className="px-4 py-10 text-center text-xs text-slate-500"
                  >
                    {loading ? 'Loading dataset records...' : 'No records match the current filter.'}
                  </td>
                </tr>
              ) : (
                visibleRows.map((row, localIdx) => {
                  const displayNum = startIdx + localIdx + 1;
                  const isStagedDelete =
                    row.existingRowIndex !== null && deletedRowIndices.includes(row.existingRowIndex);

                  return (
                    <tr
                      key={row.rowKey}
                      style={{ height: ROW_HEIGHT }}
                      className={
                        isStagedDelete
                          ? 'bg-red-50/70 text-red-700 line-through opacity-75'
                          : row.isNewDraft
                            ? 'bg-emerald-50/60'
                            : 'hover:bg-slate-50/80'
                      }
                    >
                      <td
                        style={{ width: 56, minWidth: 56, left: 0 }}
                        className={`sticky left-0 z-10 border-r border-slate-200 px-2 py-1.5 text-center font-mono text-[11px] font-semibold ${
                          row.isNewDraft
                            ? 'bg-emerald-50 text-emerald-800'
                            : isStagedDelete
                              ? 'bg-red-50 text-red-700'
                              : 'bg-slate-50 text-slate-600'
                        }`}
                      >
                        {row.isNewDraft ? `NEW` : displayNum}
                      </td>

                      {orderedColumns.map((col) => {
                        const key = cellEditKey(row.rowKey, col);
                        const rawVal = getCellRawValue(row, col);
                        const formatted = formatCellValue(rawVal);
                        const isDirty = !row.isNewDraft && key in cellEdits;
                        const isEditing =
                          canEdit &&
                          editingCell?.rowKey === row.rowKey &&
                          editingCell?.col === col;
                        const isActive =
                          canEdit && activeCell?.rowKey === row.rowKey && activeCell?.col === col;
                        const isInRange = canEdit && selectedCellSet.has(key);
                        const isFrozen = frozenSet.has(col);
                        const w = colWidths[col] ?? 155;
                        const stickyLeft = stickyLeftByCol[col];

                        return (
                          <td
                            key={col}
                            style={{
                              width: w,
                              minWidth: w,
                              maxWidth: w,
                              ...(isFrozen ? { left: stickyLeft } : {}),
                            }}
                            onClick={(e) => {
                              if (!canEdit) return;
                              const coord = { rowKey: row.rowKey, col };
                              if (e.shiftKey && selectionAnchor) {
                                setSelectionFocus(coord);
                                setActiveCell(coord);
                              } else {
                                setActiveCell(coord);
                                setSelectionAnchor(coord);
                                setSelectionFocus(coord);
                              }
                            }}
                            onDoubleClick={() => {
                              if (!canEdit || isStagedDelete) return;
                              const coord = { rowKey: row.rowKey, col };
                              setActiveCell(coord);
                              setSelectionAnchor(coord);
                              setSelectionFocus(coord);
                              setEditingCell(coord);
                              setEditingValue(isMissingValue(rawVal) ? '' : String(rawVal));
                            }}
                            onKeyDown={(e) => {
                              if (!canEdit || isEditing || isStagedDelete) return;
                              if (e.key === 'Enter' || e.key === 'F2') {
                                e.preventDefault();
                                setEditingCell({ rowKey: row.rowKey, col });
                                setEditingValue(isMissingValue(rawVal) ? '' : String(rawVal));
                              }
                            }}
                            tabIndex={canEdit ? 0 : undefined}
                            title={formatted}
                            className={`relative truncate border-r border-slate-100 px-2.5 py-1.5 whitespace-nowrap ${
                              isFrozen ? 'sticky z-10 ' : ''
                            }${
                              isActive
                                ? 'bg-blue-50 ring-2 ring-inset ring-blue-600'
                                : isInRange
                                  ? 'bg-blue-50/70 ring-1 ring-inset ring-blue-300'
                                  : isDirty
                                    ? 'bg-amber-50 font-semibold text-amber-950'
                                    : isFrozen
                                      ? row.isNewDraft
                                        ? 'bg-emerald-50'
                                        : 'bg-white'
                                      : ''
                            } ${canEdit && !isStagedDelete ? 'cursor-cell' : ''}`}
                          >
                            {isEditing ? (
                              <input
                                type="text"
                                autoFocus
                                aria-label={`Edit ${col} row ${row.isNewDraft ? 'new' : displayNum}`}
                                value={editingValue}
                                onChange={(e) => setEditingValue(e.target.value)}
                                onBlur={() => commitInlineEdit()}
                                onKeyDown={(e) => {
                                  if (e.key === 'Enter') {
                                    e.preventDefault();
                                    commitInlineEdit('down');
                                  } else if (e.key === 'Tab') {
                                    e.preventDefault();
                                    commitInlineEdit('right');
                                  } else if (e.key === 'Escape') {
                                    e.preventDefault();
                                    setEditingCell(null);
                                  }
                                }}
                                className="w-full rounded border border-blue-500 bg-white px-1.5 py-0.5 text-xs font-normal text-slate-900 focus:outline-none"
                              />
                            ) : (
                              <span
                                className={
                                  formatted === '-' ? 'text-slate-400' : 'text-slate-800'
                                }
                              >
                                {formatted}
                              </span>
                            )}
                            {isDirty && !isEditing && (
                              <span className="absolute top-0.5 right-0.5 h-1.5 w-1.5 rounded-full bg-amber-500" />
                            )}
                          </td>
                        );
                      })}

                      {isAdmin && (
                        <td className="px-2.5 py-1.5 text-right whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => handleToggleDeleteRow(row)}
                            className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-medium ${
                              isStagedDelete
                                ? 'bg-slate-200 text-slate-700 hover:bg-slate-300'
                                : 'text-red-700 hover:bg-red-50'
                            }`}
                          >
                            {isStagedDelete ? (
                              <>
                                <Undo2 className="h-3 w-3" /> Restore
                              </>
                            ) : (
                              <>
                                <Trash2 className="h-3 w-3" /> Delete
                              </>
                            )}
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })
              )}

              {bottomSpacerHeight > 0 && (
                <tr>
                  <td
                    colSpan={orderedColumns.length + (isAdmin ? 2 : 1)}
                    style={{ height: bottomSpacerHeight, padding: 0 }}
                  />
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Audit Logs Drawer (Authorized Editors + Administrators) */}
      {canEdit && showAuditLogs && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900">
              Audit Logs ({isAdmin ? 'All Editors' : 'My Dataset Changes'})
            </h3>
            <button
              type="button"
              onClick={() => setShowAuditLogs(false)}
              className="text-xs text-slate-500 hover:text-slate-800"
            >
              Close
            </button>
          </div>
          {auditLogs.length === 0 ? (
            <p className="text-xs text-slate-500">No dataset edit audit logs recorded yet.</p>
          ) : (
            <div className="max-h-56 overflow-auto rounded-lg border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="px-3 py-1.5 text-left font-semibold text-slate-600">When</th>
                    <th className="px-3 py-1.5 text-left font-semibold text-slate-600">User</th>
                    <th className="px-3 py-1.5 text-left font-semibold text-slate-600">Action</th>
                    <th className="px-3 py-1.5 text-left font-semibold text-slate-600">Dataset</th>
                    <th className="px-3 py-1.5 text-left font-semibold text-slate-600">Field / Record</th>
                    <th className="px-3 py-1.5 text-left font-semibold text-slate-600">Versions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {auditLogs.map((log, idx) => (
                    <tr key={log.audit_id ?? log.id ?? idx}>
                      <td className="px-3 py-1.5 text-slate-500 whitespace-nowrap">
                        {log.timestamp || log.created_at || '-'}
                      </td>
                      <td className="px-3 py-1.5 font-medium text-slate-800">{log.username}</td>
                      <td className="px-3 py-1.5 text-slate-700">{log.operation || log.action}</td>
                      <td className="px-3 py-1.5 text-slate-600">{log.dataset || log.dataset_key}</td>
                      <td className="px-3 py-1.5 text-slate-600">
                        {(log.changed_fields && log.changed_fields.length > 0
                          ? log.changed_fields.join(', ')
                          : log.field_name) ||
                          log.record_id ||
                          '-'}
                      </td>
                      <td className="px-3 py-1.5 text-slate-600">
                        v{log.version_before ?? log.before_version ?? '?'} → v
                        {log.version_after ?? log.after_version ?? '?'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Column Manager Modal (Reorder, Freeze, Resize, Impact-checked Delete) */}
      {canEdit && showColumnManager && (
        <ColumnManagerModal
          datasetKey={activeTab}
          version={activeVersion}
          columns={orderedColumns}
          frozenColumns={frozenByTab[activeTab] || []}
          colWidths={colWidths}
          isAdmin={isAdmin}
          onReorderColumns={(newOrder) => {
            pushUndoSnapshot();
            setColumnOrder(newOrder);
          }}
          onToggleFrozen={(col) => {
            setFrozenByTab((prev) => {
              const cur = prev[activeTab] || [];
              return {
                ...prev,
                [activeTab]: cur.includes(col) ? cur.filter((x) => x !== col) : [...cur, col],
              };
            });
          }}
          onResizeColumn={(col, w) => setColWidths((prev) => ({ ...prev, [col]: w }))}
          onColumnDeleted={(msg) => {
            setShowColumnManager(false);
            resetDraftState();
            setSuccessMsg(msg);
            void loadAllData();
          }}
          onClose={() => setShowColumnManager(false)}
        />
      )}

      {/* XLSX Import Modal (Administrator Only) */}
      {isAdmin && showImportModal && (
        <XlsxImportModal
          datasetKey={activeTab}
          version={activeVersion}
          onCommitted={(msg) => {
            setShowImportModal(false);
            resetDraftState();
            setSuccessMsg(msg);
            void loadAllData();
          }}
          onClose={() => setShowImportModal(false)}
        />
      )}
    </div>
  );
};
