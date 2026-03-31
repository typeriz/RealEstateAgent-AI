'use client';

import { useEffect, useMemo, useState } from 'react';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { consumeAssistantWorkflow } from '@/lib/assistantWorkflow';
import { fetchJson, sendJson } from '@/lib/api';
import type { LeadSummary, TaskItem } from '@/types/dashboard';

import styles from './page.module.css';

type CalendarEvent = {
  id: string;
  title: string;
  timeLabel: string;
  kind: 'task' | 'followup';
  owner: string;
  description: string;
  date: Date;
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

function startOfMonth(value: Date) {
  return new Date(value.getFullYear(), value.getMonth(), 1);
}

function sameDay(left: Date, right: Date) {
  return left.getFullYear() === right.getFullYear() && left.getMonth() === right.getMonth() && left.getDate() === right.getDate();
}

function normalizeDate(value?: string | null) {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

function toLocalInputValue(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function openAssistantContext(prompt: string, context?: Record<string, unknown>) {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt, context: context || { route: '/calendar' } } }));
}

export default function CalendarPage() {
  const [monthCursor, setMonthCursor] = useState(() => startOfMonth(new Date()));
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [externalCalendar, setExternalCalendar] = useState<ExternalCalendarPayload | null>(null);
  const [composerOpen, setComposerOpen] = useState(false);
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);
  const [busy, setBusy] = useState<'create' | null>(null);
  const [deletingEventId, setDeletingEventId] = useState<string | null>(null);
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
      setForm({
        title: workflow.title || '',
        starts_at: workflow.starts_at ? toLocalInputValue(new Date(workflow.starts_at)) : toLocalInputValue(new Date()),
        ends_at: workflow.ends_at ? toLocalInputValue(new Date(workflow.ends_at)) : toLocalInputValue(new Date(Date.now() + 60 * 60 * 1000)),
        location: workflow.location || '',
        description: workflow.description || '',
      });
      return;
    }
    if (eventId) {
      setSelectedEventId(eventId);
    }
  }, []);

  const events = useMemo<CalendarEvent[]>(() => {
    if (externalCalendar?.events?.length) {
      return externalCalendar.events
        .reduce<CalendarEvent[]>((collection, item, index) => {
          const date = normalizeDate(item.starts_at);
          if (date) {
            collection.push({
              id: item.id || `external-event-${index}`,
              title: item.title || 'Untitled event',
              timeLabel: date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }),
              kind: 'followup',
              owner: externalCalendar.provider || 'calendar',
              description: item.location || externalCalendar.account_email || 'Connected calendar event',
              date,
              webLink: item.web_link,
              deletable: true,
            });
          }
          return collection;
        }, [])
        .sort((a, b) => a.date.getTime() - b.date.getTime());
    }

    const taskEvents = tasks.reduce<CalendarEvent[]>((collection, task) => {
      const date = normalizeDate(task.due_date);
      if (date) {
        collection.push({
          id: `task-${task.id}`,
          title: task.title,
          timeLabel: date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }),
          kind: 'task',
          owner: task.related_entity_type,
          description: task.notes || `${task.priority} priority ${task.related_entity_type} task`,
          date,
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
          timeLabel: date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }),
          kind: 'followup',
          owner: lead.stage,
          description: lead.next_best_action || lead.property_address || 'Lead follow-up',
          date,
          webLink: null,
          deletable: false,
        });
      }
      return collection;
    }, []);

    return [...taskEvents, ...followups].sort((a, b) => a.date.getTime() - b.date.getTime());
  }, [externalCalendar, leads, tasks]);

  const monthLabel = monthCursor.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
  const monthStart = startOfMonth(monthCursor);
  const gridStart = new Date(monthStart);
  gridStart.setDate(monthStart.getDate() - monthStart.getDay());

  const days = Array.from({ length: 42 }, (_, index) => {
    const date = new Date(gridStart);
    date.setDate(gridStart.getDate() + index);
    const items = events.filter((event) => sameDay(event.date, date));
    return { date, items };
  });

  const today = new Date();
  const agenda = events.filter((event) => sameDay(event.date, today) || event.date > today).slice(0, 8);
  const selectedEvent = events.find((event) => event.id === selectedEventId) || null;
  const connectedProvider = externalCalendar?.provider || null;

  async function createEvent() {
    setBusy('create');
    try {
      const created = await sendJson<CalendarCreateResponse>('/integrations/calendar/events', form);
      await loadCalendarData();
      setSelectedEventId(created.event.id || null);
      setComposerOpen(false);
      notifySuccess(`Event created via ${created.provider}.`);
    } catch (createError) {
      notifyError(createError instanceof Error ? createError.message : 'Unable to create event.');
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

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>Calendar</div>
          <h1 className={styles.title}>Operate your day like a desktop scheduler, not a loose checklist.</h1>
          <p className={styles.subtitle}>
            Tasks, lead follow-ups, and provider-backed calendar events now land on one surface so the command center feels like a real operating system.
          </p>
        </div>
        <div className={styles.heroStats}>
          <div className={styles.stat}>
            <span>Today</span>
            <strong>{events.filter((event) => sameDay(event.date, today)).length} events</strong>
          </div>
          <div className={styles.stat}>
            <span>This month</span>
            <strong>{events.filter((event) => event.date.getMonth() === monthCursor.getMonth() && event.date.getFullYear() === monthCursor.getFullYear()).length} scheduled</strong>
          </div>
        </div>
      </section>

      <section className={styles.statusStrip}>
        <div className={styles.statusCard}>
          <span>Connected calendar</span>
          <strong>{connectedProvider ? `${connectedProvider} sync active` : 'No provider connected'}</strong>
          <p>{externalCalendar?.account_email || 'Connect Gmail or Outlook to sync live calendar events alongside assistant-created entries.'}</p>
        </div>
        <div className={styles.statusCard}>
          <span>Agenda quality</span>
          <strong>{agenda.length} near-term items</strong>
          <p>Use the schedule panel to keep events, task due dates, and lead follow-ups in one timeline.</p>
        </div>
      </section>

      <section className={styles.shell}>
        <article className={styles.calendarPanel}>
            <div className={styles.panelHeader}>
              <div>
                <h2>{monthLabel}</h2>
                <span>Task due dates, follow-ups, and live calendar events</span>
                {externalCalendar?.account_email ? <span>Connected: {externalCalendar.account_email}</span> : null}
            </div>
            <div className={styles.navRow}>
              <button type="button" className={styles.ghostButton} onClick={() => setMonthCursor((current) => new Date(current.getFullYear(), current.getMonth() - 1, 1))}>Prev</button>
              <button type="button" className={styles.primaryButton} onClick={() => setMonthCursor(startOfMonth(new Date()))}>Today</button>
              <button type="button" className={styles.ghostButton} onClick={() => setMonthCursor((current) => new Date(current.getFullYear(), current.getMonth() + 1, 1))}>Next</button>
            </div>
          </div>

          <div className={styles.weekdays}>
            {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((label) => (
              <div key={label}>{label}</div>
            ))}
          </div>

          <div className={styles.grid}>
            {days.map(({ date, items }) => {
              const inMonth = date.getMonth() === monthCursor.getMonth();
              const isToday = sameDay(date, today);
              return (
                <div key={date.toISOString()} className={`${styles.day} ${inMonth ? '' : styles.dayMuted} ${isToday ? styles.dayToday : ''}`}>
                  <div className={styles.dayNumber}>{date.getDate()}</div>
                  <div className={styles.dayEvents}>
                    {items.slice(0, 3).map((item) => (
                      <button key={item.id} type="button" className={`${styles.eventChip} ${item.kind === 'task' ? styles.eventTask : styles.eventFollowup}`} onClick={() => setSelectedEventId(item.id)}>
                        <span>{item.timeLabel}</span>
                        <strong>{item.title}</strong>
                        <div className={styles.eventMeta}>
                          <span className={styles.eventTag}>{item.kind === 'task' ? 'Task' : 'Follow-up'}</span>
                          <span className={styles.eventOwner}>{item.owner || 'Calendar'}</span>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </article>

        <aside className={styles.sidebar}>
          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <div>
                <h2>Agenda</h2>
                <span>Next scheduled items</span>
              </div>
              <button type="button" className={styles.primaryButton} onClick={() => setComposerOpen(true)}>New Event</button>
            </div>
            <div className={styles.agendaList}>
              {agenda.length ? agenda.map((item) => (
                <article key={item.id} className={styles.agendaItem}>
                  <div className={styles.agendaTime}>{item.timeLabel}</div>
                  <div className={styles.agendaBody}>
                    <div className={styles.agendaTitle}>{item.title}</div>
                    <div className={styles.agendaMeta}>{item.description}</div>
                    <div className={styles.agendaActions}>
                      {item.webLink ? <a href={item.webLink} target="_blank" rel="noreferrer" className={styles.agendaLink}>Open event</a> : null}
                      {item.deletable ? (
                        <button
                          type="button"
                          className={styles.deleteButton}
                          onClick={() => deleteEvent(item.id, item.title)}
                          disabled={deletingEventId === item.id}
                          aria-label={`Delete ${item.title}`}
                        >
                          {deletingEventId === item.id ? 'Deleting...' : 'Delete'}
                        </button>
                      ) : null}
                    </div>
                  </div>
                </article>
              )) : <div className={styles.empty}>No scheduled work found yet.</div>}
            </div>
          </section>

          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <div>
                <h2>{composerOpen ? 'Create Event' : 'Selected Event'}</h2>
                <span>{composerOpen ? 'Provider-backed event creation' : 'Calendar detail'}</span>
              </div>
            </div>
            {composerOpen ? (
              <div className={styles.modeCard}>
                <input className={styles.input} value={form.title} onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))} placeholder="Showing appointment" />
                <input className={styles.input} type="datetime-local" value={form.starts_at} onChange={(event) => setForm((current) => ({ ...current, starts_at: event.target.value }))} />
                <input className={styles.input} type="datetime-local" value={form.ends_at} onChange={(event) => setForm((current) => ({ ...current, ends_at: event.target.value }))} />
                <input className={styles.input} value={form.location} onChange={(event) => setForm((current) => ({ ...current, location: event.target.value }))} placeholder="Location" />
                <textarea className={styles.input} value={form.description} onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))} placeholder="Description" />
                <div className={styles.navRow}>
                  <button type="button" className={styles.primaryButton} onClick={createEvent} disabled={busy === 'create' || !form.title.trim()}>
                    {busy === 'create' ? 'Creating...' : 'Create Event'}
                  </button>
                  <button type="button" className={styles.ghostButton} onClick={() => setComposerOpen(false)}>Close</button>
                </div>
              </div>
            ) : selectedEvent ? (
              <div className={styles.modeCard}>
                <strong>{selectedEvent.title}</strong>
                <p>{selectedEvent.description}</p>
                <p>{selectedEvent.date.toLocaleString()}</p>
                {selectedEvent.webLink ? <a href={selectedEvent.webLink} target="_blank" rel="noreferrer" className={styles.agendaLink}>Open provider event</a> : null}
                <div className={styles.eventActions}>
                  <button
                    type="button"
                    className={styles.primaryButton}
                    onClick={() =>
                      openAssistantContext(
                        `Draft a follow-up email for this calendar item: ${selectedEvent.title}. Include the date/time ${selectedEvent.date.toLocaleString()} and keep it client-facing.`,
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
                <strong>Focused day</strong>
                <p>Use this screen as the system calendar while the rest of the app stays task, pipeline, and inbox driven.</p>
              </div>
            )}
            {error ? <div className={styles.empty}>Calendar data warning: {error}</div> : null}
          </section>
        </aside>
      </section>
    </main>
  );
}
