import type { SystemRouteItem } from './systemRoutes';
import { systemRoutes } from './systemRoutes';

export type ShellMemorySource = 'route' | 'action' | 'pin';

export type ShellMemoryItem = SystemRouteItem & {
  recordedAt: number;
  source: ShellMemorySource;
};

const RECENT_STORAGE_KEY = 'system-shell-recent-actions';
const PINNED_STORAGE_KEY = 'system-shell-pinned-records';

function isBrowser() {
  return typeof window !== 'undefined';
}

function readCollection(key: string): ShellMemoryItem[] {
  if (!isBrowser()) return [];
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as ShellMemoryItem[];
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item) => item?.label && item?.description && item?.route && typeof item.recordedAt === 'number');
  } catch {
    return [];
  }
}

function writeCollection(key: string, items: ShellMemoryItem[]) {
  if (!isBrowser()) return;
  window.localStorage.setItem(key, JSON.stringify(items.slice(0, 10)));
}

function relativeTime(timestamp: number) {
  const diff = Date.now() - timestamp;
  if (diff < 45_000) return 'just now';
  if (diff < 90_000) return '1m ago';
  if (diff < 60 * 60_000) return `${Math.max(2, Math.round(diff / 60_000))}m ago`;
  if (diff < 24 * 60 * 60_000) return `${Math.max(1, Math.round(diff / 3_600_000))}h ago`;
  return new Date(timestamp).toLocaleDateString(typeof navigator === 'undefined' ? undefined : navigator.language, {
    month: 'short',
    day: 'numeric',
  });
}

export function decorateMemoryItem(item: ShellMemoryItem): ShellMemoryItem {
  return {
    ...item,
    meta: item.source === 'pin' ? 'Pinned' : relativeTime(item.recordedAt),
  };
}

export function loadRecentActions(): SystemRouteItem[] {
  return readCollection(RECENT_STORAGE_KEY).map(decorateMemoryItem);
}

export function loadPinnedRecords(): SystemRouteItem[] {
  return readCollection(PINNED_STORAGE_KEY)
    .map((item) => decorateMemoryItem({ ...item, source: 'pin' }))
    .sort((left, right) => right.recordedAt - left.recordedAt);
}

export function routeItemForPathname(pathname: string): SystemRouteItem | null {
  const current = systemRoutes.find((item) => pathname === item.route || pathname.startsWith(`${item.route}/`));
  if (current) return current;
  if (pathname.startsWith('/listings/')) {
    const id = pathname.split('/')[2];
    return { label: `Listing ${id}`, description: 'Open property record', route: pathname };
  }
  if (pathname.startsWith('/leads/')) {
    const id = pathname.split('/')[2];
    return { label: `Lead ${id}`, description: 'Open lead workspace', route: pathname };
  }
  if (pathname.startsWith('/tasks/')) {
    const id = pathname.split('/')[2];
    return { label: `Task ${id}`, description: 'Open task workspace', route: pathname };
  }
  return null;
}

export function recordRecentAction(item: SystemRouteItem, source: ShellMemorySource = 'action') {
  if (!isBrowser()) return;
  const next: ShellMemoryItem = { ...item, source, recordedAt: Date.now() };
  const items = readCollection(RECENT_STORAGE_KEY).filter((entry) => entry.route !== next.route || entry.label !== next.label);
  items.unshift(next);
  writeCollection(RECENT_STORAGE_KEY, items);
}

export function togglePinnedRecord(item: SystemRouteItem) {
  if (!isBrowser()) return false;
  const pins = readCollection(PINNED_STORAGE_KEY);
  const existingIndex = pins.findIndex((entry) => entry.route === item.route);
  if (existingIndex >= 0) {
    pins.splice(existingIndex, 1);
    writeCollection(PINNED_STORAGE_KEY, pins);
    return false;
  }
  pins.unshift({ ...item, source: 'pin', recordedAt: Date.now() });
  writeCollection(PINNED_STORAGE_KEY, pins);
  return true;
}

export function isPinnedRecord(route: string) {
  return readCollection(PINNED_STORAGE_KEY).some((item) => item.route === route);
}

export function shellMemoryFallbackRecent() {
  return systemRoutes.slice(0, 5).map((item) => ({
    ...item,
    meta: 'Suggested',
  }));
}
