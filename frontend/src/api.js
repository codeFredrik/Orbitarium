import { API_BASE } from './config.js';
import { parseSSEResponse } from './lib/sse.js';

export class RateLimitError extends Error {
  constructor(retryAfter = 60, message = 'Rate limit reached') {
    super(message);
    this.name = 'RateLimitError';
    this.status = 429;
    this.retryAfter = retryAfter;
  }
}

export class ApiError extends Error {
  constructor(status, detail = 'Request failed') {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

function sanitizeBase(raw) {
  const trimmed = String(raw || '').trim().replace(/\/+$/, '');
  if (!trimmed) return '';
  if (/^https?:\/\//i.test(trimmed) || trimmed.startsWith('/')) {
    return trimmed;
  }
  return '';
}

export function resolveApiBase() {
  if (typeof window !== 'undefined') {
    const param = new URLSearchParams(window.location.search).get('api');
    const cleaned = sanitizeBase(param);
    if (cleaned) return cleaned;
  }
  return sanitizeBase(API_BASE);
}

export function isExplicitApi() {
  if (typeof window !== 'undefined') {
    const param = new URLSearchParams(window.location.search).get('api');
    if (sanitizeBase(param)) return true;
  }
  return Boolean(sanitizeBase(API_BASE));
}

export async function checkHealth(apiBase = resolveApiBase(), timeoutMs = 2500) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${apiBase}/healthz`, {
      method: 'GET',
      cache: 'no-store',
      signal: controller.signal,
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) {
      return { ok: false, status: response.status, data: null };
    }

    const contentType = response.headers.get('content-type') || '';
    if (!contentType.includes('application/json')) {
      return { ok: false, status: response.status, data: null };
    }

    const data = await response.json();
    const healthy = data?.status === 'healthy' || data?.status === 'ok';
    return { ok: Boolean(healthy), status: response.status, data };
  } catch {
    return { ok: false, status: 0, data: null };
  } finally {
    window.clearTimeout(timer);
  }
}

function parseRetryAfter(headerValue) {
  if (!headerValue) return 60;
  const seconds = Number(headerValue);
  if (Number.isFinite(seconds) && seconds > 0) return Math.ceil(seconds);
  const targetMs = Date.parse(headerValue);
  if (Number.isFinite(targetMs)) {
    return Math.max(1, Math.ceil((targetMs - Date.now()) / 1000));
  }
  return 60;
}

export async function postChat(
  { apiBase = resolveApiBase(), message, history = [], filters = {}, signal },
  onEvent,
) {
  const response = await fetch(`${apiBase}/api/chat`, {
    method: 'POST',
    signal,
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify({
      message,
      history: (history || []).slice(-6),
      filters: filters || {},
    }),
  });

  if (response.status === 429) {
    const retryAfter = parseRetryAfter(response.headers.get('Retry-After'));
    let detail = 'The observatory instruments are briefly saturated.';
    try {
      const payload = await response.json();
      if (payload?.detail) detail = String(payload.detail);
      else if (payload?.error) detail = String(payload.error);
    } catch {
      // Preserve default 429 copy if body is not JSON.
    }
    throw new RateLimitError(retryAfter, detail);
  }

  if (!response.ok) {
    let detail = `Archive returned status ${response.status}`;
    try {
      const text = await response.text();
      if (text) {
        try {
          const parsed = JSON.parse(text);
          detail = String(parsed?.detail || parsed?.error || detail);
        } catch {
          detail = text.slice(0, 200);
        }
      }
    } catch {
      // Ignore secondary body read error.
    }
    throw new ApiError(response.status, detail);
  }

  await parseSSEResponse(response, onEvent, signal);
}

let demoIndexPromise = null;
const recordingCache = new Map();

export function loadDemoIndex() {
  if (!demoIndexPromise) {
    demoIndexPromise = fetch(`${import.meta.env.BASE_URL}demo/index.json`).then((res) => {
      if (!res.ok) throw new Error(`demo/index.json returned ${res.status}`);
      return res.json();
    });
  }
  return demoIndexPromise;
}

export function loadRecording(id) {
  const cleanId = String(id || '').trim();
  if (!/^[a-z0-9_-]+$/i.test(cleanId)) {
    return Promise.reject(new Error(`Invalid recording id: ${cleanId}`));
  }
  if (!recordingCache.has(cleanId)) {
    const req = fetch(`${import.meta.env.BASE_URL}demo/${cleanId}.json`).then((res) => {
      if (!res.ok) throw new Error(`demo/${cleanId}.json returned ${res.status}`);
      return res.json();
    });
    recordingCache.set(cleanId, req);
  }
  return recordingCache.get(cleanId);
}
