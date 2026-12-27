import { describe, expect, it, vi } from 'vitest';
import { API_BASE_URL, buildApiUrl } from '../config/apiBase';
import { onRequest } from '../../functions/api/[[path]]';

describe('deployment API config and Cloudflare Pages proxy', () => {
  it('defaults API_BASE_URL to /api and builds normalized paths', () => {
    expect(API_BASE_URL).toBe('/api');
    expect(buildApiUrl('/health')).toBe('/api/health');
    expect(buildApiUrl('data/events')).toBe('/api/data/events');
  });

  it('returns 503 JSON when BACKEND_ORIGIN is missing', async () => {
    const req = new Request('https://aquasense.pages.dev/api/health');
    const res = await onRequest({ request: req, env: {}, params: { path: 'health' } });
    expect(res.status).toBe(503);
    const body = await res.json();
    expect(body.error).toBe('proxy_not_configured');
  });

  it('forwards same-origin /api requests, CSRF/auth headers, and preserves Set-Cookie', async () => {
    const origFetch = globalThis.fetch;
    const mockFetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const headers = new Headers(init?.headers);
      expect(String(input)).toBe('https://backend.example.com/api/auth/login?x=1');
      expect(headers.get('x-csrf-token')).toBe('csrf-123');
      expect(headers.get('x-forwarded-for')).toBe('203.0.113.7');
      expect(headers.get('host')).toBeNull();
      const out = new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
      out.headers.append('Set-Cookie', 'aquasense_access=a; HttpOnly; Secure; SameSite=Lax; Path=/');
      out.headers.append('Set-Cookie', 'aquasense_csrf=c; Secure; SameSite=Lax; Path=/');
      out.headers.set('Content-Encoding', 'gzip');
      out.headers.set('Content-Length', '12');
      return out;
    });
    globalThis.fetch = mockFetch as unknown as typeof fetch;

    try {
      const req = new Request('https://aquasense.pages.dev/api/auth/login?x=1', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRF-Token': 'csrf-123',
          'CF-Connecting-IP': '203.0.113.7',
        },
        body: JSON.stringify({ username: 'admin' }),
      });
      const res = await onRequest({
        request: req,
        env: { BACKEND_ORIGIN: 'https://backend.example.com/' },
        params: { path: ['auth', 'login'] },
      });
      expect(res.status).toBe(200);
      expect(res.headers.get('content-encoding')).toBeNull();
      expect(res.headers.get('content-length')).toBeNull();
      expect(mockFetch).toHaveBeenCalledTimes(1);
    } finally {
      globalThis.fetch = origFetch;
    }
  });
});
