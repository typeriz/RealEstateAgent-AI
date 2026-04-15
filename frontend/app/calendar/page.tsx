'use client';

import { useEffect, useMemo, useState } from 'react';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { consumeAssistantWorkflow } from '@/lib/assistantWorkflow';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { formatDateOnlyValue, formatDateTimeValue, formatTimeValue, useClientLocale } from '@/lib/locale';
import type { LeadSummary, TaskItem } from '@/types/dashboard';

import styles from './page.module.css';

type CalendarSource = 'calendar' | 'task' | 'followup';
type TimeWindow = 'today' | 'week' | 'upcoming' | 'month';
type SourceFilter = 'all' | CalendarSource;

type CalendarEvent = {
  id: string;
  title: string;
  source: CalendarSource;
  sourceLabel: string;
  sourceHint: string;
  timeLabel: string;
  dateLabel: string;
  owner: string;
  description: string;
  date: Date;
  endDate?: Date | null;
  entityId?: number | null;
  webLink?: string | null;
  deletable: boolean;
};

type ExternalCalendarEvent = {
  id?: string | null;
  title?: string | null;
  starts_at?: string | null;
  ends_at?: string | null;
  location?: string | null;
  web_link?: string | null;
};

type ExternalCalendarPayload = {
  provider?: string | null;
  account_email?: string | null;
  events: ExternalCalendarEvent[];
};

type CalendarCreateResponse = {
  provider: string;
  account_email?: string | null;
  event: ExternalCalendarEvent;
};

type CalendarDeleteResponse = {
  id: string;
  deleted: boolean;
  provider?: string | null;
};

type ComposerMode = 'create' | 'reschedule-task' | 'reschedule-followup' | 'duplicate-calendar';

type NavItem = {
  key: TimeWindow;
  label: string;
  hint: string;
};

const NAV_ITEMS: NavItem[] = [
  { key: 'today', label: 'Today', hint: 'Focus today' },
  { key: 'week', label: 'This Week', hint: 'Next 7 days' },
  { key: 'upcoming', label: 'Upcoming', hint: 'Next 14 days' },
  { key: 'month', label: 'Month', hint: 'Visible month' },
];

const SOURCE_FILTERS: Array<{ key: SourceFilter; label: string }> = [
  { key: 'all', label: 'All' },
  { key: 'calendar', label: 'Calendar' },
  { key: 'task', label: 'Tasks' },
  { key: 'followup', label: 'Follow-ups' },
];

function startOfMonth(value: Date) {
  return new Date(value.getFullYear(), value.getMonth(), 1);
}

function startOfDay(value: Date) {
  return new Date(value.getFullYear(), value.getMonth(), value.getDate());
}

function addDays(value: Date, days: number) {
  const next = new Date(value);
  next.setDate(next.getDate() + days);
  return next;
}

function sameDay(left: Date, right: Date) {
  return left.getFullYear() === right.getFullYear() && left.getMonth() === right.getMonth() && left.getDate() === right.getDate();
}

function sameMonth(left: Date, right: Date) {
  return left.getFullYear() === right.getFullYear() && left.getMonth() === right.getMonth();
}

function localDayKey(value: Date) {
  const year = value.getFullYear();
  const month = `${value.getMonth() + 1}`.padStart(2, '0');
  const day = `${value.getDate()}`.padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function normalizeDate(value?: string | null) {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function toLocalInputValue(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function fromLocalInputValue(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function addMinutes(value: Date, minutes: number) {
  return new Date(value.getTime() + minutes * 60 * 1000);
}

function defaultEndForStart(startValue: string, endValue?: string | null, fallbackMinutes = 60) {
  const start = fromLocalInputValue(startValue);
  const end = endValue ? fromLocalInputValue(endValue) : null;
  if (!start) {
    return endValue || toLocalInputValue(addMinutes(new Date(), fallbackMinutes));
  }
  if (end && end > start) {
    return toLocalInputValue(end);
  }
  return toLocalInputValue(addMinutes(start, fallbackMinutes));
}

function formatWindowLabel(window: TimeWindow) {
  switch (window) {
    case 'today':
      return 'Today';
    case 'week':
      return 'This Week';
    case 'upcoming':
      return 'Upcoming';
    case 'month':
      return 'Month';
    default:
      return 'Today';
  }
}

function formatSourceLabel(source: CalendarSource) {
  switch (source) {
    case 'calendar':
      return 'Calendar';
    case 'task':
      return 'Task';
    case 'followup':
      return 'Follow-up';
    default:
      return 'Calendar';
  }
}

function sourceSummaryLabel(sourceFilter: SourceFilter) {
  switch (sourceFilter) {
    case 'calendar':
      return 'calendar events';
    case 'task':
      return 'tasks';
    case 'followup':
      return 'follow-ups';
    default:
      return 'all schedule items';
  }
}

function formatEventDate(date: Date, locale: string) {
  return formatDateTimeValue(date, locale, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }) || '';
}

function matchesTimeWindow(eventDate: Date, window: TimeWindow, todayStart: Date, visibleMonth: Date) {
  const eventStart = startOfDay(eventDate);
  const weekEnd = addDays(todayStart, 7);
  const upcomingEnd = addDays(todayStart, 14);

  switch (window) {
    case 'today':
      return sameDay(eventStart, todayStart);
    case 'week':
      return eventStart >= todayStart && eventStart < weekEnd;
    case 'upcoming':
      return eventStart >= todayStart && eventStart < upcomingEnd;
    case 'month':
      return sameMonth(eventDate, visibleMonth);
    default:
      return true;
  }
}

function matchesSourceFilter(event: CalendarEvent, sourceFilter: SourceFilter) {
  return sourceFilter === 'all' ? true : event.source === sourceFilter;
}

function openAssistantContext(prompt: string, context?: Record<string, unknown>) {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt, context: context || { route: '/calendar' } } }));
}

