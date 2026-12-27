import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { DatasetManagementPage } from '../components/DatasetManagementPage';
import { authAxios } from '../context/AuthContext';

const mockAuthState = {
  user: null as { username: string; role: string } | null,
  isAdmin: false,
  isEditorOrAdmin: false,
};

vi.mock('../context/AuthContext', () => ({
  useAuth: () => mockAuthState,
  authAxios: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

const SAMPLE_WQ_COLS = [
  'State',
  'District',
  'Water_Type',
  'Source_Agency',
  'Station',
  'Potential of Hydrogen (pH)',
  'Chloride (mg/L)',
  'Arsenic (mg/L)',
];

const SAMPLE_WQ_ITEMS = [
  {
    row_index: 0,
    source_id: 'KA-GW-001',
    district: 'Bangalore Urban',
    station: 'Sankey Tank Borewell',
    raw_values: {
      State: 'Karnataka',
      District: 'Bangalore Urban',
      Water_Type: 'Groundwater',
      Source_Agency: 'CGWB',
      Station: 'Sankey Tank Borewell',
      'Potential of Hydrogen (pH)': 7.6,
      'Chloride (mg/L)': 45.2,
      'Arsenic (mg/L)': 0,
    },
  },
  {
    row_index: 1,
    source_id: 'KA-SW-002',
    district: 'Mysore',
    station: 'Kukkarahalli Lake',
    raw_values: {
      State: 'Karnataka',
      District: 'Mysore',
      Water_Type: 'Surface water',
      Source_Agency: 'CPCB',
      Station: 'Kukkarahalli Lake',
      'Potential of Hydrogen (pH)': 8.1,
      'Chloride (mg/L)': null,
      'Arsenic (mg/L)': 0.002,
    },
  },
];

const SAMPLE_PUR_COLS = [
  'Parameter',
  'Unit_or_Reporting_Basis',
  'Purification_Methods',
  'Purification_Substances',
  'Treatment_Notes_and_Limitations',
];

const SAMPLE_PUR_ITEMS = [
  {
    row_index: 0,
    parameter: 'Arsenic',
    raw_values: {
      Parameter: 'Arsenic',
      Unit_or_Reporting_Basis: 'mg/L',
      Purification_Methods: 'Adsorption',
      Purification_Substances: 'Activated alumina',
      Treatment_Notes_and_Limitations: 'Check influent pH.',
    },
  },
];

function setupApiMocks() {
  vi.mocked(authAxios.get).mockImplementation((async (
    url: string,
    cfg?: { params?: Record<string, unknown> }
  ) => {
    if (url.startsWith('/water-quality/records')) {
      const dist = cfg?.params?.district ? String(cfg.params.district) : '';
      const filtered = dist
        ? SAMPLE_WQ_ITEMS.filter((i) => i.district === dist)
        : SAMPLE_WQ_ITEMS;
      return {
        data: {
          pagination: { page: 1, page_size: filtered.length, total_items: filtered.length, total_pages: 1 },
          columns: SAMPLE_WQ_COLS,
          items: filtered,
        },
      };
    }
    if (url.startsWith('/purification/records')) {
      return {
        data: {
          pagination: { page: 1, page_size: 1, total_items: 1, total_pages: 1 },
          columns: SAMPLE_PUR_COLS,
          items: SAMPLE_PUR_ITEMS,
        },
      };
    }
    if (url === '/water-quality/summary') {
      return { data: { total_rows: 2342, total_columns: 60, district_count: 29, dataset_version: 1 } };
    }
    if (url === '/purification/summary') {
      return { data: { total_records: 90, total_columns: 35 } };
    }
    if (url === '/data/status') {
      return {
        data: {
          datasets: [
            { dataset_key: 'water_quality', version: 1, row_count: 2342, column_count: 60 },
            { dataset_key: 'purification_knowledge', version: 1, row_count: 90, column_count: 35 },
          ],
        },
      };
    }
    if (url === '/data-management/audit-history') {
      return { data: [] };
    }
    if (url.includes('/columns/') && url.endsWith('/impact')) {
      return {
        data: {
          dataset_key: 'water_quality',
          column_name: 'Chloride (mg/L)',
          can_delete: true,
          is_protected_core: false,
          non_null_count: 1,
          dependent_modules: ['Water-Use Assessments & Forward Chaining'],
          consequences: ['1 observation holds values in Chloride (mg/L).'],
        },
      };
    }
    return { data: {} };
  }) as any);
}

describe('Datasets Page — Read-Only Public, Editor & Admin Excel Spreadsheet Controls', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setupApiMocks();
  });

  it('displays full read-only dataset tables, all 31 districts, preserved zeroes, and CSV links to public users without editing controls', async () => {
    mockAuthState.user = null;
    mockAuthState.isAdmin = false;
    mockAuthState.isEditorOrAdmin = false;

    render(<DatasetManagementPage />);

    await screen.findByText('Sankey Tank Borewell');
    expect(screen.getByText('Read-Only Public Access')).toBeInTheDocument();
    expect(screen.queryByText('Add Observation')).toBeNull();
    expect(screen.queryByText('Import XLSX')).toBeNull();
    expect(screen.queryByText('Save Changes')).toBeNull();
    expect(screen.queryByText('Actions')).toBeNull();

    // Preserves 0 as "0" and null as "-"
    expect(screen.getByText('0')).toBeInTheDocument();
    expect(screen.getByText('-')).toBeInTheDocument();

    // District filter has All Districts (31) plus Chikkaballapura & Vijayanagara
    const distSelect = screen.getByLabelText('Filter dataset by district') as HTMLSelectElement;
    expect(distSelect.options[0].text).toBe('All Districts (31)');
    expect(Array.from(distSelect.options).some((o) => o.value === 'Chikkaballapura')).toBe(true);
    expect(Array.from(distSelect.options).some((o) => o.value === 'Vijayanagara')).toBe(true);

    // Selecting Bangalore Urban updates CSV link
    fireEvent.change(distSelect, { target: { value: 'Bangalore Urban' } });
    const csvLink = await screen.findByRole('link', { name: /Download CSV \(Bangalore Urban\)/i });
    expect(csvLink).toHaveAttribute(
      'href',
      expect.stringContaining('/api/data-management/water-quality/export?format=csv&district=Bangalore%20Urban')
    );

    // Tab 2 shows Purification Knowledge Dataset cleanly
    fireEvent.click(screen.getByRole('button', { name: /Tab 2: Purification Knowledge Dataset/i }));
    await screen.findByText('Activated alumina');
    const purCsv = screen.getByRole('link', { name: /Download CSV/i });
    expect(purCsv).toHaveAttribute('href', '/api/data-management/purification/export?format=csv');
  });

  it('allows authorized editors to edit any non-pH cell inline, undo, add columns, and save via batch-commit without delete or import powers', async () => {
    mockAuthState.user = { username: 'zahid_ed', role: 'authorized_editor' };
    mockAuthState.isAdmin = false;
    mockAuthState.isEditorOrAdmin = true;

    vi.mocked(authAxios.post).mockResolvedValue({
      data: { dataset_key: 'water_quality', version: 2, edited_cells: 1, added_rows: 0, deleted_rows: 0 },
    });

    render(<DatasetManagementPage />);
    await screen.findByText('Sankey Tank Borewell');

    expect(screen.getByText('Authorized Editor Spreadsheet Access')).toBeInTheDocument();
    expect(screen.getByText('Add Observation')).toBeInTheDocument();
    expect(screen.getByText('Export XLSX')).toBeInTheDocument();
    expect(screen.queryByText('Import XLSX')).toBeNull();
    expect(screen.queryByRole('button', { name: /^Delete$/i })).toBeNull();

    // Double click any non-pH cell (e.g. 45.2 under Chloride (mg/L)) to edit inline
    const cellSpan = screen.getByText('45.2');
    fireEvent.doubleClick(cellSpan.closest('td')!);
    const inlineInput = screen.getByLabelText('Edit Chloride (mg/L) row 1');
    fireEvent.change(inlineInput, { target: { value: '275' } });
    fireEvent.keyDown(inlineInput, { key: 'Enter' });

    expect(screen.getByText('275')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Save Changes \(1\)/i })).toBeEnabled();

    // Test Undo restores 45.2
    fireEvent.click(screen.getByRole('button', { name: /^Undo$/i }));
    expect(screen.getByText('45.2')).toBeInTheDocument();

    // Re-edit via formula bar & Save Changes -> POST /data-management/water_quality/batch-commit
    fireEvent.click(screen.getByText('45.2').closest('td')!);
    const formulaInput = screen.getByLabelText('Formula bar cell editor');
    fireEvent.change(formulaInput, { target: { value: '310.5' } });
    fireEvent.keyDown(formulaInput, { key: 'Enter' });
    fireEvent.click(screen.getByRole('button', { name: /Save Changes \(1\)/i }));

    await waitFor(() => {
      expect(authAxios.post).toHaveBeenCalledWith(
        '/data-management/water_quality/batch-commit',
        expect.objectContaining({
          expected_version: 1,
          cell_edits: [{ row_index: 0, column: 'Chloride (mg/L)', value: '310.5' }],
        })
      );
    });

    // Add dynamic column works for editor
    fireEvent.click(screen.getByRole('button', { name: /Add Column/i }));
    fireEvent.change(screen.getByPlaceholderText(/Microplastics/i), { target: { value: 'ORP Test' } });
    fireEvent.change(screen.getByPlaceholderText('e.g. mg/L'), { target: { value: 'mV' } });
    fireEvent.click(screen.getByRole('button', { name: /Create Column/i }));

    await waitFor(() => {
      expect(authAxios.post).toHaveBeenCalledWith(
        '/data-management/water-quality/columns',
        expect.objectContaining({
          column_name: 'ORP Test',
          unit: 'mV',
          data_type: 'float',
        })
      );
    });
  });

  it('gives administrators row deletion, dependency-checked column deletion, and XLSX import preview controls', async () => {
    mockAuthState.user = { username: 'zahid', role: 'administrator' };
    mockAuthState.isAdmin = true;
    mockAuthState.isEditorOrAdmin = true;

    render(<DatasetManagementPage />);
    await screen.findByText('Sankey Tank Borewell');

    expect(screen.getByText('Administrator Spreadsheet Access')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Import XLSX/i })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /^Delete$/i }).length).toBeGreaterThan(0);

    // Open Columns manager modal and inspect dependency impact before delete
    fireEvent.click(screen.getByRole('button', { name: /^Columns$/i }));
    await screen.findByRole('dialog', { name: /Manage Columns/i });
    const modalDeleteBtns = screen.getAllByRole('button', { name: /^Delete$/i });
    fireEvent.click(modalDeleteBtns[modalDeleteBtns.length - 1]);
    await screen.findByText(/Delete Column Impact Check/i);
    expect(screen.getByText(/Water-Use Assessments & Forward Chaining/i)).toBeInTheDocument();
  });
});
