// HOT Recharge API client
// Supports same-origin web deployment and standalone Capacitor mobile builds.

const ENV_API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');
export const APP_IDENTIFIER = import.meta.env.VITE_APP_IDENTIFIER || 'HOT-123456789-1.0';

export const isStandaloneMobile =
  typeof window !== 'undefined' &&
  (window.location.protocol === 'capacitor:' ||
    window.location.protocol === 'file:' ||
    import.meta.env.MODE === 'mobile');

export function getApiBaseUrl() {
  if (ENV_API_BASE_URL) return ENV_API_BASE_URL;
  if (isStandaloneMobile && typeof localStorage !== 'undefined') {
    const custom = (localStorage.getItem('hot_api_base_url') || '').trim().replace(/\/+$/, '');
    if (/^https:\/\/[^/]+/i.test(custom) || /^http:\/\/(localhost|127\.0\.0\.1|10\.0\.2\.2)(:\d+)?$/i.test(custom)) {
      return custom;
    }
  }
  return '';
}

export function setCustomApiBaseUrl(url) {
  const clean = (url || '').trim().replace(/\/+$/, '');
  if (!clean) {
    localStorage.removeItem('hot_api_base_url');
    return '';
  }
  if (!/^https:\/\/[^/]+/i.test(clean) && !/^http:\/\/(localhost|127\.0\.0\.1|10\.0\.2\.2)(:\d+)?$/i.test(clean)) {
    throw new Error('Server URL must use https:// (or http://localhost / 10.0.2.2 for local testing).');
  }
  localStorage.setItem('hot_api_base_url', clean);
  return clean;
}

function redirectToLogin() {
  if (isStandaloneMobile) {
    window.dispatchEvent(new CustomEvent('hot:unauthorized'));
    if (window.location.hash !== undefined && window.location.hash.startsWith('#/')) {
      window.location.hash = '#/login';
    }
    return;
  }

  window.location.href = window.location.pathname.startsWith('/app')
    ? '/app/login'
    : '/login';
}

async function request(method, path, body) {
  const baseUrl = getApiBaseUrl();
  if (isStandaloneMobile && !baseUrl && !/^https?:\/\//i.test(path)) {
    const err = new Error('Backend server URL not configured. Set your deployed HTTPS server URL on Login or build with VITE_API_BASE_URL.');
    err.isOffline = true;
    throw err;
  }

  const url = /^https?:\/\//i.test(path)
    ? path
    : `${baseUrl}${path.startsWith('/') ? path : `/${path}`}`;

  const token = localStorage.getItem('hot_session_token');
  const headers = {
    ...(body ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  const opts = {
    method,
    credentials: 'include',
    headers,
    body: body ? JSON.stringify(body) : undefined,
  };

  let res;
  try {
    res = await fetch(url, opts);
  } catch {
    const err = new Error('Network unreachable. Saved offline / use USSD & SMS fallback.');
    err.isOffline = true;
    throw err;
  }

  const data = await res.json().catch(() => ({}));

  // Save session token if returned by login/register/change-password for mobile WebViews
  if (data?.token || data?.access_token) {
    localStorage.setItem('hot_session_token', data.token || data.access_token);
  }

  if (res.status === 401) {
    localStorage.removeItem('hot_session_token');

    const isPinCheck =
      path.includes('/verify-pin') ||
      path.includes('/set-pin') ||
      path.includes('/api/auth/login');

    const isAuthPage =
      window.location.pathname.endsWith('/login') ||
      window.location.pathname.endsWith('/register') ||
      window.location.hash.endsWith('/login') ||
      window.location.hash.endsWith('/register');

    if (!isPinCheck && !isAuthPage) {
      redirectToLogin();
    }

    throw new Error(data.detail || data.error || 'Not authenticated');
  }

  if (!res.ok) {
    throw new Error(data.detail || data.error || 'Request failed');
  }

  return data;
}

export const api = {
  get: (path) => request('GET', path),
  post: (path, body) => request('POST', path, body),
  getBaseUrl: getApiBaseUrl,
};