function humanDetailHeading(selectedDate: Date | null, activeTimeWindow: TimeWindow, locale: string) {
  if (selectedDate) {
    return formatDateOnlyValue(selectedDate, locale, { weekday: 'long', month: 'short', day: 'numeric' }) || '';
  }
  return formatWindowLabel(activeTimeWindow);
}

function getEmptyAgendaCopy(sourceFilter: SourceFilter, activeTimeWindow: TimeWindow, selectedDate: Date | null, locale: string) {
  if (selectedDate) {
    return `Nothing is scheduled for ${formatDateOnlyValue(selectedDate, locale, { month: 'short', day: 'numeric' })} in ${sourceSummaryLabel(sourceFilter)}.`;
  }

  switch (activeTimeWindow) {
    case 'today':
      return `Nothing is scheduled for today in ${sourceSummaryLabel(sourceFilter)}.`;
    case 'week':
      return `No ${sourceSummaryLabel(sourceFilter)} are scheduled in the next 7 days.`;
    case 'upcoming':
      return `No ${sourceSummaryLabel(sourceFilter)} are scheduled in the next 14 days.`;
    case 'month':
      return `No ${sourceSummaryLabel(sourceFilter)} are scheduled in this month view.`;
    default:
      return 'No schedule items found.';
  }
}

