'use client';

import Link from 'next/link';
import { KeyboardEvent, useEffect, useMemo, useState } from 'react';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { consumeAssistantWorkflow } from '@/lib/assistantWorkflow';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import type { TaskItem, TaskPriority, TaskStatus } from '@/types/dashboard';

import styles from './page.module.css';

type EntityType = 'listing' | 'lead' | 'pipeline';
type TaskQueue = 'today' | 'overdue' | 'in_progress' | 'waiting' | 'completed' | 'all';
type PriorityFilter = 'all' | TaskPriority;
type ReviewFilter = 'all' | TaskItem['review_state'];
type RecurrenceFilter = 'all' | TaskItem['recurring_rule'];
type TaskWorkspaceMode = 'detail' | 'create';

const queueDefinitions: Array<{ id: TaskQueue; label: string; description: string }> = [
  { id: 'today', label: 'Today', description: 'Due before the day closes.' },
  { id: 'overdue', label: 'Overdue', description: 'Past due and still unresolved.' },
  { id: 'in_progress', label: 'In Progress', description: 'Already moving.' },
  { id: 'waiting', label: 'Waiting', description: 'Blocked on review or response.' },
  { id: 'completed', label: 'Completed', description: 'Recently resolved.' },
  { id: 'all', label: 'All', description: 'Everything across leads, listings, and pipeline.' },
];

function defaultDueDate() {
  const date = new Date(Date.now() + 24 * 60 * 60 * 1000);
  const timezoneOffset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - timezoneOffset).toISOString().slice(0, 16);
}

function emptyTaskForm() {
  return {
    title: '',
    dueDate: defaultDueDate(),
    priority: 'medium' as TaskPriority,
    reviewState: 'new' as TaskItem['review_state'],
    recurringRule: 'none' as TaskItem['recurring_rule'],
    relatedEntityType: 'lead' as EntityType,
    relatedEntityId: '',
    notes: '',
  };
}

function toDateTimeLocal(isoValue: string) {
  const date = new Date(isoValue);
  const timezoneOffset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - timezoneOffset).toISOString().slice(0, 16);
}

function statusLabel(status: TaskStatus) {
  if (status === 'in_progress') return 'In Progress';
  if (status === 'completed') return 'Completed';
  return 'Open';
}

function humanizeEntity(entity: EntityType) {
  if (entity === 'listing') return 'Listing';
  if (entity === 'pipeline') return 'Pipeline';
  return 'Lead';
}

function humanizeReviewState(reviewState: TaskItem['review_state']) {
  if (reviewState === 'reviewed') return 'Reviewed';
  if (reviewState === 'waiting') return 'Waiting';
  return 'New';
}

function humanizeRecurringRule(rule: TaskItem['recurring_rule']) {
  if (rule === 'sla_followup') return 'SLA follow-up';
  if (rule === 'none') return 'No recurrence';
  return `${rule.charAt(0).toUpperCase()}${rule.slice(1)}`;
}

function priorityLabel(priority: TaskPriority) {
  return `${priority.charAt(0).toUpperCase()}${priority.slice(1)} priority`;
}

function taskPath(task: TaskItem) {
  if (task.related_entity_type === 'lead' && task.related_entity_id) return `/leads/${task.related_entity_id}`;
  if (task.related_entity_type === 'listing' && task.related_entity_id) return `/listings/${task.related_entity_id}`;
  if (task.related_entity_type === 'pipeline') return '/pipeline';
  return null;
}

function taskOriginPath(task: TaskItem) {
  const originPath = (task.origin_action_path || '').trim();
  if (!originPath) return null;
  if (originPath === '/assistant' || originPath.startsWith('/assistant?') || originPath.startsWith('/assistant/')) {
    return '/command-center';
  }
  return originPath;
}

function normalizeTask(task: TaskItem): TaskItem {
  return {
    ...task,
    origin_action_path: taskOriginPath(task),
  };
}

function startOfLocalDay(value: Date) {
  const date = new Date(value);
  date.setHours(0, 0, 0, 0);
  return date;
}

function endOfLocalDay(value: Date) {
  const date = startOfLocalDay(value);
  date.setDate(date.getDate() + 1);
  return date;
}

