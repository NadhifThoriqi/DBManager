import { getApiBaseUrl } from '../config.js';

export class ApiError extends Error {
  constructor(message, status = 0, detail = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

function extractMessage(data, status, statusText) {
  if (data && typeof data === 'object') {
    // Format standar ApiResponse: { status: "error", message: "...", data: null }
    if (typeof data.message === 'string' && data.message) return data.message;

    // Fallback format bawaan FastAPI: { detail: ... }
    if ('detail' in data) {
      const { detail } = data;
      if (typeof detail === 'string') return detail;
      if (Array.isArray(detail)) {
        return detail
          .map((d) => {
            const field = Array.isArray(d.loc) ? d.loc.slice(1).join('.') : '';
            return field ? `${field}: ${d.msg}` : d.msg;
          })
          .join(' · ');
      }
    }
  }
  if (typeof data === 'string' && data) return data;
  return `HTTP ${status} ${statusText || ''}`.trim();
}

export async function request(path, opts = {}) {
  const { method = 'GET', body, params } = opts;

  let url = `${getApiBaseUrl()}${path}`;
  if (params && Object.keys(params).length) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v);
    });
    const qsStr = qs.toString();
    if (qsStr) url += `?${qsStr}`;
  }

  let res;
  try {
    res = await fetch(url, {
      method,
      credentials: 'include',
      headers: body !== undefined ? { 'Content-Type': 'application/json' } : {},
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(
      `Tidak dapat terhubung ke server API di ${getApiBaseUrl()}. Pastikan backend berjalan.`,
      0
    );
  }

  const contentType = res.headers.get('content-type') || '';
  const data = contentType.includes('application/json')
    ? await res.json().catch(() => null)
    : (await res.text().catch(() => '')) || null;

  if (!res.ok) {
    if (res.status === 401 && !path.endsWith('/auth/signin')) {
      window.dispatchEvent(new Event('dbmanager:unauthorized'));
    }
    throw new ApiError(extractMessage(data, res.status, res.statusText), res.status, data);
  }

  return data;
}

export const get = (path, params) => request(path, { method: 'GET', params });
export const post = (path, body, params) => request(path, { method: 'POST', body, params });
export const put = (path, body, params) => request(path, { method: 'PUT', body, params });
export const del = (path, body, params) => request(path, { method: 'DELETE', body, params });