export default function CalendarPage() {
  const locale = useClientLocale();
  const [monthCursor, setMonthCursor] = useState(() => startOfMonth(new Date()));
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [externalCalendar, setExternalCalendar] = useState<ExternalCalendarPayload | null>(null);
  const [composerOpen, setComposerOpen] = useState(false);
  const [composerMode, setComposerMode] = useState<ComposerMode>('create');
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);
  const [busy, setBusy] = useState<'save' | null>(null);
  const [deletingEventId, setDeletingEventId] = useState<string | null>(null);
  const [activeTimeWindow, setActiveTimeWindow] = useState<TimeWindow>('today');
  const [activeSourceFilter, setActiveSourceFilter] = useState<SourceFilter>('all');
  const [selectedDate, setSelectedDate] = useState<Date | null>(null);
  const [form, setForm] = useState({
    title: '',
    starts_at: toLocalInputValue(new Date()),
    ends_at: toLocalInputValue(new Date(Date.now() + 60 * 60 * 1000)),
    location: '',
    description: '',
  });
  const [error, setError] = useState<string | null>(null);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  async function loadCalendarData() {
    const [taskData, leadData, calendarData] = await Promise.all([
      fetchJson<TaskItem[]>('/tasks'),
      fetchJson<LeadSummary[]>('/leads'),
      fetchJson<ExternalCalendarPayload>('/integrations/calendar/events').catch(() => ({ events: [] })),
    ]);
    setTasks(taskData);
    setLeads(leadData);
    setExternalCalendar(calendarData);
  }

  useEffect(() => {
    loadCalendarData().catch((loadError: Error) => {
      setError(loadError.message);
      notifyError(loadError.message);
    });
  }, []);

  useEffect(() => {
    const eventId = new URLSearchParams(window.location.search).get('event');
    const workflow = consumeAssistantWorkflow();
    if (workflow?.type === 'calendar.event') {
      setSelectedEventId(workflow.event_id);
      return;
    }
    if (workflow?.type === 'calendar.compose') {
      setComposerOpen(true);
      setComposerMode('create');
      const startsAt = workflow.starts_at ? toLocalInputValue(new Date(workflow.starts_at)) : toLocalInputValue(new Date());
      setForm({
        title: workflow.title || '',
        starts_at: startsAt,
        ends_at: defaultEndForStart(startsAt, workflow.ends_at ? toLocalInputValue(new Date(workflow.ends_at)) : null),
        location: workflow.location || '',
        description: workflow.description || '',
      });
      return;
    }
    if (eventId) {
      setSelectedEventId(eventId);
    }
  }, []);

  const today = useMemo(() => new Date(), []);
  const todayStart = useMemo(() => startOfDay(today), [today]);
  const connectedProvider = externalCalendar?.provider || null;

  const events = useMemo<CalendarEvent[]>(() => {
    const providerEvents = (externalCalendar?.events || []).reduce<CalendarEvent[]>((collection, item, index) => {
      const date = normalizeDate(item.starts_at);
      if (date) {
        collection.push({
          id: item.id || `external-event-${index}`,
          title: item.title || 'Untitled event',
          source: 'calendar',
          sourceLabel: 'Calendar',
          sourceHint: 'Provider event',
          timeLabel: formatTimeValue(date, locale, { hour: 'numeric', minute: '2-digit' }) || '',
          dateLabel: formatEventDate(date, locale),
          owner: externalCalendar?.provider || 'calendar',
          description: item.location || externalCalendar?.account_email || 'Connected calendar event',
          date,
          endDate: normalizeDate(item.ends_at),
          entityId: null,
          webLink: item.web_link,
          deletable: true,
        });
      }
      return collection;
    }, []);

    const taskEvents = tasks.reduce<CalendarEvent[]>((collection, task) => {
      const date = normalizeDate(task.due_date);
      if (date) {
        collection.push({
          id: `task-${task.id}`,
          title: task.title,
          source: 'task',
          sourceLabel: 'Task',
          sourceHint: 'Task deadline',
          timeLabel: formatTimeValue(date, locale, { hour: 'numeric', minute: '2-digit' }) || '',
          dateLabel: formatEventDate(date, locale),
          owner: task.related_entity_type || 'task',
          description: task.notes || `${task.priority} priority task`,
          date,
          endDate: null,
          entityId: task.id,
          webLink: null,
          deletable: false,
        });
      }
      return collection;
    }, []);

    const followups = leads.reduce<CalendarEvent[]>((collection, lead) => {
      const date = normalizeDate(lead.next_follow_up_at || lead.last_contacted_at);
      if (date) {
        collection.push({
          id: `lead-${lead.id}`,
          title: lead.name,
          source: 'followup',
          sourceLabel: 'Follow-up',
          sourceHint: 'Lead follow-up',
          timeLabel: formatTimeValue(date, locale, { hour: 'numeric', minute: '2-digit' }) || '',
          dateLabel: formatEventDate(date, locale),
          owner: lead.stage,
          description: lead.next_best_action || lead.property_address || 'Lead follow-up',
          date,
          endDate: null,
          entityId: lead.id,
          webLink: null,
          deletable: false,
        });
      }
      return collection;
    }, []);

    return [...providerEvents, ...taskEvents, ...followups].sort((a, b) => a.date.getTime() - b.date.getTime());
  }, [externalCalendar, leads, locale, tasks]);

  const monthLabel = formatDateOnlyValue(monthCursor, locale, { month: 'long', year: 'numeric' }) || '';
  const monthStart = startOfMonth(monthCursor);
  const gridStart = new Date(monthStart);
  gridStart.setDate(monthStart.getDate() - monthStart.getDay());

  const windowFilteredEvents = useMemo(
    () =>
      events.filter(
        (event) =>
          matchesTimeWindow(event.date, activeTimeWindow, todayStart, monthCursor) &&
          matchesSourceFilter(event, activeSourceFilter),
      ),
    [activeSourceFilter, activeTimeWindow, events, monthCursor, todayStart],
  );

  const agendaEvents = useMemo(() => {
    const sorted = [...windowFilteredEvents].sort((a, b) => a.date.getTime() - b.date.getTime());
    if (selectedDate) {
      return sorted.filter((event) => sameDay(event.date, selectedDate));
    }
    return sorted.slice(0, 8);
  }, [selectedDate, windowFilteredEvents]);

  useEffect(() => {
    if (composerOpen) return;
    if (!agendaEvents.length) {
      setSelectedEventId(null);
      return;
    }
    if (!selectedEventId || !agendaEvents.some((event) => event.id === selectedEventId)) {
      setSelectedEventId(agendaEvents[0].id);
    }
  }, [agendaEvents, composerOpen, selectedEventId]);

  const selectedEvent = agendaEvents.find((event) => event.id === selectedEventId) || windowFilteredEvents.find((event) => event.id === selectedEventId) || null;

  const monthDayBuckets = useMemo(() => {
    return windowFilteredEvents.reduce<Map<string, CalendarEvent[]>>((buckets, event) => {
      const key = localDayKey(event.date);
      const items = buckets.get(key) || [];
      items.push(event);
      buckets.set(key, items);
      return buckets;
    }, new Map());
  }, [windowFilteredEvents]);

  const days = useMemo(
    () =>
      Array.from({ length: 42 }, (_, index) => {
        const date = new Date(gridStart);
        date.setDate(gridStart.getDate() + index);
        const items = monthDayBuckets.get(localDayKey(date)) || [];
        return { date, items };
      }),
    [gridStart, monthDayBuckets],
  );

  const navCounts = useMemo(
    () =>
      NAV_ITEMS.reduce<Record<TimeWindow, number>>(
        (counts, item) => ({
          ...counts,
          [item.key]: events.filter((event) => matchesTimeWindow(event.date, item.key, todayStart, monthCursor)).length,
        }),
        { today: 0, week: 0, upcoming: 0, month: 0 },
      ),
    [events, monthCursor, todayStart],
  );

  const sourceCounts = useMemo(
    () =>
      events.reduce<Record<CalendarSource, number>>(
        (counts, event) => ({
          ...counts,
          [event.source]: counts[event.source] + 1,
        }),
        { calendar: 0, task: 0, followup: 0 },
      ),
    [events],
  );

  const nextUpcomingEvent = useMemo(
    () => events.find((event) => event.date >= todayStart) || null,
    [events, todayStart],
  );

  function openComposer() {
    if (!connectedProvider) return;
    const startsAt = toLocalInputValue(new Date());
    setComposerMode('create');
    setForm({
      title: '',
      starts_at: startsAt,
      ends_at: defaultEndForStart(startsAt),
      location: '',
      description: '',
    });
    setComposerOpen(true);
    setSelectedDate(null);
  }

  function startReschedule(item: CalendarEvent) {
    const startsAt = toLocalInputValue(item.date);
    setComposerMode(item.source === 'task' ? 'reschedule-task' : item.source === 'followup' ? 'reschedule-followup' : 'duplicate-calendar');
    setForm({
      title: item.title,
      starts_at: startsAt,
      ends_at: defaultEndForStart(startsAt, item.endDate ? toLocalInputValue(item.endDate) : null),
      location: item.source === 'calendar' ? item.description : '',
      description: item.description,
    });
    setComposerOpen(true);
  }

  async function saveComposer() {
    setBusy('save');
    try {
      if (composerMode === 'reschedule-task' && selectedEvent?.entityId) {
        await updateJson(`/tasks/${selectedEvent.entityId}`, { due_date: new Date(form.starts_at).toISOString() });
        notifySuccess('Task rescheduled.');
      } else if (composerMode === 'reschedule-followup' && selectedEvent?.entityId) {
        await updateJson(`/leads/${selectedEvent.entityId}`, { next_follow_up_at: new Date(form.starts_at).toISOString() });
        notifySuccess('Lead follow-up rescheduled.');
      } else {
        const created = await sendJson<CalendarCreateResponse>('/integrations/calendar/events', {
          ...form,
          ends_at: defaultEndForStart(form.starts_at, form.ends_at),
        });
        setSelectedEventId(created.event.id || null);
        notifySuccess(composerMode === 'duplicate-calendar' ? `Replacement event created via ${created.provider}.` : `Event created via ${created.provider}.`);
      }
      await loadCalendarData();
      setComposerOpen(false);
      setSelectedDate(null);
    } catch (saveError) {
      notifyError(saveError instanceof Error ? saveError.message : 'Unable to save schedule change.');
    } finally {
      setBusy(null);
    }
  }

  async function deleteEvent(eventId: string, title: string) {
    const confirmed = typeof window === 'undefined' ? true : window.confirm(`Delete "${title}" from the calendar?`);
    if (!confirmed) return;

    setDeletingEventId(eventId);
    try {
      const query = connectedProvider ? `?provider=${encodeURIComponent(connectedProvider)}` : '';
      await fetchJson<CalendarDeleteResponse>(`/integrations/calendar/events/${eventId}${query}`, { method: 'DELETE' });
      if (selectedEventId === eventId) {
        setSelectedEventId(null);
      }
      await loadCalendarData();
      notifySuccess('Calendar event deleted.');
    } catch (deleteError) {
      notifyError(deleteError instanceof Error ? deleteError.message : 'Unable to delete the calendar event.');
    } finally {
      setDeletingEventId(null);
    }
  }

  function handleTimeWindowChange(window: TimeWindow) {
    setActiveTimeWindow(window);
    setSelectedDate(null);
    setComposerOpen(false);
    if (window !== 'month') {
      setMonthCursor(startOfMonth(today));
    }
  }

  function handleDayFocus(date: Date) {
    setSelectedDate(date);
    setComposerOpen(false);
  }

  function shiftMonth(step: number) {
    setMonthCursor((current) => new Date(current.getFullYear(), current.getMonth() + step, 1));
    setSelectedDate(null);
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.summaryBar}>
        <div className={styles.summaryIntro}>
          <div className={styles.eyebrow}>Calendar</div>
          <h1 className={styles.title}>Calendar workspace</h1>
          <p className={styles.subtitle}>Keep live events, tasks, and follow-ups in one schedule view without losing the month map.</p>
          <div className={styles.summaryFootnote}>
            One schedule surface for provider events, task deadlines, and lead follow-ups.
          </div>
        </div>
        <div className={styles.summaryCards}>
          <div className={styles.summaryCard}>
            <span>Current view</span>
                <strong>{selectedDate ? humanDetailHeading(selectedDate, activeTimeWindow, locale) : formatWindowLabel(activeTimeWindow)}</strong>
          </div>
          <div className={styles.summaryCard}>
            <span>Connected calendar</span>
            <strong>{connectedProvider ? `${connectedProvider} live` : 'No provider'}</strong>
          </div>
          <div className={styles.summaryCard}>
            <span>Next item</span>
            <strong>{nextUpcomingEvent ? `${nextUpcomingEvent.title} • ${nextUpcomingEvent.timeLabel}` : 'Nothing upcoming'}</strong>
          </div>
        </div>
      </section>

      <section className={styles.workspace}>
        <aside className={styles.leftRail}>
          <section className={styles.utilityPanel}>
            <div className={styles.panelTitleGroup}>
              <h2>Views</h2>
              <span>Jump to the window you want to operate.</span>
            </div>
            <div className={styles.navList}>
              {NAV_ITEMS.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  className={`${styles.navButton} ${activeTimeWindow === item.key ? styles.navButtonActive : ''}`}
                  onClick={() => handleTimeWindowChange(item.key)}
                  aria-pressed={activeTimeWindow === item.key}
                >
                  <div className={styles.navCopy}>
                    <strong>{item.label}</strong>
                    <span>{item.hint}</span>
                  </div>
                  <span className={styles.navCount}>{navCounts[item.key]}</span>
                </button>
              ))}
            </div>
          </section>

          <section className={styles.utilityPanel}>
            <div className={styles.panelTitleGroup}>
              <h2>Source mix</h2>
              <span>Unified schedule by default.</span>
            </div>
            <div className={styles.sourceStack}>
              <div className={styles.sourceRow}>
                <span>Calendar</span>
                <strong>{sourceCounts.calendar}</strong>
              </div>
              <div className={styles.sourceRow}>
                <span>Tasks</span>
                <strong>{sourceCounts.task}</strong>
              </div>
              <div className={styles.sourceRow}>
                <span>Follow-ups</span>
                <strong>{sourceCounts.followup}</strong>
              </div>
            </div>
          </section>

          <section className={styles.utilityPanel}>
            <div className={styles.panelTitleGroup}>
              <h2>Provider</h2>
              <span>Quiet status, live connection.</span>
            </div>
            <div className={styles.providerCard}>
              <div className={styles.providerHeader}>
                <div>
                  <strong>{connectedProvider ? formatSourceLabel('calendar') : 'Calendar sync'}</strong>
                  <div className={styles.providerMeta}>{externalCalendar?.account_email || 'Connect Gmail or Outlook for live events.'}</div>
                </div>
                <span className={`${styles.providerBadge} ${connectedProvider ? styles.providerBadgeLive : ''}`}>
                  {connectedProvider ? 'Live' : 'Offline'}
                </span>
              </div>
              <p className={styles.providerCapability}>
                {connectedProvider ? 'Calendar events can be created, opened, and deleted from here.' : 'Tasks and follow-ups still stay visible even without provider sync.'}
              </p>
            </div>
          </section>
        </aside>

        <article className={styles.calendarPanel}>
          <div className={styles.panelHeader}>
            <div className={styles.panelTitleGroup}>
              <div className={styles.monthHeaderRow}>
                <h2>{monthLabel}</h2>
                <div className={styles.monthMetaRow}>
                  <span className={styles.monthBadge}>{activeTimeWindow === 'month' ? 'Month focus' : formatWindowLabel(activeTimeWindow)}</span>
                  {connectedProvider ? <span className={styles.monthBadge}>{connectedProvider} connected</span> : null}
                </div>
              </div>
              <span>Month map for the active schedule filters.</span>
            </div>
            <div className={styles.navRow}>
              <button type="button" className={styles.ghostButton} onClick={() => shiftMonth(-1)}>Prev</button>
              <button type="button" className={styles.primaryButton} onClick={() => { setMonthCursor(startOfMonth(today)); setSelectedDate(null); }}>Today</button>
              <button type="button" className={styles.ghostButton} onClick={() => shiftMonth(1)}>Next</button>
            </div>
          </div>

          <div className={styles.monthGridScroller}>
            <div className={styles.monthGridFrame}>
              <div className={styles.weekdays}>
                {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((label) => (
                  <div key={label}>{label}</div>
                ))}
              </div>

              <div className={styles.grid}>
                {days.map(({ date, items }) => {
                  const visibleItems = items.slice(0, 3);
                  const hiddenCount = items.length - visibleItems.length;
                  const inMonth = date.getMonth() === monthCursor.getMonth();
                  const isToday = sameDay(date, today);
                  const isSelected = selectedDate ? sameDay(date, selectedDate) : false;
                  return (
                    <div
                      key={date.toISOString()}
                      className={`${styles.day} ${inMonth ? '' : styles.dayMuted} ${isToday ? styles.dayToday : ''} ${isSelected ? styles.daySelected : ''}`}
                    >
                      <button type="button" className={styles.dayTrigger} onClick={() => handleDayFocus(date)}>
                        <span className={styles.dayNumber}>{date.getDate()}</span>
                        <span className={styles.dayHint}>{items.length ? `${items.length} items` : 'Open day'}</span>
                      </button>
                      <div className={styles.dayEvents}>
                        {visibleItems.map((item) => (
                          <button
                            key={item.id}
                            type="button"
                            className={`${styles.eventChip} ${item.source === 'task' ? styles.eventTask : item.source === 'followup' ? styles.eventFollowup : styles.eventCalendar} ${selectedEventId === item.id ? styles.eventChipSelected : ''}`}
                            onClick={() => {
                              setSelectedEventId(item.id);
                              setComposerOpen(false);
                              setSelectedDate(date);
                            }}
                            title={`${item.title} • ${item.timeLabel}`}
                          >
                            <div className={styles.eventTopRow}>
                              <span className={styles.eventTime}>{item.timeLabel}</span>
                              <span className={styles.eventTag}>{item.sourceLabel}</span>
                            </div>
                            <strong className={styles.eventTitle}>{item.title}</strong>
                            <div className={styles.eventMeta}>
                              <span className={styles.eventOwner} title={item.owner || 'Calendar'}>
                                {item.owner || 'Calendar'}
                              </span>
                              <span className={styles.eventDescription} title={item.description}>
                                {item.description}
                              </span>
                            </div>
                          </button>
                        ))}
                        {hiddenCount > 0 ? (
                          <button
                            type="button"
                            className={styles.moreEventsButton}
                            onClick={() => handleDayFocus(date)}
                          >
                            +{hiddenCount} more
                          </button>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </article>

        <aside className={styles.rightColumn}>
          <section className={styles.panel}>
            <div className={styles.agendaHeader}>
              <div className={styles.panelTitleGroup}>
              <h2>{selectedDate ? humanDetailHeading(selectedDate, activeTimeWindow, locale) : formatWindowLabel(activeTimeWindow)}</h2>
                <span>{selectedDate ? 'Focused day agenda' : `Showing ${sourceSummaryLabel(activeSourceFilter)}`}</span>
              </div>
              <div className={styles.headerActions}>
                <span className={styles.agendaCountBadge}>{agendaEvents.length} visible</span>
                {selectedDate ? (
                  <button type="button" className={styles.ghostButton} onClick={() => setSelectedDate(null)}>
                    Clear day focus
                  </button>
                ) : null}
                <button
                  type="button"
                  className={styles.primaryButton}
                  onClick={openComposer}
                  disabled={!connectedProvider}
                  title={connectedProvider ? 'Create a provider-backed event' : 'Connect Gmail or Outlook before creating calendar events'}
                >
                  New Event
                </button>
              </div>
            </div>
            {!connectedProvider ? <div className={styles.providerWarning}>Calendar creation is offline until a provider is connected. Tasks and lead follow-ups can still be rescheduled here.</div> : null}

            <div className={styles.sourceFilterRow}>
              {SOURCE_FILTERS.map((filter) => (
                <button
                  key={filter.key}
                  type="button"
                  className={`${styles.filterPill} ${activeSourceFilter === filter.key ? styles.filterPillActive : ''}`}
                  onClick={() => setActiveSourceFilter(filter.key)}
                  aria-pressed={activeSourceFilter === filter.key}
                >
                  {filter.label}
                </button>
              ))}
            </div>

            <div className={styles.agendaList}>
              {agendaEvents.length ? (
                agendaEvents.map((item) => (
                  <article
                    key={item.id}
                    className={`${styles.agendaItem} ${selectedEventId === item.id ? styles.agendaItemSelected : ''}`}
                    onClick={() => {
                      setSelectedEventId(item.id);
                      setComposerOpen(false);
                    }}
                  >
                    <div className={styles.agendaTimeBlock}>
                      <div className={styles.agendaTime}>{item.timeLabel}</div>
                      <div className={styles.agendaDate}>{formatDateOnlyValue(item.date, locale, { month: 'short', day: 'numeric' })}</div>
                    </div>
                    <div className={styles.agendaBody}>
                      <div className={styles.agendaTopRow}>
                        <div>
                          <div className={styles.agendaTitle}>{item.title}</div>
                          <div className={styles.agendaMeta}>{item.description}</div>
                          <div className={styles.agendaMeta}>{item.sourceHint}</div>
                        </div>
                        <span className={styles.agendaSourceTag}>{item.sourceLabel}</span>
                      </div>
                      <div className={styles.agendaActions}>
                        {item.webLink ? <a href={item.webLink} target="_blank" rel="noreferrer" className={styles.agendaLink}>Open event</a> : null}
                        <button
                          type="button"
                          className={styles.ghostButton}
                          onClick={(event) => {
                            event.stopPropagation();
                            startReschedule(item);
                          }}
                        >
                          {item.source === 'calendar' ? 'Reschedule' : item.source === 'task' ? 'Move due time' : 'Move follow-up'}
                        </button>
                        {item.deletable ? (
                          <button
                            type="button"
                            className={styles.deleteButton}
                            onClick={(event) => {
                              event.stopPropagation();
                              void deleteEvent(item.id, item.title);
                            }}
                            disabled={deletingEventId === item.id}
                            aria-label={`Delete ${item.title}`}
                          >
                            {deletingEventId === item.id ? 'Deleting...' : 'Delete'}
                          </button>
                        ) : null}
                      </div>
                    </div>
                  </article>
                ))
              ) : (
                <div className={styles.empty}>{getEmptyAgendaCopy(activeSourceFilter, activeTimeWindow, selectedDate, locale)}</div>
              )}
            </div>
          </section>

          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <div className={styles.panelTitleGroup}>
                <h2>{composerOpen ? 'Schedule Change' : selectedEvent ? 'Event Detail' : 'Event Detail'}</h2>
                <span>{composerOpen ? 'Clear title, date, time, and location flow.' : selectedEvent ? 'Selected schedule item' : 'Pick an item from the agenda or month grid.'}</span>
              </div>
            </div>
            {composerOpen ? (
              <div className={styles.modeCard}>
                <div className={styles.composerNote}>
                  {composerMode === 'create'
                    ? connectedProvider
                      ? 'Create a provider-backed event.'
                      : 'Calendar event creation is currently offline.'
                    : composerMode === 'duplicate-calendar'
                      ? 'This creates a replacement provider event with the new time. Delete the old event after confirming the update.'
                      : composerMode === 'reschedule-task'
                        ? 'This updates the task due time directly.'
                        : 'This updates the lead follow-up time directly.'}
                </div>
                <label className={styles.fieldGroup}>
                  <span>Title</span>
                  <input className={styles.input} value={form.title} onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))} placeholder="Showing appointment" />
                </label>
                <div className={styles.timeFields}>
                  <label className={styles.fieldGroup}>
                    <span>Starts</span>
                    <input className={styles.input} type="datetime-local" value={form.starts_at} onChange={(event) => setForm((current) => ({ ...current, starts_at: event.target.value, ends_at: defaultEndForStart(event.target.value, current.ends_at) }))} />
                  </label>
                  <label className={styles.fieldGroup}>
                    <span>Ends</span>
                    <input className={styles.input} type="datetime-local" value={form.ends_at} onChange={(event) => setForm((current) => ({ ...current, ends_at: event.target.value }))} />
                  </label>
                </div>
                <label className={styles.fieldGroup}>
                  <span>Location</span>
                  <input className={styles.input} value={form.location} onChange={(event) => setForm((current) => ({ ...current, location: event.target.value }))} placeholder="Office, property, or call link" />
                </label>
                <label className={styles.fieldGroup}>
                  <span>Description</span>
                  <textarea className={styles.input} value={form.description} onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))} placeholder="Prep notes, attendees, or meeting context" />
                </label>
                <div className={styles.eventActions}>
                  <button
                    type="button"
                    className={styles.primaryButton}
                    onClick={saveComposer}
                    disabled={busy === 'save' || !form.title.trim() || (composerMode === 'create' && !connectedProvider)}
                  >
                    {busy === 'save'
                      ? 'Saving...'
                      : composerMode === 'reschedule-task'
                        ? 'Save Task Time'
                        : composerMode === 'reschedule-followup'
                          ? 'Save Follow-Up Time'
                          : composerMode === 'duplicate-calendar'
                            ? 'Create Replacement Event'
                            : 'Create Event'}
                  </button>
                  <button type="button" className={styles.ghostButton} onClick={() => setComposerOpen(false)}>Close</button>
                </div>
              </div>
            ) : selectedEvent ? (
              <div className={styles.modeCard}>
                <div className={styles.detailTopRow}>
                  <strong>{selectedEvent.title}</strong>
                  <span className={styles.agendaSourceTag}>{selectedEvent.sourceLabel}</span>
                </div>
                <div className={styles.detailList}>
                  <div className={styles.detailRow}>
                    <span>Type</span>
                    <strong>{selectedEvent.sourceHint}</strong>
                  </div>
                  <div className={styles.detailRow}>
                    <span>When</span>
                    <strong>{selectedEvent.dateLabel}</strong>
                  </div>
                  <div className={styles.detailRow}>
                    <span>Owner</span>
                    <strong>{selectedEvent.owner || 'Calendar'}</strong>
                  </div>
                  <div className={styles.detailRow}>
                    <span>Details</span>
                    <strong>{selectedEvent.description}</strong>
                  </div>
                </div>
                {selectedEvent.webLink ? <a href={selectedEvent.webLink} target="_blank" rel="noreferrer" className={styles.agendaLink}>Open provider event</a> : null}
                <div className={styles.eventActions}>
                  <button type="button" className={styles.primaryButton} onClick={() => startReschedule(selectedEvent)}>
                    {selectedEvent.source === 'calendar' ? 'Prepare Reschedule' : selectedEvent.source === 'task' ? 'Reschedule Task' : 'Reschedule Follow-Up'}
                  </button>
                  <button
                    type="button"
                    className={styles.ghostButton}
                    onClick={() =>
                      openAssistantContext(
                        `Draft a follow-up email for this calendar item: ${selectedEvent.title}. Include the date/time ${formatDateTimeValue(selectedEvent.date, locale, { dateStyle: 'medium', timeStyle: 'short' })} and keep it client-facing.`,
                        { route: '/mail', event_id: selectedEvent.id, title: selectedEvent.title, description: selectedEvent.description },
                      )
                    }
                  >
                    Ask Assistant to Draft Email
                  </button>
                  <button
                    type="button"
                    className={styles.ghostButton}
                    onClick={() =>
                      openAssistantContext(
                        `Create a prep task for this calendar event: ${selectedEvent.title}. Make it a high-priority reminder before the meeting.`,
                        { route: '/tasks', event_id: selectedEvent.id, title: selectedEvent.title, description: selectedEvent.description },
                      )
                    }
                  >
                    Create Prep Task
                  </button>
                  {selectedEvent.deletable ? (
                    <button
                      type="button"
                      className={styles.deleteButton}
                      onClick={() => deleteEvent(selectedEvent.id, selectedEvent.title)}
                      disabled={deletingEventId === selectedEvent.id}
                    >
                      {deletingEventId === selectedEvent.id ? 'Deleting...' : 'Delete Event'}
                    </button>
                  ) : null}
                </div>
              </div>
            ) : (
              <div className={styles.modeCard}>
                <strong>Focused scheduler</strong>
                <p>Select an item from the agenda or click a day in the month grid to bring the right-side detail panel into focus.</p>
              </div>
            )}
            {error ? <div className={styles.empty}>Calendar data warning: {error}</div> : null}
          </section>
        </aside>
      </section>
    </main>
  );
}

