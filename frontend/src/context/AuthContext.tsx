import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import axios from 'axios';
import { API_BASE_URL, buildApiUrl } from '../config/apiBase';

export type UserRole = 'public_user' | 'authorized_editor' | 'administrator';

export const ROLE_LABELS: Record<UserRole, string> = {
  public_user: 'Public User',
  authorized_editor: 'Authorized Editor',
  administrator: 'Administrator',
};

export function formatRoleLabel(role?: string | null): string {
  if (!role) return '';
  return ROLE_LABELS[role as UserRole] ?? role;
}

export interface AuthUser {
  id: string;
  username: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  isAdmin: boolean;
  isEditorOrAdmin: boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function getCsrfTokenFromCookie(): string {
  if (typeof document === 'undefined') return '';
  const match = document.cookie.match(/(?:^|;\s*)aquasense_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : '';
}

export const authAxios = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 30000,
});

let inMemoryAccessToken: string | null = null;
let inMemoryCsrfToken: string | null = null;
let activeRefreshPromise: Promise<boolean> | null = null;
let onSessionUserChange: ((user: AuthUser | null) => void) | null = null;

export function clearAuthMemoryState(): void {
  inMemoryAccessToken = null;
  inMemoryCsrfToken = null;
}

authAxios.interceptors.request.use((config) => {
  config.headers = config.headers ?? {};
  if (inMemoryAccessToken && !config.headers['Authorization']) {
    config.headers['Authorization'] = `Bearer ${inMemoryAccessToken}`;
  }
  const method = (config.method || 'get').toUpperCase();
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = getCsrfTokenFromCookie() || inMemoryCsrfToken;
    if (csrf) {
      config.headers['X-CSRF-Token'] = csrf;
    }
  }
  return config;
});

async function attemptSessionRefresh(): Promise<boolean> {
  if (!activeRefreshPromise) {
    activeRefreshPromise = (async () => {
      try {
        const { data } = await axios.post<{
          user: AuthUser;
          access_token?: string;
          csrf_token?: string;
        }>(buildApiUrl('/auth/refresh'), undefined, { withCredentials: true });
        inMemoryAccessToken = data.access_token ?? null;
        inMemoryCsrfToken = data.csrf_token ?? null;
        onSessionUserChange?.(data.user ?? null);
        return Boolean(data.user);
      } catch {
        clearAuthMemoryState();
        onSessionUserChange?.(null);
        return false;
      } finally {
        activeRefreshPromise = null;
      }
    })();
  }
  return activeRefreshPromise;
}

authAxios.interceptors.response.use(
  (response) => response,
  async (error) => {
    const status = error?.response?.status;
    const originalConfig = error?.config as
      | (typeof error.config & { _authRetried?: boolean })
      | undefined;
    const reqUrl = String(originalConfig?.url || '');
    const isAuthEndpoint =
      reqUrl.includes('/auth/login') ||
      reqUrl.includes('/auth/refresh') ||
      reqUrl.includes('/auth/logout');

    if (status === 401 && originalConfig && !originalConfig._authRetried && !isAuthEndpoint) {
      originalConfig._authRetried = true;
      const refreshed = await attemptSessionRefresh();
      if (refreshed) {
        originalConfig.headers = originalConfig.headers ?? {};
        if (inMemoryAccessToken) {
          originalConfig.headers['Authorization'] = `Bearer ${inMemoryAccessToken}`;
        } else {
          delete originalConfig.headers['Authorization'];
        }
        const csrf = getCsrfTokenFromCookie() || inMemoryCsrfToken;
        if (csrf) {
          originalConfig.headers['X-CSRF-Token'] = csrf;
        }
        return authAxios.request(originalConfig);
      }
    }
    return Promise.reject(error);
  }
);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    onSessionUserChange = setUser;
    return () => {
      if (onSessionUserChange === setUser) {
        onSessionUserChange = null;
      }
    };
  }, []);

  const fetchMe = useCallback(async () => {
    try {
      const { data } = await authAxios.get<{ user: AuthUser }>('/auth/me');
      setUser(data.user);
    } catch {
      clearAuthMemoryState();
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchMe();
  }, [fetchMe]);

  const login = async (username: string, password: string) => {
    const { data } = await authAxios.post<{
      user: AuthUser;
      access_token?: string;
      csrf_token?: string;
    }>('/auth/login', { username, password });
    inMemoryAccessToken = data.access_token ?? null;
    inMemoryCsrfToken = data.csrf_token ?? null;
    setUser(data.user);
  };

  const logout = async () => {
    try {
      await authAxios.post('/auth/logout');
    } finally {
      clearAuthMemoryState();
      setUser(null);
    }
  };

  const normalizedRole = user?.role?.trim().toLowerCase();
  const isAdmin = normalizedRole === 'administrator';
  const isEditorOrAdmin =
    normalizedRole === 'administrator' || normalizedRole === 'authorized_editor';

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, isAdmin, isEditorOrAdmin }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}

export function useOptionalAuth(): AuthContextValue | null {
  return useContext(AuthContext) ?? null;
}
