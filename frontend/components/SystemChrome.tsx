'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { usePathname, useRouter } from 'next/navigation';
import { ArrowSquareOut, ChatCircleDots, Lightning, MicrophoneStage, X } from '@phosphor-icons/react/dist/ssr';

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
import { getClientLocale } from '@/lib/locale';
import styles from './SystemChrome.module.css';
import logoMark from '../public/logo-mark.png';
import logoMarkOrangeAmber from '../public/logo-mark-orange-amber.png';
import logoMarkChrome from '../public/logo-mark-chrome.png';
import logoMarkWine from '../public/logo-mark-wine.png';

function formatDateParts(value: Date) {
  const locale = getClientLocale();
  return {
    day: value.toLocaleDateString(locale, { weekday: 'short' }),
    date: value.toLocaleDateString(locale, { month: 'short', day: 'numeric' }),
    time: value.toLocaleTimeString(locale, { hour: 'numeric', minute: '2-digit' }),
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

function compactStatusLabel(label: string, liveSignal: 'green' | 'yellow' | 'red') {
  if (/checking live status/i.test(label)) return 'Checking status';
  if (/status unavailable/i.test(label)) return 'Status unavailable';
  if (liveSignal === 'red') return 'Needs attention';
  if (liveSignal === 'yellow') return 'Watch list';
  return 'All clear';
}

const shellSpring = {
  type: 'spring',
  stiffness: 320,
  damping: 28,
  mass: 0.82,
} as const;

export default function SystemChrome({ inline = false }: { inline?: boolean }) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme } = useThemeMode();
  const closeLockRef = useRef(0);
  const statusPanelRef = useRef<HTMLDivElement | null>(null);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [now, setNow] = useState<Date | null>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [createMenuOpen, setCreateMenuOpen] = useState(false);
  const [recentMenuOpen, setRecentMenuOpen] = useState(false);
  const [pinnedMenuOpen, setPinnedMenuOpen] = useState(false);
  const [statusExpanded, setStatusExpanded] = useState(false);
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
    function handleAssistantState(event: Event) {
      const detail = (event as CustomEvent<{ open?: boolean }>).detail;
      setAssistantOpen(Boolean(detail?.open));
    }

    window.addEventListener('assistant:open-state', handleAssistantState as EventListener);
    return () => window.removeEventListener('assistant:open-state', handleAssistantState as EventListener);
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
      : theme === 'light' || theme === 'black'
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
      : theme === 'light' || theme === 'black'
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
      : theme === 'light' || theme === 'black'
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
  const statusSummary = useMemo(
    () => compactStatusLabel(primaryStatus.label, liveSignal),
    [liveSignal, primaryStatus.label],
  );

  useEffect(() => {
    setStatusExpanded(false);
  }, [pathname]);

  useEffect(() => {
    if (!statusExpanded) return;

    function handlePointerDown(event: MouseEvent) {
      if (!statusPanelRef.current?.contains(event.target as Node)) {
        setStatusExpanded(false);
      }
    }

    function handleEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setStatusExpanded(false);
      }
    }

    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleEscape);
    };
  }, [statusExpanded]);

  function openStatusRoute(route: string, label: string, meta: string) {
    recordRecentAction({ label, description: meta, route, meta: 'Status' }, 'action');
    setRecentActions(loadRecentActions());
    router.push(route);
  }

  function openCommandCenterHome() {
    recordRecentAction(
      { label: 'Assistant', description: 'Return to your agent assistant', route: '/command-center', meta: 'Home' },
      'route',
    );
    setRecentActions(loadRecentActions());
    router.push('/command-center');
  }

  function openCommandCenterMic() {
    recordRecentAction(
      { label: 'Assistant Mic', description: 'Open the Assistant voice input', route: 'action://command-center-mic', meta: 'Voice' },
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
    recordRecentAction({
      label: assistantOpen ? 'Assistant closed' : 'Assistant',
      description: assistantOpen ? 'Close the assistant shell' : 'Open the assistant shell',
      route: 'action://assistant',
      meta: 'Copilot',
    }, 'action');
    setRecentActions(loadRecentActions());
    window.dispatchEvent(new CustomEvent('assistant:set-open', {
      detail: assistantOpen
        ? { open: false }
        : { open: true, prompt: 'What should I focus on next?' },
    }));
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
    <div className={`${styles.chrome} ${inline ? styles.chromeInline : ''}`}>
      <motion.button
        type="button"
        className={`${styles.pill} ${pillThemeClass} ${styles.logoButton} ${styles.brandButton}`}
        onClick={openCommandCenterHome}
        aria-label="Open Assistant"
        title="Open Assistant"
        whileHover={{ y: -1 }}
        whileTap={{ scale: 0.985 }}
      >
        <span className={`${styles.logoLockup} ${logoThemeClass}`}>
          <img src={themeLogoSrc} alt="" aria-hidden="true" className={`${styles.logoMark} ${styles.logoMarkTheme}`} />
          <span className={styles.logoWordmark}>
            <span className={styles.logoWordmarkMain}>ziza</span>
            <span className={styles.logoWordmarkSub}>REAL ESTATE AI</span>
          </span>
        </span>
      </motion.button>

      <div ref={statusPanelRef} className={styles.statusDock}>
        <motion.button
          type="button"
          className={`${styles.statusSummary} ${styles[`statusTone_${primaryStatus.tone}`] ?? ''}`}
          aria-expanded={statusExpanded}
          aria-label={`Live status ${liveSignal}`}
          onClick={() => setStatusExpanded((current) => !current)}
          title={primaryStatus.label}
          whileTap={{ scale: 0.99 }}
        >
          <span className={styles.statusSummaryMeta}>
            <span className={styles.statusSignal} aria-hidden="true">
              <motion.span
                className={`${styles.statusLight} ${liveSignal === 'green' ? styles.statusLightActive : ''} ${styles.statusLightGreen}`}
                animate={liveSignal === 'green' ? { scale: [1, 1.08, 1], opacity: [0.82, 1, 0.82] } : { scale: 1, opacity: 0.28 }}
                transition={{ duration: 1.8, repeat: liveSignal === 'green' ? Infinity : 0, ease: 'easeInOut' }}
              />
              <motion.span
                className={`${styles.statusLight} ${liveSignal === 'yellow' ? styles.statusLightActive : ''} ${styles.statusLightYellow}`}
                animate={liveSignal === 'yellow' ? { scale: [1, 1.08, 1], opacity: [0.82, 1, 0.82] } : { scale: 1, opacity: 0.28 }}
                transition={{ duration: 1.8, repeat: liveSignal === 'yellow' ? Infinity : 0, ease: 'easeInOut' }}
              />
              <motion.span
                className={`${styles.statusLight} ${liveSignal === 'red' ? styles.statusLightActive : ''} ${styles.statusLightRed}`}
                animate={liveSignal === 'red' ? { scale: [1, 1.08, 1], opacity: [0.82, 1, 0.82] } : { scale: 1, opacity: 0.28 }}
                transition={{ duration: 1.8, repeat: liveSignal === 'red' ? Infinity : 0, ease: 'easeInOut' }}
              />
            </span>
            <span className={styles.statusPrimaryLabel}>
              <Lightning size={12} weight="fill" aria-hidden="true" />
              <span>Live status</span>
            </span>
          </span>
          <strong>{statusSummary}</strong>
        </motion.button>

        <AnimatePresence>
          {statusExpanded ? (
            <motion.div
              className={styles.statusPanel}
              initial={{ opacity: 0, y: 10, scale: 0.985 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 8, scale: 0.985 }}
              transition={shellSpring}
            >
              <div className={styles.statusPanelHeader}>
                <div>
                  <div className={styles.label}>Live status</div>
                  <div className={styles.statusPanelTitle}>{primaryStatus.label}</div>
                </div>
                <button
                  type="button"
                  className={styles.statusPanelClose}
                  aria-label="Close live status details"
                  onClick={() => setStatusExpanded(false)}
                >
                  <X size={14} weight="bold" aria-hidden="true" />
                  <span>Close</span>
                </button>
              </div>

              <div className={styles.statusPanelActions}>
                <button
                  type="button"
                  className={`${styles.statusMetric} ${styles.statusPanelAction} ${styles[`statusTone_${primaryStatus.tone}`] ?? ''}`}
                  onClick={() => {
                    setStatusExpanded(false);
                    openStatusRoute(primaryStatus.route, primaryStatus.label, 'Open primary live status');
                  }}
                >
                  <ArrowSquareOut size={16} weight="bold" aria-hidden="true" />
                  <span>Open status</span>
                </button>
                <button
                  type="button"
                  className={`${styles.statusMetric} ${styles.statusMicButton}`}
                  onClick={() => {
                    setStatusExpanded(false);
                    openCommandCenterMic();
                  }}
                  aria-label="Open Assistant voice input"
                  title="Open Assistant voice input"
                >
                  <MicrophoneStage size={16} weight="fill" className={styles.statusMicIcon} aria-hidden="true" />
                  <span>Voice</span>
                </button>
              </div>

              {metricItems.length > 0 ? (
                <div className={styles.statusMetricList}>
                  {metricItems.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      className={`${styles.statusMetric} ${styles.statusPanelMetric} ${styles[`statusTone_${item.tone}`] ?? ''}`}
                      onClick={() => {
                        setStatusExpanded(false);
                        openStatusRoute(item.route, item.label, 'Open related live alert');
                      }}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              ) : (
                <div className={styles.subtle}>No urgent watch items right now.</div>
              )}
            </motion.div>
          ) : null}
        </AnimatePresence>
      </div>

      <div className={styles.clockControls}>
        <motion.button
          type="button"
          className={styles.assistantButton}
          onClick={openAssistant}
          aria-label={assistantOpen ? 'Close assistant' : 'Open assistant'}
          aria-pressed={assistantOpen}
          whileHover={{ y: -1, scale: 1.01 }}
          whileTap={{ scale: 0.985 }}
        >
          <ChatCircleDots size={16} weight="fill" aria-hidden="true" />
          <span>Ask Ziza</span>
        </motion.button>
        <div className={styles.themeCompact}>
          <ThemeToggle compact />
        </div>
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
