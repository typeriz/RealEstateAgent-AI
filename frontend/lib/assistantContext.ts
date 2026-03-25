type PendingAssistantContext = {
  prompt?: string;
  context?: { route: string; entity_type?: string; entity_id?: number };
};

const STORAGE_KEY = 'command-center-pending-context';

export function persistPendingAssistantContext(payload: PendingAssistantContext) {
  if (typeof window === 'undefined') return;
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
}

export function consumePendingAssistantContext(): PendingAssistantContext | null {
  if (typeof window === 'undefined') return null;
  const raw = window.localStorage.getItem(STORAGE_KEY);
  if (!raw) return null;
  window.localStorage.removeItem(STORAGE_KEY);
  try {
    return JSON.parse(raw) as PendingAssistantContext;
  } catch {
    return null;
  }
}
