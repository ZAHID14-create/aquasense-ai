/**
 * Cloudflare Pages Function — Same-Origin /api/* Reverse Proxy to FastAPI Backend.
 *
 * Keeps authentication cookies (HttpOnly, SameSite=Lax, Secure) and CSRF protection
 * strictly same-origin on *.pages.dev without cross-origin third-party cookie blocking.
 *
 * Required Cloudflare Pages environment variable (Settings -> Environment Variables):
 *   BACKEND_ORIGIN = https://<your-render-service>.onrender.com  (no trailing slash)
 */

interface Env {
  BACKEND_ORIGIN?: string;
}

interface PagesFunctionContext {
  request: Request;
  env: Env;
  params: { path?: string | string[] };
}

const HOP_BY_HOP_HEADERS = new Set([
  'connection',
  'keep-alive',
  'proxy-authenticate',
  'proxy-authorization',
  'te',
  'trailer',
  'transfer-encoding',
  'upgrade',
  'host',
]);

export const onRequest = async (context: PagesFunctionContext): Promise<Response> => {
  const backendOrigin = (context.env.BACKEND_ORIGIN ?? '').trim().replace(/\/+$/, '');
  if (!backendOrigin || (!backendOrigin.startsWith('https://') && !backendOrigin.startsWith('http://'))) {
    return new Response(
      JSON.stringify({
        error: 'proxy_not_configured',
        detail: 'BACKEND_ORIGIN environment variable is not configured on Cloudflare Pages.',
      }),
      {
        status: 503,
        headers: { 'Content-Type': 'application/json' },
      }
    );
  }

  const incomingUrl = new URL(context.request.url);
  const rawPath = context.params.path;
  const subPath = Array.isArray(rawPath) ? rawPath.join('/') : rawPath ?? '';
  const targetUrl = `${backendOrigin}/api/${subPath}${incomingUrl.search}`;

  const forwardHeaders = new Headers();
  context.request.headers.forEach((value, key) => {
    if (!HOP_BY_HOP_HEADERS.has(key.toLowerCase())) {
      forwardHeaders.set(key, value);
    }
  });

  const clientIp = context.request.headers.get('cf-connecting-ip');
  if (clientIp && !forwardHeaders.has('x-forwarded-for')) {
    forwardHeaders.set('x-forwarded-for', clientIp);
  }
  forwardHeaders.set('x-forwarded-host', incomingUrl.host);
  forwardHeaders.set('x-forwarded-proto', incomingUrl.protocol.replace(':', ''));

  const method = context.request.method.toUpperCase();
  const hasBody = method !== 'GET' && method !== 'HEAD';

  let upstreamResponse: Response;
  try {
    upstreamResponse = await fetch(targetUrl, {
      method,
      headers: forwardHeaders,
      body: hasBody ? context.request.body : undefined,
      redirect: 'manual',
    });
  } catch {
    return new Response(
      JSON.stringify({
        error: 'upstream_unavailable',
        detail: 'Backend service is temporarily unavailable or waking from sleep. Please retry shortly.',
      }),
      {
        status: 502,
        headers: { 'Content-Type': 'application/json' },
      }
    );
  }

  const responseHeaders = new Headers();
  upstreamResponse.headers.forEach((value, key) => {
    const lower = key.toLowerCase();
    // Workers fetch() may transparently decompress gzip/br bodies, invalidating original encoding/length headers.
    if (
      !HOP_BY_HOP_HEADERS.has(lower) &&
      lower !== 'set-cookie' &&
      lower !== 'content-encoding' &&
      lower !== 'content-length'
    ) {
      responseHeaders.set(key, value);
    }
  });

  // Preserve multiple Set-Cookie headers intact (access, refresh, csrf)
  const anyHeaders = upstreamResponse.headers as Headers & { getSetCookie?: () => string[] };
  if (typeof anyHeaders.getSetCookie === 'function') {
    for (const cookie of anyHeaders.getSetCookie()) {
      responseHeaders.append('Set-Cookie', cookie);
    }
  } else {
    const single = upstreamResponse.headers.get('set-cookie');
    if (single) {
      responseHeaders.append('Set-Cookie', single);
    }
  }

  return new Response(upstreamResponse.body, {
    status: upstreamResponse.status,
    statusText: upstreamResponse.statusText,
    headers: responseHeaders,
  });
};
