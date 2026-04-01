export function getApiBaseUrl(): string {
  const configured =
    process.env.NEXT_PUBLIC_API_URL ||
    (typeof window !== 'undefined'
      ? `${window.location.protocol}//${window.location.hostname === 'localhost' ? '127.0.0.1' : window.location.hostname}:8000/api`
      : 'http://127.0.0.1:8000/api');
  return configured.endsWith('/api') ? configured : `${configured}/api`;
}

export async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const token = typeof window !== 'undefined' ? window.localStorage.getItem('reauth-token') : null;
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    cache: 'no-store',
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers || {}),
    },
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Request failed with ${response.status}`);
  }

  return response.json() as Promise<T>;
}

export async function sendJson<T>(path: string, body: unknown, init?: RequestInit): Promise<T> {
  return fetchJson<T>(path, {
    method: 'POST',
    body: JSON.stringify(body),
    ...init,
  });
}

export async function updateJson<T>(path: string, body: unknown, init?: RequestInit): Promise<T> {
  return fetchJson<T>(path, {
    method: 'PUT',
    body: JSON.stringify(body),
    ...init,
  });
}

export async function sendFormData<T>(path: string, body: FormData, init?: RequestInit): Promise<T> {
  const token = typeof window !== 'undefined' ? window.localStorage.getItem('reauth-token') : null;
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: 'POST',
    body,
    ...init,
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers || {}),
    },
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Request failed with ${response.status}`);
  }

  return response.json() as Promise<T>;
}

export async function tryFetchJson<T>(path: string, init?: RequestInit): Promise<T | null> {
  try {
    return await fetchJson<T>(path, init);
  } catch {
    return null;
  }
}

function resolveApiUrl(path: string): string {
  if (path.startsWith('http://') || path.startsWith('https://')) {
    return path;
  }
  if (path.startsWith('/api/')) {
    return `${getApiBaseUrl().replace(/\/api$/, '')}${path}`;
  }
  return `${getApiBaseUrl()}${path}`;
}

export async function fetchBlob(path: string, init?: RequestInit): Promise<Blob> {
  const token = typeof window !== 'undefined' ? window.localStorage.getItem('reauth-token') : null;
  const response = await fetch(resolveApiUrl(path), {
    cache: 'no-store',
    ...init,
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers || {}),
    },
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Request failed with ${response.status}`);
  }

  return response.blob();
}

export async function openBlobFile(path: string, fileName: string) {
  const blob = await fetchBlob(path);
  const blobUrl = window.URL.createObjectURL(blob);
  const opened = window.open(blobUrl, '_blank', 'noopener,noreferrer');
  if (!opened) {
    const link = document.createElement('a');
    link.href = blobUrl;
    link.target = '_blank';
    link.rel = 'noreferrer';
    link.click();
  }
  window.setTimeout(() => window.URL.revokeObjectURL(blobUrl), 60_000);
  return fileName;
}

export async function downloadBlobFile(path: string, fileName: string) {
  const blob = await fetchBlob(path);
  const blobUrl = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = blobUrl;
  link.download = fileName;
  link.click();
  window.setTimeout(() => window.URL.revokeObjectURL(blobUrl), 60_000);
}

export async function streamJsonEvents(
  path: string,
  body: unknown,
  handlers: {
    onDelta?: (payload: { content?: string }) => void;
    onStatus?: (payload: { text?: string }) => void;
    onRunUpdate?: (payload: unknown) => void;
    onComplete: (payload: unknown) => void;
  },
): Promise<void> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(typeof window !== 'undefined' && window.localStorage.getItem('reauth-token')
        ? { Authorization: `Bearer ${window.localStorage.getItem('reauth-token')}` }
        : {}),
    },
    body: JSON.stringify(body),
  });

  if (!response.ok || !response.body) {
    const text = await response.text();
    throw new Error(text || `Request failed with ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split('\n\n');
    buffer = events.pop() || '';

    for (const rawEvent of events) {
      const lines = rawEvent.split('\n');
      const eventName = lines.filter((line) => line.startsWith('event:')).map((line) => line.slice(6).trim()).join('\n');
      const data = lines.filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trim()).join('\n');
      if (!data) continue;
      const payload = JSON.parse(data);
      if (eventName === 'delta') {
        handlers.onDelta?.(payload);
      } else if (eventName === 'status') {
        handlers.onStatus?.(payload);
      } else if (eventName === 'run_update') {
        handlers.onRunUpdate?.(payload);
      } else if (eventName === 'complete') {
        handlers.onComplete(payload);
      }
    }
  }
}
