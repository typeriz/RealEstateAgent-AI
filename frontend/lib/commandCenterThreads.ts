const PINNED_THREADS_KEY = 'command-center-pinned-threads';
const THREAD_LABELS_KEY = 'command-center-thread-labels';

export type CommandCenterThreadLabel = 'general' | 'client' | 'listing' | 'transaction';

export function loadPinnedThreads(): string[] {
  if (typeof window === 'undefined') return [];
  try {
    const raw = window.localStorage.getItem(PINNED_THREADS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((value): value is string => typeof value === 'string') : [];
  } catch {
    return [];
  }
}

export function savePinnedThreads(threadIds: string[]) {
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(PINNED_THREADS_KEY, JSON.stringify(threadIds));
  }
  return threadIds;
}

export function togglePinnedThread(threadId: string): string[] {
  const current = new Set(loadPinnedThreads());
  if (current.has(threadId)) {
    current.delete(threadId);
  } else {
    current.add(threadId);
  }
  return savePinnedThreads(Array.from(current));
}

export function loadThreadLabels(): Record<string, CommandCenterThreadLabel> {
  if (typeof window === 'undefined') return {};
  try {
    const raw = window.localStorage.getItem(THREAD_LABELS_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    const next: Record<string, CommandCenterThreadLabel> = {};
    Object.entries(parsed).forEach(([key, value]) => {
      if (value === 'general' || value === 'client' || value === 'listing' || value === 'transaction') {
        next[key] = value;
      }
    });
    return next;
  } catch {
    return {};
  }
}

export function saveThreadLabels(labels: Record<string, CommandCenterThreadLabel>) {
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(THREAD_LABELS_KEY, JSON.stringify(labels));
  }
  return labels;
}

export function setThreadLabel(threadId: string, label: CommandCenterThreadLabel) {
  const current = loadThreadLabels();
  current[threadId] = label;
  return saveThreadLabels(current);
}

export function setManyThreadLabels(threadIds: string[], label: CommandCenterThreadLabel) {
  const current = loadThreadLabels();
  threadIds.forEach((threadId) => {
    current[threadId] = label;
  });
  return saveThreadLabels(current);
}
