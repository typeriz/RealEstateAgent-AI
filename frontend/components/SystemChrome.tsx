'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { usePathname, useRouter } from 'next/navigation';

import UserProfile from './system/UserProfile';
import CommandPalette from './system/CommandPalette';
import QuickMenu from './system/QuickMenu';
import ThemeToggle from './ThemeToggle';
import { useThemeMode } from './ThemeProvider';
import {
  createRouteItems,
  systemRoutes,
  type SystemRouteItem,
} from './system/systemRoutes';
import {
  loadPinnedRecords,
  loadRecentActions,
  recordRecentAction,
  routeItemForPathname,
  shellMemoryFallbackRecent,
  togglePinnedRecord,
} from './system/systemMemory';
import { dispatchAssistantWorkflow } from '@/lib/assistantWorkflow';
import { useDailyBrief, type DailyBrief, type IntelligenceItem } from '@/hooks/useDailyBrief';
import styles from './SystemChrome.module.css';
import logoMark from '../public/logo-mark.png';
import logoMarkOrangeAmber from '../public/logo-mark-orange-amber.png';
import logoMarkChrome from '../public/logo-mark-chrome.png';
import logoMarkWine from '../public/logo-mark-wine.png';

function formatDateParts(value: Date) {
  return {
    day: value.toLocaleDateString('en-US', { weekday: 'short' }),
    date: value.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
    time: value.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }),
  };
}

function leadIdFromPathname(pathname: string | null) {
  const match = pathname?.match(/^\/leads\/(\d+)/);
  return match ? Number(match[1]) : null;
}

function statusRouteForPriority(priority: IntelligenceItem | null | undefined) {
  if (!priority) return '/tasks';
  if (priority.action_route) return priority.action_route;
  switch (priority.type) {
    case 'task':
    case 'workflow':
      return '/tasks';
    case 'calendar':
    case 'appointment':
      return '/calendar';
    case 'mail':
    case 'reply':
      return '/mail';
    case 'doc':
      return '/downloads';
    case 'deal':
    case 'pipeline':
      return '/leads';
    case 'lead':
    case 'crm':
      return '/leads';
    default:
      return '/tasks';
  }
}

function statusMetricItems(brief: DailyBrief | null) {
  if (!brief) return [];
  const items = [
    { id: 'hot', label: `${brief.hot_leads_count} hot leads`, route: '/leads', tone: brief.hot_leads_count > 0 ? 'warn' : 'neutral', active: brief.hot_leads_count > 0 },
    { id: 'events', label: `${brief.upcoming_events_count} events`, route: '/calendar', tone: brief.upcoming_events_count > 0 ? 'info' : 'neutral', active: brief.upcoming_events_count > 0 },
    { id: 'risk', label: `${brief.deals_at_risk_count} at risk`, route: '/leads', tone: brief.deals_at_risk_count > 0 ? 'danger' : 'neutral', active: brief.deals_at_risk_count > 0 },
  ];
  return items.filter((item) => item.active);
}

function statusSignalState(
  brief: DailyBrief | null,
  primaryPriority: IntelligenceItem | null | undefined,
  loading: boolean,
  error: string | null,
) {
  if (loading || error || !brief) return 'yellow' as const;
  if (
    brief.overdue_tasks_count > 0 ||
    brief.deals_at_risk_count > 0 ||
    primaryPriority?.urgency === 'critical'
  ) {
    return 'red' as const;
  }
  if (
    primaryPriority?.urgency === 'high' ||
    primaryPriority?.urgency === 'medium' ||
    brief.hot_leads_count > 0 ||
    brief.upcoming_events_count > 0 ||
    brief.pending_documents_count > 0
  ) {
    return 'yellow' as const;
  }
  return 'green' as const;
}

