import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from '../App';
import { formatRoleLabel, AuthProvider } from '../context/AuthContext';
import { UserManagementPage } from '../components/UserManagementPage';
import { authAxios } from '../context/AuthContext';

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
    items: [],
  }),
  subscribeToDataEvents: vi.fn().mockReturnValue(() => {}),
  fetchSourceDetail: vi.fn(),
  assessSource: vi.fn(),
  runForwardChaining: vi.fn(),
  runConstraintSatisfaction: vi.fn(),
  fetchPurificationRecommendations: vi.fn(),
  fetchAlternativeSources: vi.fn(),
  fetchKnowledgeStatus: vi.fn(),
  listConversations: vi.fn(),
  deleteConversation: vi.fn(),
  sendChatMessage: vi.fn(),
}));

describe('Phase 8 Auth & Role-Aware Navigation', () => {
  it('shows Sign In for public users, hides admin tabs, and renders Login form', async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByText('Sign In')).toBeInTheDocument());
    expect(screen.queryByText('Users')).not.toBeInTheDocument();
    expect(screen.queryByText('Audit & Backups')).not.toBeInTheDocument();

    fireEvent.click(screen.getByText('Sign In'));
    await waitFor(() => {
      expect(screen.getByText('Sign In to AquaSense AI')).toBeInTheDocument();
    });
  });

  it('shows Users and Audit & Backups in read-only mode for Authorized Editor without Sync Monitor or mutation controls', async () => {
    const getSpy = vi.spyOn(authAxios, 'get').mockImplementation(async (url: string) => {
      if (url === '/auth/me') {
        return {
          data: {
            user: {
              id: 'USR-5BAB1973B1',
              username: 'zahid',
              email: 'mdzahidulla14@gmail.com',
              full_name: 'Mohamed Zahidulla',
              role: 'authorized_editor',
              is_active: true,
              created_at: '2026-11-29T02:59:19Z',
              last_login_at: null,
            },
          },
        } as any;
      }
      if (url.startsWith('/users')) {
        return {
          data: [
            {
              id: 'USR-5BAB1973B1',
              username: 'zahid',
              email: 'mdzahidulla14@gmail.com',
              full_name: 'Mohamed Zahidulla',
              role: 'authorized_editor',
              is_active: true,
              created_at: '2026-11-29T02:59:19Z',
              last_login_at: null,
            },
          ],
        } as any;
      }
      if (url.startsWith('/admin/audit-logs')) {
        return {
          data: [
            {
              audit_id: 'AUD-1',
              username: 'zahid',
              user_role: 'authorized_editor',
              operation: 'edit_record',
              dataset: 'water_quality',
              record_id: '10',
              timestamp: '2026-12-16T12:00:00Z',
              version_before: 1,
              version_after: 2,
              result: 'success',
            },
          ],
        } as any;
      }
      if (url.startsWith('/admin/backups')) {
        return {
          data: [
            {
              version_id: 'VER-1',
              dataset_key: 'water_quality',
              version_number: 1,
              file_name: 'wq.xlsx',
              row_count: 2342,
              column_count: 60,
              created_by: 'system',
              created_at: '2026-12-16T12:00:00Z',
              notes: 'Initial baseline',
            },
          ],
        } as any;
      }
      if (url === '/data/status') {
        return {
          data: {
            datasets: [
              { dataset_key: 'water_quality', version: 1 },
              { dataset_key: 'purification_knowledge', version: 1 },
            ],
          },
        } as any;
      }
      if (url === '/water-quality/districts') return { data: [] } as any;
      return { data: {} } as any;
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText('Mohamed Zahidulla')).toBeInTheDocument();
      expect(screen.getByText('Authorized Editor')).toBeInTheDocument();
    });

    // Authorized Editor nav tabs are visible and Sync Monitor is completely removed
    const usersBtn = screen.getByRole('button', { name: /^Users$/i });
    const auditBtn = screen.getByRole('button', { name: /Audit & Backups/i });
    expect(usersBtn).toBeInTheDocument();
    expect(auditBtn).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Sync Monitor/i })).not.toBeInTheDocument();

    // 1. Users tab -> read-only (no Create User form, no Deactivate button, no role change dropdown)
    fireEvent.click(usersBtn);
    await waitFor(() => expect(screen.getByText(/Registered Users \(1\)/i)).toBeInTheDocument());
    expect(screen.getByText(/Read-Only View \(Authorized Editor\)/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Create User/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Deactivate/i })).not.toBeInTheDocument();

    // 2. Audit & Backups tab -> read-only (no Backup buttons, no Restore button)
    fireEvent.click(auditBtn);
    await waitFor(() => expect(screen.getByText(/Dataset Backups & Restoration \(1\)/i)).toBeInTheDocument());
    expect(screen.getByText(/VER-1/i)).toBeInTheDocument();
    expect(screen.getByText(/Audit Logs \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText(/edit_record/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Backup Water Quality/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Restore/i })).not.toBeInTheDocument();

    getSpy.mockRestore();
  });

  it('displays Authorized Editor label in Users role dropdown for administrators', async () => {
    expect(formatRoleLabel('authorized_editor')).toBe('Authorized Editor');
    const getSpy = vi.spyOn(authAxios, 'get').mockImplementation(async (url: string) => {
      if (url === '/auth/me') {
        return {
          data: {
            user: {
              id: 'USR-A912EDEA1D',
              username: 'manojkp',
              email: 'manojkp.17.18@gmail.com',
              full_name: 'Manoj K P',
              role: 'administrator',
              is_active: true,
              created_at: '2026-12-16T19:47:49Z',
              last_login_at: null,
            },
          },
        } as any;
      }
      if (url.startsWith('/users')) {
        return {
          data: [
            {
              id: 'USR-5BAB1973B1',
              username: 'zahid',
              email: 'mdzahidulla14@gmail.com',
              full_name: 'Mohamed Zahidulla',
              role: 'authorized_editor',
              is_active: true,
              created_at: '2026-11-29T02:59:19Z',
              last_login_at: null,
            },
          ],
        } as any;
      }
      return { data: {} } as any;
    });

    render(
      <AuthProvider>
        <UserManagementPage />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Mohamed Zahidulla')).toBeInTheDocument();
      expect(screen.getByText('mdzahidulla14@gmail.com')).toBeInTheDocument();
    });
    const roleOptions = screen.getAllByRole('option', { name: 'Authorized Editor' });
    expect(roleOptions.length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByRole('option', { name: 'authorized_editor' })).not.toBeInTheDocument();
    getSpy.mockRestore();
  });

  it('shows Administrator role, Create User Account section, and full admin controls across Users and Audit & Backups without Sync Monitor', async () => {
    const getSpy = vi.spyOn(authAxios, 'get').mockImplementation(async (url: string) => {
      if (url === '/auth/me') {
        return {
          data: {
            user: {
              id: 'USR-5BAB1973B1',
              username: 'zahid',
              email: 'mdzahidulla14@gmail.com',
              full_name: 'Mohamed Zahidulla',
              role: 'administrator',
              is_active: true,
              created_at: '2026-11-29T02:59:19Z',
              last_login_at: null,
            },
          },
        } as any;
      }
      if (url.startsWith('/users')) {
        return {
          data: [
            {
              id: 'USR-5BAB1973B1',
              username: 'zahid',
              email: 'mdzahidulla14@gmail.com',
              full_name: 'Mohamed Zahidulla',
              role: 'administrator',
              is_active: true,
              created_at: '2026-11-29T02:59:19Z',
              last_login_at: null,
            },
            {
              id: 'USR-A912EDEA1D',
              username: 'manojkp',
              email: 'manojkp.17.18@gmail.com',
              full_name: 'Manoj K P',
              role: 'administrator',
              is_active: true,
              created_at: '2026-12-16T19:47:49Z',
              last_login_at: null,
            },
          ],
        } as any;
      }
      if (url.startsWith('/admin/audit-logs')) {
        return {
          data: [
            {
              audit_id: 'AUD-1',
              username: 'zahid',
              user_role: 'administrator',
              operation: 'update_user_role_cli',
              dataset: 'system',
              record_id: 'USR-5BAB1973B1',
              timestamp: '2026-12-16T20:20:00Z',
              version_before: null,
              version_after: null,
              result: 'success',
            },
          ],
        } as any;
      }
      if (url.startsWith('/admin/backups')) {
        return {
          data: [
            {
              version_id: 'VER-1',
              dataset_key: 'water_quality',
              version_number: 1,
              file_name: 'wq.xlsx',
              row_count: 2342,
              column_count: 60,
              created_by: 'system',
              created_at: '2026-12-16T12:00:00Z',
              notes: 'Initial baseline',
            },
          ],
        } as any;
      }
      if (url === '/data/status') {
        return {
          data: {
            datasets: [
              { dataset_key: 'water_quality', version: 1 },
              { dataset_key: 'purification_knowledge', version: 1 },
            ],
          },
        } as any;
      }
      if (url === '/water-quality/districts') return { data: [] } as any;
      return { data: {} } as any;
    });

    const postSpy = vi.spyOn(authAxios, 'post').mockResolvedValue({
      data: {
        id: 'USR-NEW1',
        username: 'neweditor',
        email: 'neweditor@example.com',
        full_name: 'New Editor',
        role: 'authorized_editor',
        is_active: true,
        created_at: '2026-12-16T20:25:00Z',
        last_login_at: null,
      },
    } as any);

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText('Mohamed Zahidulla')).toBeInTheDocument();
      expect(screen.getByText('Administrator')).toBeInTheDocument();
    });
    expect(screen.queryByRole('button', { name: /Sync Monitor/i })).not.toBeInTheDocument();

    // 1. Users page shows Create User Account section and Administrator/Authorized Editor role choices
    fireEvent.click(screen.getByRole('button', { name: /^Users$/i }));
    await waitFor(() => expect(screen.getByText(/Create User Account/i)).toBeInTheDocument());
    expect(screen.getByPlaceholderText('Username')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Create User/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Deactivate/i })).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('Username'), { target: { value: 'neweditor' } });
    fireEvent.change(screen.getByPlaceholderText('Email'), { target: { value: 'neweditor@example.com' } });
    fireEvent.change(screen.getByPlaceholderText('Full Name'), { target: { value: 'New Editor' } });
    fireEvent.change(screen.getByPlaceholderText('Password (min 8 chars)'), { target: { value: 'StrongPass123!' } });
    fireEvent.click(screen.getByRole('button', { name: /Create User/i }));

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith('/users', {
        username: 'neweditor',
        email: 'neweditor@example.com',
        full_name: 'New Editor',
        role: 'authorized_editor',
        password: 'StrongPass123!',
      });
    });

    // 2. Audit & Backups page shows Administrator Backup and Restore controls
    fireEvent.click(screen.getByRole('button', { name: /Audit & Backups/i }));
    await waitFor(() => expect(screen.getByRole('button', { name: /Backup Water Quality/i })).toBeInTheDocument());
    expect(screen.getByRole('button', { name: /Backup Purification/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Restore/i })).toBeInTheDocument();

    postSpy.mockRestore();
    getSpy.mockRestore();
  });

  it('grants dataset editing and administration permissions to any authenticated administrator account by role', async () => {
    const getSpy = vi.spyOn(authAxios, 'get').mockImplementation(async (url: string) => {
      if (url === '/auth/me') {
        return {
          data: {
            user: {
              id: 'USR-A912EDEA1D',
              username: 'manojkp',
              email: 'manojkp.17.18@gmail.com',
              full_name: 'Manoj K P',
              role: 'administrator',
              is_active: true,
              created_at: '2026-12-16T19:47:49Z',
              last_login_at: null,
            },
          },
        } as any;
      }
      if (url.startsWith('/water-quality/records')) {
        return {
          data: {
            pagination: { page: 1, page_size: 1, total_items: 1, total_pages: 1 },
            columns: ['Station', 'District', 'Potential of Hydrogen (pH)'],
            items: [
              {
                row_index: 0,
                raw_values: { Station: 'Sankey Tank', District: 'Bangalore Urban', 'Potential of Hydrogen (pH)': 7.5 },
              },
            ],
          },
        } as any;
      }
      if (url.startsWith('/purification/records')) {
        return {
          data: {
            pagination: { page: 1, page_size: 1, total_items: 1, total_pages: 1 },
            columns: ['Parameter', 'Purification_Methods'],
            items: [{ row_index: 0, raw_values: { Parameter: 'pH', Purification_Methods: 'Neutralization' } }],
          },
        } as any;
      }
      if (url === '/water-quality/summary') return { data: { total_rows: 2342, total_columns: 60, dataset_version: 1 } } as any;
      if (url === '/purification/summary') return { data: { total_records: 90, total_columns: 35 } } as any;
      if (url === '/data/status') {
        return {
          data: {
            datasets: [
              { dataset_key: 'water_quality', version: 1, row_count: 2342, column_count: 60 },
              { dataset_key: 'purification_knowledge', version: 1, row_count: 90, column_count: 35 },
            ],
          },
        } as any;
      }
      if (url === '/water-quality/districts' || url.startsWith('/data-management/audit-history')) {
        return { data: [] } as any;
      }
      return { data: {} } as any;
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText('Manoj K P')).toBeInTheDocument();
      expect(screen.getByText('Administrator')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /^Datasets$/i }));
    await waitFor(() => {
      expect(screen.getByText('Administrator Spreadsheet Access')).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /Import XLSX/i })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /^Delete$/i }).length).toBeGreaterThan(0);

    getSpy.mockRestore();
  });
});