function queueMatchesTask(task: TaskItem, queue: TaskQueue, now: Date) {
  const dueDate = new Date(task.due_date);
  const startOfToday = startOfLocalDay(now);
  const endOfToday = endOfLocalDay(now);

  if (queue === 'today') {
    return task.status !== 'completed' && dueDate >= startOfToday && dueDate < endOfToday;
  }
  if (queue === 'overdue') {
    return task.status !== 'completed' && dueDate < now;
  }
  if (queue === 'in_progress') {
    return task.status === 'in_progress';
  }
  if (queue === 'waiting') {
    return task.status !== 'completed' && task.review_state === 'waiting';
  }
  if (queue === 'completed') {
    return task.status === 'completed';
  }
  return true;
}

function buildSupportLine(task: TaskItem) {
  const parts = [`${humanizeEntity(task.related_entity_type)}${task.related_entity_id ? ` #${task.related_entity_id}` : ''}`];
  if (task.origin_title) {
    parts.push(`From ${task.origin_title}`);
  } else if (task.origin_type) {
    parts.push(`From ${task.origin_type.replace(/_/g, ' ')}`);
  }
  return parts.join(' • ');
}

function formatDueLabel(task: TaskItem, now: Date) {
  const dueDate = new Date(task.due_date);
  const startOfToday = startOfLocalDay(now);
  const endOfToday = endOfLocalDay(now);
  const startOfTomorrow = endOfLocalDay(now);
  const endOfTomorrow = endOfLocalDay(startOfTomorrow);
  const timeLabel = dueDate.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  const dateLabel = dueDate.toLocaleDateString([], { month: 'short', day: 'numeric' });

  if (task.status !== 'completed' && dueDate < now) {
    return `Overdue • ${dateLabel}, ${timeLabel}`;
  }
  if (dueDate >= startOfToday && dueDate < endOfToday) {
    return `Today • ${timeLabel}`;
  }
  if (dueDate >= startOfTomorrow && dueDate < endOfTomorrow) {
    return `Tomorrow • ${timeLabel}`;
  }
  return `${dateLabel} • ${timeLabel}`;
}

function formatDetailDueLabel(task: TaskItem) {
  return new Date(task.due_date).toLocaleString([], {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

function handleTaskRowKeyDown(event: KeyboardEvent<HTMLElement>, onOpen: () => void) {
  if (event.currentTarget !== event.target) return;
  if (event.key !== 'Enter' && event.key !== ' ') return;
  event.preventDefault();
  onOpen();
}

export default function TasksPage() {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(null);
  const [selectedTaskIds, setSelectedTaskIds] = useState<number[]>([]);
  const [activeTaskQueue, setActiveTaskQueue] = useState<TaskQueue>('today');
  const [taskWorkspaceMode, setTaskWorkspaceMode] = useState<TaskWorkspaceMode>('detail');
  const [priorityFilter, setPriorityFilter] = useState<PriorityFilter>('all');
  const [entityFilter, setEntityFilter] = useState<'all' | EntityType>('all');
  const [reviewFilter, setReviewFilter] = useState<ReviewFilter>('all');
  const [recurrenceFilter, setRecurrenceFilter] = useState<RecurrenceFilter>('all');
  const [showMoreFilters, setShowMoreFilters] = useState(false);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [form, setForm] = useState(emptyTaskForm);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  async function loadTasks(preferredTaskId?: number | null) {
    const data = await fetchJson<TaskItem[]>('/tasks');
    setTasks(data.map(normalizeTask));
    if (preferredTaskId) {
      setSelectedTaskId(preferredTaskId);
    }
  }

  useEffect(() => {
    loadTasks()
      .catch((error: Error) => notifyError(error.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const taskIdParam = params.get('task');
    const workflow = consumeAssistantWorkflow();

    if (workflow?.type === 'task.edit') {
      setSelectedTaskId(workflow.task_id);
      setActiveTaskQueue('all');
      setTaskWorkspaceMode('detail');
      return;
    }
    if (workflow?.type === 'task.create') {
      setForm((current) => ({
        ...current,
        title: workflow.title || current.title,
        dueDate: workflow.due_date ? toDateTimeLocal(workflow.due_date) : current.dueDate,
        priority: workflow.priority || current.priority,
        relatedEntityType: workflow.related_entity_type || current.relatedEntityType,
        relatedEntityId: workflow.related_entity_id ? String(workflow.related_entity_id) : current.relatedEntityId,
        notes: workflow.notes || current.notes,
      }));
      setTaskWorkspaceMode('create');
      return;
    }
    if (taskIdParam) {
      setSelectedTaskId(Number(taskIdParam));
      setActiveTaskQueue('all');
      setTaskWorkspaceMode('detail');
    }
  }, []);

  const filteredUniverse = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return tasks.filter((task) => {
      const matchesPriority = priorityFilter === 'all' || task.priority === priorityFilter;
      const matchesEntity = entityFilter === 'all' || task.related_entity_type === entityFilter;
      const matchesReview = reviewFilter === 'all' || task.review_state === reviewFilter;
      const matchesRecurrence = recurrenceFilter === 'all' || task.recurring_rule === recurrenceFilter;
      const matchesSearch =
        !needle ||
        `${task.title} ${task.notes ?? ''} ${task.related_entity_type} ${task.related_entity_id ?? ''} ${task.origin_title ?? ''}`
          .toLowerCase()
          .includes(needle);
      return matchesPriority && matchesEntity && matchesReview && matchesRecurrence && matchesSearch;
    });
  }, [entityFilter, priorityFilter, recurrenceFilter, reviewFilter, search, tasks]);

  const queueCounts = useMemo(() => {
    const now = new Date();
    return queueDefinitions.reduce<Record<TaskQueue, number>>(
      (accumulator, queue) => {
        accumulator[queue.id] = filteredUniverse.filter((task) => queueMatchesTask(task, queue.id, now)).length;
        return accumulator;
      },
      {
        today: 0,
        overdue: 0,
        in_progress: 0,
        waiting: 0,
        completed: 0,
        all: 0,
      },
    );
  }, [filteredUniverse]);

  const visible = useMemo(() => {
    const now = new Date();
    return [...filteredUniverse]
      .filter((task) => queueMatchesTask(task, activeTaskQueue, now))
      .sort((left, right) => {
        if (activeTaskQueue === 'completed') {
          return new Date(right.due_date).getTime() - new Date(left.due_date).getTime();
        }
        return new Date(left.due_date).getTime() - new Date(right.due_date).getTime();
      });
  }, [activeTaskQueue, filteredUniverse]);

  const selectedTask = useMemo(
    () => tasks.find((task) => task.id === selectedTaskId) ?? null,
    [selectedTaskId, tasks],
  );

  const activeQueueDefinition = queueDefinitions.find((queue) => queue.id === activeTaskQueue) ?? queueDefinitions[0];
  const hasSecondaryFilters =
    priorityFilter !== 'all' || entityFilter !== 'all' || reviewFilter !== 'all' || recurrenceFilter !== 'all';

  useEffect(() => {
    setSelectedTaskIds((current) => current.filter((taskId) => visible.some((task) => task.id === taskId)));
  }, [visible]);

  useEffect(() => {
    if (taskWorkspaceMode === 'create') return;
    if (!visible.length) {
      setSelectedTaskId(null);
      return;
    }
    if (!selectedTaskId || !visible.some((task) => task.id === selectedTaskId)) {
      setSelectedTaskId(visible[0].id);
    }
  }, [selectedTaskId, taskWorkspaceMode, visible]);

  function openCreateMode() {
    setForm(emptyTaskForm());
    setTaskWorkspaceMode('create');
  }

  function openTask(taskId: number) {
    setSelectedTaskId(taskId);
    setTaskWorkspaceMode('detail');
  }

  function updateSelectedTask(patch: Partial<TaskItem>) {
    if (!selectedTask) return;
    setTasks((current) => current.map((task) => (task.id === selectedTask.id ? { ...task, ...patch } : task)));
  }

  async function createTask() {
    if (!form.title.trim() || !form.dueDate) {
      notifyError('Task title and due date are required.');
      return;
    }

    setSavingId('create');
    try {
      const created = await sendJson<TaskItem>('/tasks', {
        title: form.title.trim(),
        due_date: new Date(form.dueDate).toISOString(),
        priority: form.priority,
        status: 'open',
        review_state: form.reviewState,
        recurring_rule: form.recurringRule,
        related_entity_type: form.relatedEntityType,
        related_entity_id: form.relatedEntityId ? Number(form.relatedEntityId) : null,
        notes: form.notes.trim() || null,
      });
      setForm(emptyTaskForm());
      setActiveTaskQueue('all');
      setTaskWorkspaceMode('detail');
      await loadTasks(created?.id ?? null);
      notifySuccess('Task created.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to create task.');
    } finally {
      setSavingId(null);
    }
  }

  async function saveSelectedTask() {
    if (!selectedTask) return;
    setSavingId(`edit-${selectedTask.id}`);
    try {
      await updateJson(`/tasks/${selectedTask.id}`, {
        title: selectedTask.title,
        due_date: selectedTask.due_date,
        priority: selectedTask.priority,
        status: selectedTask.status,
        review_state: selectedTask.review_state,
        recurring_rule: selectedTask.recurring_rule,
        related_entity_type: selectedTask.related_entity_type,
        related_entity_id: selectedTask.related_entity_id,
        origin_type: selectedTask.origin_type,
        origin_id: selectedTask.origin_id,
        origin_title: selectedTask.origin_title,
        origin_action_path: taskOriginPath(selectedTask),
        notes: selectedTask.notes,
      });
      await loadTasks(selectedTask.id);
      notifySuccess('Task updated.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to save task.');
    } finally {
      setSavingId(null);
    }
  }

  async function updateTaskStatus(task: TaskItem, nextStatus: TaskStatus) {
    setSavingId(`status-${task.id}`);
    try {
      await updateJson(`/tasks/${task.id}`, { status: nextStatus });
      await loadTasks(task.id);
      notifySuccess(
        `Task ${nextStatus === 'completed' ? 'completed' : nextStatus === 'in_progress' ? 'set in progress' : 'reopened'}.`,
      );
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update task.');
    } finally {
      setSavingId(null);
    }
  }

  async function deleteTask(taskId: number) {
    setSavingId(`delete-${taskId}`);
    try {
      await fetchJson(`/tasks/${taskId}`, { method: 'DELETE' });
      setSelectedTaskIds((current) => current.filter((value) => value !== taskId));
      if (selectedTaskId === taskId) {
        setSelectedTaskId(null);
      }
      await loadTasks();
      notifySuccess('Task deleted.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to delete task.');
    } finally {
      setSavingId(null);
    }
  }

  async function batchUpdateTasks(payload: { status?: TaskStatus; review_state?: TaskItem['review_state']; snooze_hours?: number }) {
    if (selectedTaskIds.length === 0) {
      notifyError('Select at least one task first.');
      return;
    }
    setSavingId('batch');
    try {
      await sendJson('/tasks/batch-update', {
        task_ids: selectedTaskIds,
        ...payload,
      });
      await loadTasks();
      setSelectedTaskIds([]);
      notifySuccess('Batch update applied.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update selected tasks.');
    } finally {
      setSavingId(null);
    }
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.workspaceBar}>
        <div className={styles.titleBlock}>
          <div className={styles.eyebrow}>Tasks</div>
          <h1 className={styles.title}>Task queue</h1>
        </div>
        <input
          className={styles.searchInput}
          placeholder="Search tasks, notes, origin, or entity"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <div className={styles.workspaceActions}>
          <button type="button" className={styles.buttonPrimary} onClick={openCreateMode}>
            New Task
          </button>
        </div>
      </section>

      <section className={styles.workspaceLayout}>
        <aside className={styles.navigationRail}>
          <section className={styles.surfaceCard}>
            <div className={styles.panelHeader}>
              <div>
                <div className={styles.panelEyebrow}>Queues</div>
                <h2 className={styles.panelTitle}>Task navigation</h2>
              </div>
            </div>
            <div className={styles.queueList}>
              {queueDefinitions.map((queue) => (
                <button
                  key={queue.id}
                  type="button"
                  aria-label={queue.label}
                  aria-pressed={activeTaskQueue === queue.id}
                  className={activeTaskQueue === queue.id ? styles.queueButtonActive : styles.queueButton}
                  onClick={() => {
                    setActiveTaskQueue(queue.id);
                    setTaskWorkspaceMode('detail');
                  }}
                >
                  <div className={styles.queueButtonCopy}>
                    <span className={styles.queueLabel}>{queue.label}</span>
                    <span className={styles.queueHint}>{queue.description}</span>
                  </div>
                  <span className={styles.queueCount}>{queueCounts[queue.id]}</span>
                </button>
              ))}
            </div>
          </section>

          <section className={styles.surfaceCard}>
            <div className={styles.panelHeaderCompact}>
              <div>
                <div className={styles.panelEyebrow}>Utilities</div>
                <h2 className={styles.panelTitle}>More Filters</h2>
              </div>
              <button
                type="button"
                className={styles.buttonSecondary}
                aria-expanded={showMoreFilters}
                aria-label="More Filters"
                onClick={() => setShowMoreFilters((current) => !current)}
              >
                {showMoreFilters ? 'Hide' : 'Show'}
              </button>
            </div>
            {showMoreFilters ? (
              <div className={styles.filterStack}>
                <div className={styles.fieldGroup}>
                  <label className={styles.fieldLabel}>Priority</label>
                  <select aria-label="Priority" className={styles.select} value={priorityFilter} onChange={(event) => setPriorityFilter(event.target.value as PriorityFilter)}>
                    <option value="all">All priorities</option>
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                  </select>
                </div>
                <div className={styles.fieldGroup}>
                  <label className={styles.fieldLabel}>Entity</label>
                  <select aria-label="Entity" className={styles.select} value={entityFilter} onChange={(event) => setEntityFilter(event.target.value as 'all' | EntityType)}>
                    <option value="all">All entities</option>
                    <option value="lead">Lead</option>
                    <option value="listing">Listing</option>
                    <option value="pipeline">Pipeline</option>
                  </select>
                </div>
                <div className={styles.fieldGroup}>
                  <label className={styles.fieldLabel}>Review state</label>
                  <select aria-label="Review state" className={styles.select} value={reviewFilter} onChange={(event) => setReviewFilter(event.target.value as ReviewFilter)}>
                    <option value="all">All review states</option>
                    <option value="new">New</option>
                    <option value="reviewed">Reviewed</option>
                    <option value="waiting">Waiting</option>
                  </select>
                </div>
                <div className={styles.fieldGroup}>
                  <label className={styles.fieldLabel}>Recurrence</label>
                  <select aria-label="Recurrence" className={styles.select} value={recurrenceFilter} onChange={(event) => setRecurrenceFilter(event.target.value as RecurrenceFilter)}>
                    <option value="all">All recurrence</option>
                    <option value="none">No recurrence</option>
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                    <option value="monthly">Monthly</option>
                    <option value="sla_followup">SLA follow-up</option>
                  </select>
                </div>
              </div>
            ) : (
              <p className={styles.utilityCopy}>
                {hasSecondaryFilters ? 'Secondary filters are active.' : 'Priority, entity, review, and recurrence stay tucked away until needed.'}
              </p>
            )}
          </section>
        </aside>

        <section className={styles.queuePanel}>
          <section className={styles.surfaceCard}>
            <div className={styles.panelHeader}>
              <div>
                <div className={styles.panelEyebrow}>Task Queue</div>
                <div className={styles.queueSummaryRow}>
                  <h2 className={styles.panelTitle}>{activeQueueDefinition.label}</h2>
                  <span className={styles.panelCount}>{visible.length} visible</span>
                </div>
                <p className={styles.panelDescription}>{activeQueueDefinition.description}</p>
              </div>
            </div>

            {selectedTaskIds.length > 0 ? (
              <div className={styles.selectionBar}>
                <span>{selectedTaskIds.length} selected</span>
                <div className={styles.selectionActions}>
                  <button type="button" className={styles.buttonSecondary} onClick={() => batchUpdateTasks({ status: 'completed', review_state: 'reviewed' })} disabled={savingId === 'batch'}>
                    Batch Complete
                  </button>
                  <button type="button" className={styles.buttonSecondary} onClick={() => batchUpdateTasks({ snooze_hours: 24 })} disabled={savingId === 'batch'}>
                    Snooze 1 Day
                  </button>
                  <button type="button" className={styles.buttonSecondary} onClick={() => batchUpdateTasks({ review_state: 'reviewed' })} disabled={savingId === 'batch'}>
                    Mark Reviewed
                  </button>
                </div>
              </div>
            ) : null}

            {loading ? (
              <div className={styles.emptyState}>Loading tasks...</div>
            ) : visible.length ? (
              <div className={styles.taskList}>
                {visible.map((task) => {
                  const isSelected = selectedTaskId === task.id && taskWorkspaceMode === 'detail';
                  const isUrgent = task.status !== 'completed' && new Date(task.due_date) < new Date();
                  return (
                    <article
                      key={task.id}
                      className={isSelected ? `${styles.taskRow} ${styles.taskRowActive}` : styles.taskRow}
                      role="button"
                      tabIndex={0}
                      aria-label={`Open details for ${task.title}`}
                      onClick={() => openTask(task.id)}
                      onKeyDown={(event) => handleTaskRowKeyDown(event, () => openTask(task.id))}
                    >
                      <div className={styles.taskRowHeader}>
                        <label className={styles.checkboxRow} onClick={(event) => event.stopPropagation()}>
                          <input
                            type="checkbox"
                            aria-label={`Select ${task.title}`}
                            checked={selectedTaskIds.includes(task.id)}
                            onChange={(event) =>
                              setSelectedTaskIds((current) =>
                                event.target.checked ? [...current, task.id] : current.filter((value) => value !== task.id),
                              )
                            }
                          />
                        </label>
                        <div className={styles.taskHeadline}>
                          <div className={styles.taskTitleRow}>
                            <h3 className={styles.taskTitle}>{task.title}</h3>
                            <span className={isUrgent ? styles.dueLabelUrgent : styles.dueLabel}>{formatDueLabel(task, new Date())}</span>
                          </div>
                          <div className={styles.taskSupportLine}>{buildSupportLine(task)}</div>
                        </div>
                        <span
                          className={`${styles.statusChip} ${
                            task.status === 'completed'
                              ? styles.statusChipCompleted
                              : task.status === 'in_progress'
                                ? styles.statusChipInProgress
                                : styles.statusChipOpen
                          }`}
                        >
                          {statusLabel(task.status)}
                        </span>
                      </div>

                      <div className={styles.taskMetaRow}>
                        <span className={styles.metaChip}>{priorityLabel(task.priority)}</span>
                        <span className={styles.metaChip}>{humanizeReviewState(task.review_state)}</span>
                        {task.recurring_rule !== 'none' ? <span className={styles.metaChip}>{humanizeRecurringRule(task.recurring_rule)}</span> : null}
                      </div>

                      <p className={styles.notesPreview}>{task.notes || 'No notes yet.'}</p>

                      <div className={styles.rowActions}>
                        {taskOriginPath(task) ? (
                          <Link href={taskOriginPath(task) || '#'} className={styles.buttonSecondary} onClick={(event) => event.stopPropagation()}>
                            Open Origin
                          </Link>
                        ) : null}
                        {taskPath(task) ? (
                          <Link href={taskPath(task) || '#'} className={styles.buttonSecondary} onClick={(event) => event.stopPropagation()}>
                            Open Record
                          </Link>
                        ) : null}
                        {task.status === 'open' ? (
                          <button
                            type="button"
                            className={styles.buttonSecondary}
                            onClick={(event) => {
                              event.stopPropagation();
                              void updateTaskStatus(task, 'in_progress');
                            }}
                            disabled={savingId === `status-${task.id}`}
                          >
                            Start
                          </button>
                        ) : null}
                        {task.status !== 'completed' ? (
                          <button
                            type="button"
                            className={styles.buttonPrimary}
                            onClick={(event) => {
                              event.stopPropagation();
                              void updateTaskStatus(task, 'completed');
                            }}
                            disabled={savingId === `status-${task.id}`}
                          >
                            Complete
                          </button>
                        ) : null}
                      </div>
                    </article>
                  );
                })}
              </div>
            ) : (
              <div className={styles.emptyState}>No tasks match the current queue. Adjust filters or create new work.</div>
            )}
          </section>
        </section>

        <aside className={styles.detailRail}>
          <section className={styles.surfaceCard}>
            {taskWorkspaceMode === 'create' ? (
              <>
                <div className={styles.panelHeaderCompact}>
                  <div>
                    <div className={styles.panelEyebrow}>New Task</div>
                    <h2 className={styles.panelTitle}>Create work without leaving the queue</h2>
                  </div>
                  <button type="button" className={styles.buttonSecondary} onClick={() => setTaskWorkspaceMode('detail')}>
                    Close
                  </button>
                </div>
                <div className={styles.formStack}>
                  <div className={styles.fieldGroup}>
                    <label className={styles.fieldLabel}>Task title</label>
                    <input aria-label="Task title" className={styles.input} placeholder="Confirm showing time with Jordan Avery" value={form.title} onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))} />
                  </div>
                  <div className={styles.formGrid}>
                    <div className={styles.fieldGroup}>
                      <label className={styles.fieldLabel}>Due</label>
                      <input aria-label="Due" className={styles.input} type="datetime-local" value={form.dueDate} onChange={(event) => setForm((current) => ({ ...current, dueDate: event.target.value }))} />
                    </div>
                    <div className={styles.fieldGroup}>
                      <label className={styles.fieldLabel}>Priority</label>
                      <select aria-label="Create priority" className={styles.select} value={form.priority} onChange={(event) => setForm((current) => ({ ...current, priority: event.target.value as TaskPriority }))}>
                        <option value="low">Low</option>
                        <option value="medium">Medium</option>
                        <option value="high">High</option>
                      </select>
                    </div>
                  </div>
                  <div className={styles.fieldGroup}>
                    <label className={styles.fieldLabel}>Notes</label>
                    <textarea aria-label="Notes" className={styles.textarea} placeholder="Context, owner notes, or promised next step" value={form.notes} onChange={(event) => setForm((current) => ({ ...current, notes: event.target.value }))} />
                  </div>
                  <details className={styles.advancedCard}>
                    <summary>Advanced details</summary>
                    <div className={styles.formGrid}>
                      <div className={styles.fieldGroup}>
                        <label className={styles.fieldLabel}>Review state</label>
                        <select aria-label="Create review state" className={styles.select} value={form.reviewState} onChange={(event) => setForm((current) => ({ ...current, reviewState: event.target.value as TaskItem['review_state'] }))}>
                          <option value="new">New</option>
                          <option value="reviewed">Reviewed</option>
                          <option value="waiting">Waiting</option>
                        </select>
                      </div>
                      <div className={styles.fieldGroup}>
                        <label className={styles.fieldLabel}>Recurrence</label>
                        <select aria-label="Create recurrence" className={styles.select} value={form.recurringRule} onChange={(event) => setForm((current) => ({ ...current, recurringRule: event.target.value as TaskItem['recurring_rule'] }))}>
                          <option value="none">No recurrence</option>
                          <option value="daily">Daily</option>
                          <option value="weekly">Weekly</option>
                          <option value="monthly">Monthly</option>
                        </select>
                      </div>
                      <div className={styles.fieldGroup}>
                        <label className={styles.fieldLabel}>Entity type</label>
                        <select aria-label="Create entity type" className={styles.select} value={form.relatedEntityType} onChange={(event) => setForm((current) => ({ ...current, relatedEntityType: event.target.value as EntityType }))}>
                          <option value="lead">Lead</option>
                          <option value="listing">Listing</option>
                          <option value="pipeline">Pipeline</option>
                        </select>
                      </div>
                      <div className={styles.fieldGroup}>
                        <label className={styles.fieldLabel}>Entity ID</label>
                        <input aria-label="Create entity ID" className={styles.input} placeholder="Optional related record" value={form.relatedEntityId} onChange={(event) => setForm((current) => ({ ...current, relatedEntityId: event.target.value }))} />
                      </div>
                    </div>
                  </details>
                  <div className={styles.toolbar}>
                    <button type="button" className={styles.buttonPrimary} onClick={createTask} disabled={savingId === 'create'}>
                      {savingId === 'create' ? 'Creating...' : 'Create Task'}
                    </button>
                  </div>
                </div>
              </>
            ) : selectedTask ? (
              <>
                <div className={styles.panelHeaderCompact}>
                  <div>
                    <div className={styles.panelEyebrow}>Task Details</div>
                    <h2 className={styles.panelTitle}>{selectedTask.title}</h2>
                    <p className={styles.panelDescription}>{formatDetailDueLabel(selectedTask)}</p>
                  </div>
                  <button type="button" className={styles.buttonSecondary} onClick={openCreateMode}>
                    Create Another Task
                  </button>
                </div>
                <div className={styles.formStack}>
                  <div className={styles.formGrid}>
                    <div className={styles.fieldGroup}>
                      <label className={styles.fieldLabel}>Title</label>
                      <input aria-label="Detail title" className={styles.input} value={selectedTask.title} onChange={(event) => updateSelectedTask({ title: event.target.value })} placeholder="Task title" />
                    </div>
                    <div className={styles.fieldGroup}>
                      <label className={styles.fieldLabel}>Due</label>
                      <input aria-label="Detail due" className={styles.input} type="datetime-local" value={toDateTimeLocal(selectedTask.due_date)} onChange={(event) => updateSelectedTask({ due_date: new Date(event.target.value).toISOString() })} />
                    </div>
                    <div className={styles.fieldGroup}>
                      <label className={styles.fieldLabel}>Priority</label>
                      <select aria-label="Detail priority" className={styles.select} value={selectedTask.priority} onChange={(event) => updateSelectedTask({ priority: event.target.value as TaskPriority })}>
                        <option value="low">Low</option>
                        <option value="medium">Medium</option>
                        <option value="high">High</option>
                      </select>
                    </div>
                    <div className={styles.fieldGroup}>
                      <label className={styles.fieldLabel}>Status</label>
                      <select aria-label="Detail status" className={styles.select} value={selectedTask.status} onChange={(event) => updateSelectedTask({ status: event.target.value as TaskStatus })}>
                        <option value="open">Open</option>
                        <option value="in_progress">In Progress</option>
                        <option value="completed">Completed</option>
                      </select>
                    </div>
                  </div>
                  <div className={styles.fieldGroup}>
                    <label className={styles.fieldLabel}>Notes</label>
                    <textarea aria-label="Detail notes" className={styles.textarea} value={selectedTask.notes || ''} onChange={(event) => updateSelectedTask({ notes: event.target.value })} placeholder="Task notes" />
                  </div>
                  <details className={styles.advancedCard}>
                    <summary>Advanced details</summary>
                    <div className={styles.formGrid}>
                      <div className={styles.fieldGroup}>
                        <label className={styles.fieldLabel}>Review state</label>
                        <select aria-label="Detail review state" className={styles.select} value={selectedTask.review_state} onChange={(event) => updateSelectedTask({ review_state: event.target.value as TaskItem['review_state'] })}>
                          <option value="new">New</option>
                          <option value="reviewed">Reviewed</option>
                          <option value="waiting">Waiting</option>
                        </select>
                      </div>
                      <div className={styles.fieldGroup}>
                        <label className={styles.fieldLabel}>Recurrence</label>
                        <select aria-label="Detail recurrence" className={styles.select} value={selectedTask.recurring_rule} onChange={(event) => updateSelectedTask({ recurring_rule: event.target.value as TaskItem['recurring_rule'] })}>
                          <option value="none">No recurrence</option>
                          <option value="daily">Daily</option>
                          <option value="weekly">Weekly</option>
                          <option value="monthly">Monthly</option>
                          <option value="sla_followup">SLA follow-up</option>
                        </select>
                      </div>
                      <div className={styles.fieldGroup}>
                        <label className={styles.fieldLabel}>Entity type</label>
                        <select aria-label="Detail entity type" className={styles.select} value={selectedTask.related_entity_type} onChange={(event) => updateSelectedTask({ related_entity_type: event.target.value as EntityType })}>
                          <option value="lead">Lead</option>
                          <option value="listing">Listing</option>
                          <option value="pipeline">Pipeline</option>
                        </select>
                      </div>
                      <div className={styles.fieldGroup}>
                        <label className={styles.fieldLabel}>Entity ID</label>
                        <input aria-label="Detail entity ID" className={styles.input} value={selectedTask.related_entity_id ?? ''} onChange={(event) => updateSelectedTask({ related_entity_id: event.target.value ? Number(event.target.value) : null })} placeholder="Optional related record" />
                      </div>
                    </div>
                  </details>
                  <div className={styles.secondaryLinks}>
                    {taskOriginPath(selectedTask) ? <Link href={taskOriginPath(selectedTask) || '#'} className={styles.buttonSecondary}>Open Origin</Link> : null}
                    {taskPath(selectedTask) ? <Link href={taskPath(selectedTask) || '#'} className={styles.buttonSecondary}>Open Related Record</Link> : null}
                  </div>
                  <div className={styles.toolbar}>
                    <button type="button" className={styles.buttonPrimary} onClick={saveSelectedTask} disabled={savingId === `edit-${selectedTask.id}`}>
                      {savingId === `edit-${selectedTask.id}` ? 'Saving...' : 'Save Task'}
                    </button>
                    {selectedTask.status === 'open' ? (
                      <button type="button" className={styles.buttonSecondary} onClick={() => void updateTaskStatus(selectedTask, 'in_progress')} disabled={savingId === `status-${selectedTask.id}`}>
                        Mark In Progress
                      </button>
                    ) : null}
                    {selectedTask.status !== 'completed' ? (
                      <button type="button" className={styles.buttonSecondary} onClick={() => void updateTaskStatus(selectedTask, 'completed')} disabled={savingId === `status-${selectedTask.id}`}>
                        Complete
                      </button>
                    ) : (
                      <button type="button" className={styles.buttonSecondary} onClick={() => void updateTaskStatus(selectedTask, 'open')} disabled={savingId === `status-${selectedTask.id}`}>
                        Reopen
                      </button>
                    )}
                    <button type="button" className={styles.buttonDanger} onClick={() => void deleteTask(selectedTask.id)} disabled={savingId === `delete-${selectedTask.id}`}>
                      Delete Task
                    </button>
                  </div>
                </div>
              </>
            ) : (
              <div className={styles.emptyDetailState}>
                <div className={styles.panelEyebrow}>Task Details</div>
                <h2 className={styles.panelTitle}>Select a task to review details</h2>
                <p className={styles.panelDescription}>Choose an item from the queue, or open New Task to create work without leaving the page.</p>
                <button type="button" className={styles.buttonPrimary} onClick={openCreateMode}>
                  New Task
                </button>
              </div>
            )}
          </section>
        </aside>
      </section>
    </main>
  );
}