export default function SystemChrome() {
  const pathname = usePathname();
  const router = useRouter();
  const { theme } = useThemeMode();
  const closeLockRef = useRef(0);
  const [now, setNow] = useState<Date | null>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [createMenuOpen, setCreateMenuOpen] = useState(false);
  const [recentMenuOpen, setRecentMenuOpen] = useState(false);
  const [pinnedMenuOpen, setPinnedMenuOpen] = useState(false);
  const [recentActions, setRecentActions] = useState<SystemRouteItem[]>([]);
  const [pinnedRecords, setPinnedRecords] = useState<SystemRouteItem[]>([]);
  const [currentRoute, setCurrentRoute] = useState<SystemRouteItem | null>(null);
  const { brief, loading: briefLoading, error: briefError } = useDailyBrief();

  useEffect(() => {
    setNow(new Date());
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    setRecentActions(loadRecentActions());
    setPinnedRecords(loadPinnedRecords());
  }, []);

  useEffect(() => {
    const current = routeItemForPathname(pathname);
    setCurrentRoute(current);
    if (!current) return;
    recordRecentAction(current, 'route');
    setRecentActions(loadRecentActions());
  }, [pathname]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const editable = target?.tagName === 'INPUT' || target?.tagName === 'TEXTAREA' || target?.isContentEditable;
      if (event.key === 'Escape') {
        event.preventDefault();
        closeMenus();
        return;
      }
      if (editable) return;
      const activeLeadId = leadIdFromPathname(pathname);
      const mod = event.metaKey || event.ctrlKey;
      const key = event.key.toLowerCase();
      if (!mod) {
        if (event.altKey || event.shiftKey) return;
        if (key === 'n') {
          event.preventDefault();
          dispatchAssistantWorkflow({ type: 'lead.note', lead_id: activeLeadId ?? undefined, interaction_type: 'note' });
          return;
        }
        if (key === 't') {
          event.preventDefault();
          dispatchAssistantWorkflow({
            type: 'task.create',
            related_entity_type: activeLeadId ? 'lead' : 'listing',
            related_entity_id: activeLeadId ?? undefined,
            title: activeLeadId ? 'Follow up with this lead' : undefined,
          });
          return;
        }
        if (key === 'e') {
          event.preventDefault();
          dispatchAssistantWorkflow(activeLeadId ? { type: 'lead.message', lead_id: activeLeadId, channel: 'email' } : { type: 'mail.compose' });
          return;
        }
        if (key === 's') {
          event.preventDefault();
          dispatchAssistantWorkflow(activeLeadId ? { type: 'calendar.compose', title: 'Lead follow-up' } : { type: 'calendar.compose' });
          return;
        }
        if (key === 'r') {
          event.preventDefault();
          if (activeLeadId) {
            window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt: 'Generate a reply for this lead.', context: { route: pathname, entity_type: 'lead', entity_id: activeLeadId } } }));
          } else {
            openAssistant();
          }
          return;
        }
        return;
      }
      if (key === 'k') {
        event.preventDefault();
        openPaletteMenu();
        return;
      }
      if (event.shiftKey && key === 'p') {
        event.preventDefault();
        openCreateMenu();
        return;
      }
      if (event.shiftKey && key === 'r') {
        event.preventDefault();
        openRecentMenu();
        return;
      }
      if (event.shiftKey && key === 'u') {
        event.preventDefault();
        openPinnedMenu();
        return;
      }
      if (event.shiftKey && key === 'a') {
        event.preventDefault();
        openAssistant();
        return;
      }
    }

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const parts = useMemo(() => now ? formatDateParts(now) : null, [now]);
  const recentItems = useMemo(() => recentActions.length ? recentActions : shellMemoryFallbackRecent(), [recentActions]);
  const pinnedItems = useMemo(() => pinnedRecords.length ? pinnedRecords : [], [pinnedRecords]);
  const currentPinned = useMemo(() => (currentRoute ? pinnedRecords.some((item) => item.route === currentRoute.route) : false), [currentRoute, pinnedRecords]);
  const primaryPriority = brief?.priority_items?.[0] ?? null;
  const metricItems = useMemo(() => statusMetricItems(brief), [brief]);
  const themeLogoSrc = theme === 'chrome'
    ? logoMarkChrome.src
    : theme === 'graphite'
      ? logoMarkOrangeAmber.src
    : theme === 'slate'
      ? logoMarkOrangeAmber.src
    : theme === 'intero'
      ? logoMarkWine.src
      : theme === 'light'
        ? logoMark.src
        : logoMarkOrangeAmber.src;
  const logoThemeClass = theme === 'chrome'
    ? styles.logoLockupChrome
    : theme === 'graphite'
      ? styles.logoLockupGraphite
    : theme === 'slate'
      ? styles.logoLockupSlate
    : theme === 'intero'
      ? styles.logoLockupIntero
      : theme === 'light'
        ? styles.logoLockupLight
        : styles.logoLockupDark;
  const pillThemeClass = theme === 'chrome'
    ? styles.pillChrome
    : theme === 'graphite'
      ? styles.pillGraphite
    : theme === 'slate'
      ? styles.pillSlate
    : theme === 'intero'
      ? styles.pillIntero
      : theme === 'light'
        ? styles.pillLight
        : styles.pillDark;
  const liveSignal = useMemo(
    () => statusSignalState(brief, primaryPriority, briefLoading, briefError),
    [brief, primaryPriority, briefLoading, briefError],
  );
  const primaryStatus = useMemo(() => {
    if (briefLoading) {
      return { label: 'Checking live status...', route: '/tasks', tone: 'neutral' as const };
    }
    if (briefError) {
      return { label: 'Status unavailable. Open tasks.', route: '/tasks', tone: 'neutral' as const };
    }
    if (brief) {
      return {
        label: brief.summary || 'All clear',
        route: statusRouteForPriority(primaryPriority),
        tone: primaryPriority?.urgency === 'critical' ? 'danger' as const : primaryPriority?.urgency === 'high' ? 'warn' as const : 'neutral' as const,
      };
    }
    return { label: 'Open tasks', route: '/tasks', tone: 'neutral' as const };
  }, [brief, briefError, briefLoading, primaryPriority]);

  function openStatusRoute(route: string, label: string, meta: string) {
    recordRecentAction({ label, description: meta, route, meta: 'Status' }, 'action');
    setRecentActions(loadRecentActions());
    router.push(route);
  }

  function openCommandCenterHome() {
    recordRecentAction(
      { label: 'Command Center', description: 'Return to the Ziza command center', route: '/command-center', meta: 'Home' },
      'route',
    );
    setRecentActions(loadRecentActions());
    router.push('/command-center');
  }

  function openCommandCenterMic() {
    recordRecentAction(
      { label: 'Command Center Mic', description: 'Open the Command Center voice input', route: 'action://command-center-mic', meta: 'Voice' },
      'action',
    );
    setRecentActions(loadRecentActions());
    if (typeof window !== 'undefined') {
      window.sessionStorage.setItem('command-center:voice-autostart', 'true');
    }
    router.push('/command-center');
    window.setTimeout(() => {
      window.dispatchEvent(new CustomEvent('command-center:start-voice'));
    }, 140);
  }

  function markClosed() {
    closeLockRef.current = Date.now();
  }

  function canOpenMenu() {
    return Date.now() - closeLockRef.current > 180;
  }

  function closeMenus() {
    markClosed();
    setPaletteOpen(false);
    setCreateMenuOpen(false);
    setRecentMenuOpen(false);
    setPinnedMenuOpen(false);
  }

  function openPaletteMenu() {
    if (paletteOpen) {
      closeMenus();
      return;
    }
    if (!canOpenMenu()) return;
    recordRecentAction({ label: 'Search', description: 'Open the command palette', route: 'action://open-palette', meta: 'Ctrl K' }, 'action');
    setRecentActions(loadRecentActions());
    setPaletteOpen(true);
    setCreateMenuOpen(false);
    setRecentMenuOpen(false);
    setPinnedMenuOpen(false);
  }

  function openAssistant() {
    recordRecentAction({ label: 'Assistant', description: 'Open the assistant shell', route: 'action://assistant', meta: 'Copilot' }, 'action');
    setRecentActions(loadRecentActions());
    window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt: 'What should I focus on next?' } }));
  }

  function openCreateMenu() {
    if (createMenuOpen) {
      closeMenus();
      return;
    }
    if (!canOpenMenu()) return;
    recordRecentAction({ label: 'Create', description: 'Open the global create menu', route: 'action://create-menu', meta: 'Launcher' }, 'action');
    setRecentActions(loadRecentActions());
    setCreateMenuOpen(true);
    setPaletteOpen(false);
    setRecentMenuOpen(false);
    setPinnedMenuOpen(false);
  }

  function openRecentMenu() {
    if (recentMenuOpen) {
      closeMenus();
      return;
    }
    if (!canOpenMenu()) return;
    recordRecentAction({ label: 'Recent', description: 'Open recent actions', route: 'action://recent-actions', meta: 'Launcher' }, 'action');
    setRecentActions(loadRecentActions());
    setRecentMenuOpen(true);
    setPaletteOpen(false);
    setCreateMenuOpen(false);
    setPinnedMenuOpen(false);
  }

  function openPinnedMenu() {
    if (pinnedMenuOpen) {
      closeMenus();
      return;
    }
    if (!canOpenMenu()) return;
    recordRecentAction({ label: 'Pinned', description: 'Open pinned records', route: 'action://pinned-records', meta: 'Launcher' }, 'action');
    setRecentActions(loadRecentActions());
    setPinnedMenuOpen(true);
    setPaletteOpen(false);
    setCreateMenuOpen(false);
    setRecentMenuOpen(false);
  }

  function toggleCurrentPin() {
    if (!currentRoute) return;
    const pinned = togglePinnedRecord(currentRoute);
    setPinnedRecords(loadPinnedRecords());
    recordRecentAction({
      label: pinned ? `Pinned ${currentRoute.label}` : `Unpinned ${currentRoute.label}`,
      description: currentRoute.description,
      route: 'action://toggle-pin-current',
      meta: pinned ? 'Pinned' : 'Removed',
    }, 'pin');
    setRecentActions(loadRecentActions());
  }

  useEffect(() => {
    const open = () => openPaletteMenu();
    const create = () => openCreateMenu();
    const recent = () => openRecentMenu();
    const pinned = () => openPinnedMenu();
    const assistant = () => openAssistant();
    const pinCurrent = () => toggleCurrentPin();

    window.addEventListener('system:open-palette', open);
    window.addEventListener('system:open-create', create);
    window.addEventListener('system:open-recent', recent);
    window.addEventListener('system:open-pinned', pinned);
    window.addEventListener('system:open-assistant', assistant);
    window.addEventListener('system:toggle-pin-current', pinCurrent);

    return () => {
      window.removeEventListener('system:open-palette', open);
      window.removeEventListener('system:open-create', create);
      window.removeEventListener('system:open-recent', recent);
      window.removeEventListener('system:open-pinned', pinned);
      window.removeEventListener('system:open-assistant', assistant);
    window.removeEventListener('system:toggle-pin-current', pinCurrent);
    };
  }, [openPaletteMenu, openCreateMenu, openRecentMenu, openPinnedMenu, openAssistant, toggleCurrentPin]);


  return (
    <div className={styles.chrome}>
      <button
        type="button"
        className={`${styles.pill} ${pillThemeClass} ${styles.logoButton}`}
        onClick={openCommandCenterHome}
        aria-label="Open Command Center"
        title="Open Command Center"
      >
        <span className={`${styles.logoLockup} ${logoThemeClass}`}>
          <img src={themeLogoSrc} alt="" aria-hidden="true" className={`${styles.logoMark} ${styles.logoMarkTheme}`} />
          <span className={styles.logoWordmark}>
            <span className={styles.logoWordmarkMain}>ziza</span>
            <span className={styles.logoWordmarkSub}>REAL ESTATE AI</span>
          </span>
        </span>
      </button>

      {primaryStatus ? (
        <div className={styles.statusBar}>
          <button
            type="button"
            className={`${styles.statusPrimary} ${styles[`statusTone_${primaryStatus.tone}`] ?? ''}`}
            onClick={() => openStatusRoute(primaryStatus.route, primaryStatus.label, 'Open primary live status')}
            title={primaryStatus.label}
          >
            <span className={styles.statusPrimaryMeta}>
              <span className={styles.statusPrimaryLabel}>Live Status</span>
              <span className={styles.statusSignal} aria-label={`Live status ${liveSignal}`}>
                <span className={`${styles.statusLight} ${liveSignal === 'green' ? styles.statusLightActive : ''} ${styles.statusLightGreen}`} />
                <span className={`${styles.statusLight} ${liveSignal === 'yellow' ? styles.statusLightActive : ''} ${styles.statusLightYellow}`} />
                <span className={`${styles.statusLight} ${liveSignal === 'red' ? styles.statusLightActive : ''} ${styles.statusLightRed}`} />
              </span>
            </span>
            <strong>{primaryStatus.label}</strong>
          </button>
          <div className={styles.statusMetrics}>
            <button
              type="button"
              className={`${styles.statusMetric} ${styles.statusMicButton}`}
              onClick={openCommandCenterMic}
              aria-label="Open Command Center voice input"
              title="Open Command Center voice input"
            >
              <svg className={styles.statusMicIcon} viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M18 11a6 6 0 0 1-12 0" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M12 17v4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M9 21h6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
            {metricItems.length > 0 ? metricItems.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`${styles.statusMetric} ${styles[`statusTone_${item.tone}`] ?? ''}`}
                onClick={() => openStatusRoute(item.route, item.label, 'Open related live alert')}
              >
                {item.label}
              </button>
            )) : null}
          </div>
        </div>
      ) : (
        <div className={styles.chromeSpacer} />
      )}

      <div className={styles.clockControls}>
        <ThemeToggle />
        <UserProfile />
        <div className={styles.clock}>
          <div className={styles.time}>{parts?.time || '--:--'}</div>
          <div className={styles.date}>{parts ? `${parts.day} ${parts.date}` : ''}</div>
        </div>
      </div>

      <CommandPalette
        open={paletteOpen}
        onClose={closeMenus}
        routes={systemRoutes}
        recent={recentItems}
        pinned={pinnedItems}
        quickActions={createRouteItems}
      />

      <QuickMenu
        open={createMenuOpen}
        onClose={closeMenus}
        title="Global Create"
        items={createRouteItems}
      />

      <QuickMenu
        open={recentMenuOpen}
        onClose={closeMenus}
        title="Recent Actions"
        items={recentItems}
      />

      <QuickMenu
        open={pinnedMenuOpen}
        onClose={closeMenus}
        title="Pinned Records"
        items={pinnedItems}
      />

    </div>
  );
}
