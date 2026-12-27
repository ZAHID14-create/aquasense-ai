import React, { useCallback, useEffect, useState } from 'react';
import { ShieldAlert, UserCheck, UserPlus, UserX, Users } from 'lucide-react';
import { authAxios, AuthUser, formatRoleLabel, UserRole, useAuth } from '../context/AuthContext';

export const UserManagementPage: React.FC = () => {
  const { isAdmin, isEditorOrAdmin, user: currentUser } = useAuth();
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [error, setError] = useState<string | null>(null);

  const [newUsername, setNewUsername] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [newFullName, setNewFullName] = useState('');
  const [newRole, setNewRole] = useState<UserRole>('authorized_editor');
  const [newPassword, setNewPassword] = useState('');

  const loadUsers = useCallback(async () => {
    try {
      const { data } = await authAxios.get<AuthUser[]>('/users', {
        params: { role: roleFilter || undefined, search: search || undefined },
      });
      setUsers(data);
    } catch {
      setError('Failed to load user accounts.');
    }
  }, [roleFilter, search]);

  useEffect(() => {
    if (isEditorOrAdmin) loadUsers();
  }, [isEditorOrAdmin, loadUsers]);

  if (!isEditorOrAdmin) {
    return (
      <div className="mx-auto mt-8 max-w-lg rounded-xl border border-red-200 bg-red-50 p-6 text-center text-red-800">
        <ShieldAlert className="mx-auto mb-2 h-8 w-8 text-red-600" />
        <h2 className="text-base font-bold">Access Denied</h2>
        <p className="mt-1 text-xs">Authorized Editor or Administrator sign-in is required to view User Management.</p>
      </div>
    );
  }

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await authAxios.post('/users', {
        username: newUsername,
        email: newEmail,
        full_name: newFullName,
        role: newRole,
        password: newPassword,
      });
      setNewUsername('');
      setNewEmail('');
      setNewFullName('');
      setNewPassword('');
      loadUsers();
    } catch {
      setError('Could not create user (check uniqueness and password length >= 8).');
    }
  };

  const handleToggleActive = async (u: AuthUser) => {
    const action = u.is_active ? 'deactivate' : 'activate';
    if (!window.confirm(`Are you sure you want to ${action} user '${u.username}'?`)) return;
    await authAxios.post(`/users/${u.id}/${action}`);
    loadUsers();
  };

  const handleRoleChange = async (u: AuthUser, role: UserRole) => {
    if (!window.confirm(`Change role for '${u.username}' to '${role}'?`)) return;
    await authAxios.patch(`/users/${u.id}`, { role });
    loadUsers();
  };

  return (
    <div className="space-y-6">
      {!isAdmin && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs text-blue-900">
          <strong>Read-Only View (Authorized Editor):</strong> You can view registered user accounts and their roles. Creating, modifying, or deactivating user accounts requires Administrator permissions.
        </div>
      )}
      {isAdmin && (
      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="mb-3 flex items-center gap-2 text-lg font-bold text-slate-900">
          <UserPlus className="h-5 w-5 text-blue-600" />
          Create User Account
        </h2>
        {error && <div className="mb-3 rounded bg-red-50 p-2 text-xs text-red-700">{error}</div>}
        <form onSubmit={handleCreate} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <input
            type="text"
            required
            placeholder="Username"
            value={newUsername}
            onChange={(e) => setNewUsername(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <input
            type="email"
            required
            placeholder="Email"
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <input
            type="text"
            required
            placeholder="Full Name"
            value={newFullName}
            onChange={(e) => setNewFullName(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <select
            value={newRole}
            onChange={(e) => setNewRole(e.target.value as UserRole)}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="public_user">Public User</option>
            <option value="authorized_editor">Authorized Editor</option>
            <option value="administrator">Administrator</option>
          </select>
          <input
            type="password"
            required
            minLength={8}
            placeholder="Password (min 8 chars)"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
          >
            Create User
          </button>
        </form>
      </section>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
            <Users className="h-4 w-4 text-blue-600" />
            Registered Users ({users.length})
          </h3>
          <div className="flex gap-2">
            <input
              type="text"
              placeholder="Search users..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs"
            />
            <select
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
              className="rounded-lg border border-slate-300 px-2 py-1 text-xs"
            >
              <option value="">All Roles</option>
              <option value="administrator">Administrator</option>
              <option value="authorized_editor">Authorized Editor</option>
              <option value="public_user">Public User</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2">Username</th>
                <th className="px-3 py-2">Full Name</th>
                <th className="px-3 py-2">Email</th>
                <th className="px-3 py-2">Role</th>
                <th className="px-3 py-2">Status</th>
                {isAdmin && <th className="px-3 py-2">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-3 py-2 font-medium text-slate-900">{u.username}</td>
                  <td className="px-3 py-2">{u.full_name}</td>
                  <td className="px-3 py-2 text-slate-500">{u.email}</td>
                  <td className="px-3 py-2">
                    {isAdmin ? (
                      <select
                        value={u.role}
                        disabled={u.id === currentUser?.id}
                        onChange={(e) => handleRoleChange(u, e.target.value as UserRole)}
                        className="rounded border border-slate-300 px-1.5 py-0.5 text-xs"
                      >
                        <option value="public_user">Public User</option>
                        <option value="authorized_editor">Authorized Editor</option>
                        <option value="administrator">Administrator</option>
                      </select>
                    ) : (
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-800">
                        {formatRoleLabel(u.role)}
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <span className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${u.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                      {u.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  {isAdmin && (
                    <td className="px-3 py-2">
                      {u.id !== currentUser?.id && (
                        <button
                          type="button"
                          onClick={() => handleToggleActive(u)}
                          className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-1 text-[11px] hover:bg-slate-200"
                        >
                          {u.is_active ? <UserX className="h-3 w-3" /> : <UserCheck className="h-3 w-3" />}
                          {u.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
