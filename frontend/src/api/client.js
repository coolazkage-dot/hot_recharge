// HOT Recharge API client
// Supports same-origin web deployment and standalone Capacitor mobile builds.

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '')
  .replace(/\/+$/, '');

const isStandaloneMobile =
  typeof window !== 'undefined' &&
  (window.location.protocol === 'capacitor:' ||
    window.location.protocol === 'file:' ||
    import.meta.env.MODE === 'mobile');

function redirectToLogin() {
  if (isStandaloneMobile) {
    // Avoid hard root navigation (/login) inside Capacitor WebView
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
  const url = /^https?:\/\//i.test(path)
    ? path
    : `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`;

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
  } catch (networkErr) {
    const err = new Error('Network unreachable. Check connection or use Offline Mode.');
    err.isOffline = true;
    throw err;
  }

  const data = await res.json().catch(() => ({}));

  // Save session token if returned by login/register for cross-origin mobile WebViews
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
  baseUrl: API_BASE_URL,
};