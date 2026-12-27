import React, { useCallback, useEffect, useState } from 'react';
import { ArchiveRestore, History, PlusCircle, ShieldAlert } from 'lucide-react';
import { authAxios, useAuth } from '../context/AuthContext';

interface AuditEntry {
  audit_id: string;
  username: string | null;
  user_role: string | null;
  operation: string;
  dataset: string | null;
  record_id: string | null;
  timestamp: string;
  version_before: number | null;
  version_after: number | null;
  result: string;
}

interface BackupEntry {
  version_id: string;
  dataset_key: string;
  version_number: number;
  file_name: string;
  row_count: number;
  column_count: number;
  created_by: string;
  created_at: string;
  notes: string;
}

export const AdminAuditBackupsPage: React.FC = () => {
  const { isAdmin, isEditorOrAdmin } = useAuth();
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [backups, setBackups] = useState<BackupEntry[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    const [lRes, bRes] = await Promise.all([
      authAxios.get<AuditEntry[]>('/admin/audit-logs?limit=100'),
      authAxios.get<BackupEntry[]>('/admin/backups'),
    ]);
    setLogs(lRes.data);
    setBackups(bRes.data);
  }, []);

  useEffect(() => {
    if (isEditorOrAdmin) loadAll().catch(() => {});
  }, [isEditorOrAdmin, loadAll]);

  if (!isEditorOrAdmin) {
    return (
      <div className="mx-auto mt-8 max-w-lg rounded-xl border border-red-200 bg-red-50 p-6 text-center text-red-800">
        <ShieldAlert className="mx-auto mb-2 h-8 w-8 text-red-600" />
        <h2 className="text-base font-bold">Access Denied</h2>
        <p className="mt-1 text-xs">Authorized Editor or Administrator sign-in is required to view Audit Logs and Backups.</p>
      </div>
    );
  }

  const handleManualBackup = async (dataset_key: 'water_quality' | 'purification_knowledge') => {
    await authAxios.post('/admin/backups', { dataset_key, notes: 'Manual administrator snapshot' });
    setMsg(`Created manual backup for ${dataset_key}.`);
    loadAll();
  };

  const handleRestore = async (b: BackupEntry) => {
    if (!window.confirm(`Restore ${b.dataset_key} to ${b.version_id} (v${b.version_number})? Current state will be backed up first.`)) {
      return;
    }
    const { data } = await authAxios.post(`/admin/restore/${encodeURIComponent(b.version_id)}`);
    setMsg(`Restored ${data.dataset_key} to new version v${data.new_version}.`);
    loadAll();
  };

  return (
    <div className="space-y-6">
      {!isAdmin && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs text-blue-900">
          <strong>Read-Only View (Authorized Editor):</strong> You can view audit logs and backup history. Creating or restoring backups requires Administrator permissions.
        </div>
      )}
      {msg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
          {msg}
        </div>
      )}

      {/* Backups */}
      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
            <ArchiveRestore className="h-4 w-4 text-blue-600" />
            Dataset Backups &amp; Restoration ({backups.length})
          </h2>
          {isAdmin && (
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => handleManualBackup('water_quality')}
                className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
              >
                <PlusCircle className="h-3.5 w-3.5" />
                Backup Water Quality
              </button>
              <button
                type="button"
                onClick={() => handleManualBackup('purification_knowledge')}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                <PlusCircle className="h-3.5 w-3.5" />
                Backup Purification
              </button>
            </div>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2">Version ID</th>
                <th className="px-3 py-2">Dataset</th>
                <th className="px-3 py-2">Rows × Cols</th>
                <th className="px-3 py-2">Created By</th>
                <th className="px-3 py-2">Notes</th>
                {isAdmin && <th className="px-3 py-2">Action</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {backups.map((b) => (
                <tr key={b.version_id}>
                  <td className="px-3 py-2 font-mono">{b.version_id}</td>
                  <td className="px-3 py-2">{b.dataset_key}</td>
                  <td className="px-3 py-2">{b.row_count} × {b.column_count}</td>
                  <td className="px-3 py-2">{b.created_by}</td>
                  <td className="px-3 py-2 text-slate-500">{b.notes}</td>
                  {isAdmin && (
                    <td className="px-3 py-2">
                      <button
                        type="button"
                        onClick={() => handleRestore(b)}
                        className="rounded bg-amber-100 px-2 py-1 text-[11px] font-medium text-amber-900 hover:bg-amber-200"
                      >
                        Restore
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Audit Logs */}
      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h3 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900">
          <History className="h-4 w-4 text-blue-600" />
          Audit Logs ({logs.length})
        </h3>
        <div className="max-h-[360px] overflow-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
              <tr>
                <th className="px-2.5 py-2">Timestamp</th>
                <th className="px-2.5 py-2">User (Role)</th>
                <th className="px-2.5 py-2">Operation</th>
                <th className="px-2.5 py-2">Dataset / Record</th>
                <th className="px-2.5 py-2">Version</th>
                <th className="px-2.5 py-2">Result</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((l) => (
                <tr key={l.audit_id}>
                  <td className="px-2.5 py-1.5 font-mono text-[11px]">{new Date(l.timestamp).toLocaleString()}</td>
                  <td className="px-2.5 py-1.5">{l.username || '-'} ({l.user_role || '-'})</td>
                  <td className="px-2.5 py-1.5 font-medium">{l.operation}</td>
                  <td className="px-2.5 py-1.5">{l.dataset || '-'} / {l.record_id || '-'}</td>
                  <td className="px-2.5 py-1.5">{l.version_before ?? '-'} → {l.version_after ?? '-'}</td>
                  <td className="px-2.5 py-1.5">{l.result}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
