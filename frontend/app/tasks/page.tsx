'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { consumeAssistantWorkflow } from '@/lib/assistantWorkflow';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import type { TaskItem, TaskPriority, TaskStatus } from '@/types/dashboard';

import styles from './page.module.css';

type EntityType = 'listing' | 'lead' | 'pipeline';

function defaultDueDate() {
  const date = new Date(Date.now() + 24 * 60 * 60 * 1000);
  const timezoneOffset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - timezoneOffset).toISOString().slice(0, 16);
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

function taskPath(task: TaskItem) {
  if (task.related_entity_type === 'lead' && task.related_entity_id) return `/leads/${task.related_entity_id}`;
  if (task.related_entity_type === 'listing' && task.related_entity_id) return `/listings/${task.related_entity_id}`;
  if (task.related_entity_type === 'pipeline') return '/pipeline';
  return null;
}

export default function TasksPage() {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(null);
  const [selectedTaskIds, setSelectedTaskIds] = useState<number[]>([]);
  const [status, setStatus] = useState<'all' | TaskStatus>('all');
  const [entityFilter, setEntityFilter] = useState<'all' | EntityType>('all');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState<string | null>(null);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const [form, setForm] = useState({
    title: '',
    dueDate: defaultDueDate(),
    priority: 'medium' as TaskPriority,
    reviewState: 'new' as TaskItem['review_state'],
    recurringRule: 'none' as TaskItem['recurring_rule'],
    relatedEntityType: 'lead' as EntityType,
    relatedEntityId: '',
    notes: '',
  });

  async function loadTasks() {
    const data = await fetchJson<TaskItem[]>('/tasks');
    setTasks(data);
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
      return;
    }
    if (taskIdParam) {
      setSelectedTaskId(Number(taskIdParam));
    }
  }, []);

  useEffect(() => {
    if (!selectedTaskId && tasks[0]) {
      setSelectedTaskId(tasks[0].id);
      return;
    }
    if (selectedTaskId && !tasks.some((task) => task.id === selectedTaskId)) {
      setSelectedTaskId(tasks[0]?.id ?? null);
    }
  }, [selectedTaskId, tasks]);

  const visible = useMemo(() => {
    return [...tasks]
      .filter((task) => status === 'all' || task.status === status)
      .filter((task) => entityFilter === 'all' || task.related_entity_type === entityFilter)
      .filter((task) => {
        const needle = search.trim().toLowerCase();
        if (!needle) return true;
        return `${task.title} ${task.notes ?? ''} ${task.related_entity_type} ${task.related_entity_id ?? ''} ${task.origin_title ?? ''}`
          .toLowerCase()
          .includes(needle);
      })
      .sort((left, right) => new Date(left.due_date).getTime() - new Date(right.due_date).getTime());
  }, [entityFilter, search, status, tasks]);

  const selectedTask = useMemo(
    () => tasks.find((task) => task.id === selectedTaskId) ?? null,
    [selectedTaskId, tasks],
  );

  async function createTask() {
    if (!form.title.trim() || !form.dueDate) {
      notifyError('Task title and due date are required.');
      return;
    }

    setSavingId('create');
    try {
      await sendJson('/tasks', {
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
      setForm({
        title: '',
        dueDate: defaultDueDate(),
        priority: 'medium',
        reviewState: 'new',
        recurringRule: 'none',
        relatedEntityType: 'lead',
        relatedEntityId: '',
        notes: '',
      });
      notifySuccess('Task created.');
      await loadTasks();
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
        origin_action_path: selectedTask.origin_action_path,
        notes: selectedTask.notes,
      });
      await loadTasks();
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
      await loadTasks();
      notifySuccess(`Task ${nextStatus === 'completed' ? 'completed' : nextStatus === 'in_progress' ? 'set in progress' : 'reopened'}.`);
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
      <section className={styles.hero}>
        <div className={styles.eyebrow}>Tasks</div>
        <h1 className={styles.title}>Keep follow-up work visible so deals do not stall between touches.</h1>
        <p className={styles.subtitle}>
          Tasks now carry their workflow origin, review state, and direct record links so you can see what created the work and what completing it will resolve.
        </p>
      </section>

      <section className={styles.layout}>
        <section className={styles.composer}>
          <div className={styles.sectionHeader}>
            <h2>Create Task</h2>
            <span>{tasks.length} total</span>
          </div>
          <div className={styles.formGrid}>
            <input className={styles.input} placeholder="Task title" value={form.title} onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))} />
            <input className={styles.input} type="datetime-local" value={form.dueDate} onChange={(event) => setForm((current) => ({ ...current, dueDate: event.target.value }))} />
            <select className={styles.select} value={form.priority} onChange={(event) => setForm((current) => ({ ...current, priority: event.target.value as TaskPriority }))}>
              <option value="low">low priority</option>
              <option value="medium">medium priority</option>
              <option value="high">high priority</option>
            </select>
            <select className={styles.select} value={form.reviewState} onChange={(event) => setForm((current) => ({ ...current, reviewState: event.target.value as TaskItem['review_state'] }))}>
              <option value="new">new</option>
              <option value="reviewed">reviewed</option>
              <option value="waiting">waiting</option>
            </select>
            <select className={styles.select} value={form.recurringRule} onChange={(event) => setForm((current) => ({ ...current, recurringRule: event.target.value as TaskItem['recurring_rule'] }))}>
              <option value="none">no recurrence</option>
              <option value="daily">daily</option>
              <option value="weekly">weekly</option>
              <option value="monthly">monthly</option>
            </select>
            <select className={styles.select} value={form.relatedEntityType} onChange={(event) => setForm((current) => ({ ...current, relatedEntityType: event.target.value as EntityType }))}>
              <option value="lead">lead</option>
              <option value="listing">listing</option>
              <option value="pipeline">pipeline</option>
            </select>
            <input className={styles.input} placeholder="Related entity ID (optional)" value={form.relatedEntityId} onChange={(event) => setForm((current) => ({ ...current, relatedEntityId: event.target.value }))} />
          </div>
          <textarea className={styles.textarea} placeholder="Task notes" value={form.notes} onChange={(event) => setForm((current) => ({ ...current, notes: event.target.value }))} />
          <div className={styles.toolbar}>
            <button type="button" className={styles.buttonPrimary} onClick={createTask} disabled={savingId === 'create'}>
              {savingId === 'create' ? 'Creating...' : 'Create Task'}
            </button>
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Task Queue</h2>
            <span>{visible.length} visible</span>
          </div>
          <div className={styles.batchBar}>
            <span>{selectedTaskIds.length} selected</span>
            <div className={styles.taskActions}>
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

          <div className={styles.filterBar}>
            <input className={styles.input} placeholder="Search tasks" value={search} onChange={(event) => setSearch(event.target.value)} />
            <div className={styles.filterRow}>
              {(['all', 'open', 'in_progress', 'completed'] as const).map((value) => (
                <button key={value} type="button" className={status === value ? styles.buttonFilterActive : styles.buttonFilter} onClick={() => setStatus(value)}>
                  {value === 'all' ? 'All' : statusLabel(value as TaskStatus)}
                </button>
              ))}
            </div>
            <div className={styles.filterRow}>
              {(['all', 'lead', 'listing', 'pipeline'] as const).map((value) => (
                <button key={value} type="button" className={entityFilter === value ? styles.buttonFilterActive : styles.buttonFilter} onClick={() => setEntityFilter(value)}>
                  {value === 'all' ? 'All entities' : value}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className={styles.emptyState}>Loading tasks...</div>
          ) : visible.length ? (
            <div className={styles.list}>
              {visible.map((task) => (
                <article key={task.id} className={`${styles.task} ${selectedTaskId === task.id ? styles.taskActive : ''}`} onClick={() => setSelectedTaskId(task.id)}>
                  <div className={styles.taskTop}>
                    <div>
                      <label className={styles.checkboxRow} onClick={(event) => event.stopPropagation()}>
                        <input
                          type="checkbox"
                          checked={selectedTaskIds.includes(task.id)}
                          onChange={(event) =>
                            setSelectedTaskIds((current) =>
                              event.target.checked ? [...current, task.id] : current.filter((value) => value !== task.id),
                            )
                          }
                        />
                        <span>Select</span>
                      </label>
                      <div className={styles.titleSmall}>{task.title}</div>
                      <div className={styles.meta}>{new Date(task.due_date).toLocaleString()}</div>
                    </div>
                    <div className={styles.statusChip}>{statusLabel(task.status)}</div>
                  </div>

                  <div className={styles.meta}>
                    {task.priority} priority · {task.related_entity_type}{task.related_entity_id ? ` #${task.related_entity_id}` : ''}
                  </div>
                  <div className={styles.meta}>Review state: {task.review_state}</div>
                  <div className={styles.meta}>Recurs: {task.recurring_rule}</div>
                  {task.origin_title ? <div className={styles.meta}>Created from {task.origin_type || 'workflow'}: {task.origin_title}</div> : null}
                  <div className={styles.notes}>{task.notes || 'No task notes yet.'}</div>

                  <div className={styles.taskActions}>
                    {task.origin_action_path ? (
                      <Link href={task.origin_action_path} className={styles.buttonSecondary} onClick={(event) => event.stopPropagation()}>
                        Open Origin
                      </Link>
                    ) : null}
                    {taskPath(task) ? (
                      <Link href={taskPath(task) || '#'} className={styles.buttonLink} onClick={(event) => event.stopPropagation()}>
                        Open Record
                      </Link>
                    ) : null}
                    {task.status !== 'open' ? (
                      <button type="button" className={styles.buttonSecondary} onClick={(event) => { event.stopPropagation(); updateTaskStatus(task, 'open'); }} disabled={savingId === `status-${task.id}`}>
                        Reopen
                      </button>
                    ) : null}
                    {task.status === 'open' ? (
                      <button type="button" className={styles.buttonSecondary} onClick={(event) => { event.stopPropagation(); updateTaskStatus(task, 'in_progress'); }} disabled={savingId === `status-${task.id}`}>
                        Start
                      </button>
                    ) : null}
                    {task.status !== 'completed' ? (
                      <button type="button" className={styles.buttonPrimary} onClick={(event) => { event.stopPropagation(); updateTaskStatus(task, 'completed'); }} disabled={savingId === `status-${task.id}`}>
                        Complete
                      </button>
                    ) : null}
                    <button type="button" className={styles.buttonDanger} onClick={(event) => { event.stopPropagation(); deleteTask(task.id); }} disabled={savingId === `delete-${task.id}`}>
                      Delete
                    </button>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className={styles.emptyState}>No tasks match the current filters.</div>
          )}
        </section>
      </section>

      {selectedTask ? (
        <section className={styles.editorPanel}>
          <div className={styles.sectionHeader}>
            <h2>Edit Task</h2>
            <span>Task #{selectedTask.id}</span>
          </div>
          <div className={styles.formGrid}>
            <input className={styles.input} value={selectedTask.title} onChange={(event) => setTasks((current) => current.map((task) => task.id === selectedTask.id ? { ...task, title: event.target.value } : task))} placeholder="Task title" />
            <input className={styles.input} type="datetime-local" value={toDateTimeLocal(selectedTask.due_date)} onChange={(event) => setTasks((current) => current.map((task) => task.id === selectedTask.id ? { ...task, due_date: new Date(event.target.value).toISOString() } : task))} />
            <select className={styles.select} value={selectedTask.priority} onChange={(event) => setTasks((current) => current.map((task) => task.id === selectedTask.id ? { ...task, priority: event.target.value as TaskPriority } : task))}>
              <option value="low">low priority</option>
              <option value="medium">medium priority</option>
              <option value="high">high priority</option>
            </select>
            <select className={styles.select} value={selectedTask.review_state} onChange={(event) => setTasks((current) => current.map((task) => task.id === selectedTask.id ? { ...task, review_state: event.target.value as TaskItem['review_state'] } : task))}>
              <option value="new">new</option>
              <option value="reviewed">reviewed</option>
              <option value="waiting">waiting</option>
            </select>
            <select className={styles.select} value={selectedTask.recurring_rule} onChange={(event) => setTasks((current) => current.map((task) => task.id === selectedTask.id ? { ...task, recurring_rule: event.target.value as TaskItem['recurring_rule'] } : task))}>
              <option value="none">no recurrence</option>
              <option value="daily">daily</option>
              <option value="weekly">weekly</option>
              <option value="monthly">monthly</option>
              <option value="sla_followup">sla follow-up</option>
            </select>
            <select className={styles.select} value={selectedTask.related_entity_type} onChange={(event) => setTasks((current) => current.map((task) => task.id === selectedTask.id ? { ...task, related_entity_type: event.target.value as EntityType } : task))}>
              <option value="lead">lead</option>
              <option value="listing">listing</option>
              <option value="pipeline">pipeline</option>
            </select>
            <input className={styles.input} value={selectedTask.related_entity_id ?? ''} onChange={(event) => setTasks((current) => current.map((task) => task.id === selectedTask.id ? { ...task, related_entity_id: event.target.value ? Number(event.target.value) : null } : task))} placeholder="Related entity ID" />
            <select className={styles.select} value={selectedTask.status} onChange={(event) => setTasks((current) => current.map((task) => task.id === selectedTask.id ? { ...task, status: event.target.value as TaskStatus } : task))}>
              <option value="open">Open</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
            </select>
          </div>
          <textarea className={styles.textarea} value={selectedTask.notes || ''} onChange={(event) => setTasks((current) => current.map((task) => task.id === selectedTask.id ? { ...task, notes: event.target.value } : task))} placeholder="Task notes" />
          {selectedTask.origin_title ? (
            <div className={styles.meta}>
              Created from {selectedTask.origin_type || 'workflow'}: {selectedTask.origin_title}
            </div>
          ) : null}
          <div className={styles.toolbar}>
            {selectedTask.origin_action_path ? <Link href={selectedTask.origin_action_path} className={styles.buttonSecondary}>Open Origin</Link> : null}
            {taskPath(selectedTask) ? <Link href={taskPath(selectedTask) || '#'} className={styles.buttonSecondary}>Open Related Record</Link> : null}
            <button type="button" className={styles.buttonPrimary} onClick={saveSelectedTask} disabled={savingId === `edit-${selectedTask.id}`}>
              {savingId === `edit-${selectedTask.id}` ? 'Saving...' : 'Save Task'}
            </button>
          </div>
        </section>
      ) : null}
    </main>
  );
}
