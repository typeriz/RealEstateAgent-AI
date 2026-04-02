import { captureAssistantContext } from '@/lib/assistantPageContext';
import type { AssistantContext } from '@/types/dashboard';

type PendingAssistantContext = {
  prompt?: string;
  context?: AssistantContext;
};

const STORAGE_KEY = 'command-center-pending-context';

export function persistPendingAssistantContext(payload: PendingAssistantContext) {
  if (typeof window === 'undefined') return;
  const enriched = payload.context ? { ...payload, context: captureAssistantContext(payload.context) } : payload;
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(enriched));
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
