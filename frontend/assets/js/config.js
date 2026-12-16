const STORAGE_KEY = 'dbmanager.apiBaseUrl';

function defaultBaseUrl() {
  if (window.location.protocol.startsWith('http')) {
    return `${window.location.origin}/thorix`;
  }
  return 'http://127.0.0.1:2606/thorix';
}

export function getApiBaseUrl() {
  return localStorage.getItem(STORAGE_KEY) || defaultBaseUrl();
}

export function setApiBaseUrl(url) {
  const cleaned = url.trim().replace(/\/+$/, '');
  localStorage.setItem(STORAGE_KEY, cleaned);
  return cleaned;
}

export function resetApiBaseUrl() {
  localStorage.removeItem(STORAGE_KEY);
  return defaultBaseUrl();
}