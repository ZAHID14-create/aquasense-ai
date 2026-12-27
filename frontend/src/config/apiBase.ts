/**
 * Centralized API base URL helper.
 *
 * Defaults to '/api' so local Vite dev proxy and Cloudflare Pages same-origin
 * Function proxy (/api/*) both work with zero hardcoded backend URLs.
 */
const rawBase = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '';
const trimmed = rawBase.trim().replace(/\/+$/, '');

export const API_BASE_URL: string = trimmed || '/api';

export function buildApiUrl(path: string): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}
