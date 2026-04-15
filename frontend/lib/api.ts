function normalizeHttpBaseUrl(url: string) {
  return url.trim().replace(/\/+$/, '');
}

function browserBaseUrl(defaultPort: number) {
  if (typeof window === 'undefined') {
    return `http://localhost:${defaultPort}`;
  }
  const protocol = /^https?:$/.test(window.location.protocol) ? window.location.protocol : 'http:';
  const hostname = window.location.hostname || 'localhost';
  return `${protocol}//${hostname}:${defaultPort}`;
}

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL;
  const baseUrl = configured ? normalizeHttpBaseUrl(configured) : browserBaseUrl(8000);
  return baseUrl.endsWith('/api') ? baseUrl : `${baseUrl}/api`;
}

export function getApiOrigin(): string {
  return getApiBaseUrl().replace(/\/api$/, '');
}

export function getAppBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_APP_URL;
  if (configured) {
    return normalizeHttpBaseUrl(configured);
  }
  if (typeof window !== 'undefined') {
    return normalizeHttpBaseUrl(window.location.origin);
  }
  return 'http://localhost:3000';
}

function extractApiErrorMessage(payload: unknown): string | null {
  if (!payload) return null;
  if (typeof payload === 'string') {
    return payload.trim() || null;
  }
  if (Array.isArray(payload)) {
    const messages = payload
      .map((item) => extractApiErrorMessage(item))
      .filter((item): item is string => Boolean(item));
    return messages.length ? messages.join(', ') : null;
  }
  if (typeof payload === 'object') {
    const record = payload as Record<string, unknown>;
    for (const key of ['detail', 'message', 'error']) {
      const message = extractApiErrorMessage(record[key]);
      if (message) {
        return message;
      }
    }
  }
  return null;
}

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

function normalizeNetworkError(error: unknown): Error {
  if (
    error instanceof TypeError &&
    /failed to fetch|networkerror when attempting to fetch resource/i.test(error.message)
  ) {
    return new ApiError(
      'Unable to reach the server. Check that the backend is running, then retry.',
      0,
    );
  }
  return error instanceof Error ? error : new Error('Network request failed.');
}

async function buildApiError(response: Response): Promise<Error> {
  const text = (await response.text()).trim();
  if (!text) {
    return new ApiError(`Request failed with ${response.status}`, response.status);
  }
  try {
    const payload = JSON.parse(text);
    const detail = extractApiErrorMessage(payload);
    if (detail) {
      return new ApiError(detail, response.status);
    }
  } catch {
    // Fall through to the raw response body.
  }
  return new ApiError(text, response.status);
}

export async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const token = typeof window !== 'undefined' ? window.localStorage.getItem('reauth-token') : null;
  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, {
      cache: 'no-store',
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init?.headers || {}),
      },
    });
  } catch (error) {
    throw normalizeNetworkError(error);
  }

  if (!response.ok) {
    throw await buildApiError(response);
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
  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, {
      method: 'POST',
      body,
      ...init,
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init?.headers || {}),
      },
    });
  } catch (error) {
    throw normalizeNetworkError(error);
  }

  if (!response.ok) {
    throw await buildApiError(response);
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

export function resolveApiUrl(path: string): string {
  if (path.startsWith('http://') || path.startsWith('https://')) {
    return path;
  }
  if (path.startsWith('/api/')) {
    return `${getApiOrigin()}${path}`;
  }
  return `${getApiBaseUrl()}${path}`;
}

export async function fetchBlob(path: string, init?: RequestInit): Promise<Blob> {
  const token = typeof window !== 'undefined' ? window.localStorage.getItem('reauth-token') : null;
  let response: Response;
  try {
    response = await fetch(resolveApiUrl(path), {
      cache: 'no-store',
      ...init,
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init?.headers || {}),
      },
    });
  } catch (error) {
    throw normalizeNetworkError(error);
  }

  if (!response.ok) {
    throw await buildApiError(response);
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
  init?: {
    signal?: AbortSignal;
  },
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, {
      method: 'POST',
      signal: init?.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(typeof window !== 'undefined' && window.localStorage.getItem('reauth-token')
          ? { Authorization: `Bearer ${window.localStorage.getItem('reauth-token')}` }
          : {}),
      },
      body: JSON.stringify(body),
    });
  } catch (error) {
    throw normalizeNetworkError(error);
  }

  if (!response.ok || !response.body) {
    throw await buildApiError(response);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let receivedComplete = false;

  const processEventChunk = (rawEvent: string) => {
    const lines = rawEvent.split('\n');
    const eventName = lines.filter((line) => line.startsWith('event:')).map((line) => line.slice(6).trim()).join('\n');
    const data = lines.filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trim()).join('\n');
    if (!data) return;
    const payload = JSON.parse(data);
    if (eventName === 'delta') {
      handlers.onDelta?.(payload);
    } else if (eventName === 'status') {
      handlers.onStatus?.(payload);
    } else if (eventName === 'run_update') {
      handlers.onRunUpdate?.(payload);
    } else if (eventName === 'complete') {
      receivedComplete = true;
      handlers.onComplete(payload);
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const events = buffer.split('\n\n');
    const trailingEvent = done ? (events.pop() || '') : '';
    buffer = done ? '' : (events.pop() || '');

    for (const rawEvent of events) {
      processEventChunk(rawEvent);
    }

    if (done) {
      const finalEvent = trailingEvent.trim();
      if (finalEvent) {
        processEventChunk(finalEvent);
      }
      break;
    }
  }

  if (!receivedComplete) {
    throw new Error('Assistant stream ended before completion.');
  }
}
