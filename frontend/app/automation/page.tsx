'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import type { AutomationAnalytics, AutomationEvent, AutomationMode, AutomationPreferences, AutomationProviderSetupStatus, AutomationReviewQueueItem, AutomationWorkerStatus, LeadAutomationPerformance, LeadSequenceTemplate } from '@/types/dashboard';

import styles from './page.module.css';

const STAGE_LABELS: Array<{ key: string; label: string }> = [
  { key: 'new', label: 'New lead SLA' },
  { key: 'contacted', label: 'Contacted SLA' },
  { key: 'touring', label: 'Touring SLA' },
  { key: 'offer', label: 'Offer SLA' },
  { key: 'pending', label: 'Pending SLA' },
];

type LeadAutomationControlDraft = {
  automationMode: AutomationMode | 'default';
  sequenceTemplateId: string;
};

export default function AutomationPage() {
  const [preferences, setPreferences] = useState<AutomationPreferences | null>(null);
  const [analytics, setAnalytics] = useState<AutomationAnalytics | null>(null);
  const [events, setEvents] = useState<AutomationEvent[]>([]);
  const [workerStatus, setWorkerStatus] = useState<AutomationWorkerStatus | null>(null);
  const [providerStatus, setProviderStatus] = useState<AutomationProviderSetupStatus | null>(null);
  const [performance, setPerformance] = useState<LeadAutomationPerformance[]>([]);
  const [sequenceTemplates, setSequenceTemplates] = useState<LeadSequenceTemplate[]>([]);
  const [leadControlDrafts, setLeadControlDrafts] = useState<Record<number, LeadAutomationControlDraft>>({});
  const [reviewQueue, setReviewQueue] = useState<AutomationReviewQueueItem[]>([]);
  const [performanceSearch, setPerformanceSearch] = useState('');
  const [performanceStatus, setPerformanceStatus] = useState('all');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [running, setRunning] = useState(false);
  const [savingWorker, setSavingWorker] = useState(false);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  async function loadPerformance(nextSearch = performanceSearch, nextStatus = performanceStatus) {
    const params = new URLSearchParams();
    if (nextSearch.trim()) params.set('search', nextSearch.trim());
    if (nextStatus !== 'all') params.set('status', nextStatus);
    return fetchJson<LeadAutomationPerformance[]>(`/automation/performance${params.toString() ? `?${params.toString()}` : ''}`);
  }

  async function loadAutomation() {
    const [prefs, metrics, logItems, worker, provider, performanceRows, reviewItems, templates] = await Promise.all([
      fetchJson<AutomationPreferences>('/automation/preferences'),
      fetchJson<AutomationAnalytics>('/automation/analytics'),
      fetchJson<AutomationEvent[]>('/automation/logs?limit=18'),
      fetchJson<AutomationWorkerStatus>('/automation/worker-status'),
      fetchJson<AutomationProviderSetupStatus>('/automation/provider-status'),
      loadPerformance(),
      fetchJson<AutomationReviewQueueItem[]>('/automation/review-queue'),
      fetchJson<LeadSequenceTemplate[]>('/leads/sequence-templates'),
    ]);
    setPreferences(prefs);
    setAnalytics(metrics);
    setEvents(logItems);
    setWorkerStatus(worker);
    setProviderStatus(provider);
    setPerformance(performanceRows);
    setReviewQueue(reviewItems);
    setSequenceTemplates(templates);
    setLeadControlDrafts(buildLeadControlDrafts(performanceRows));
  }

  useEffect(() => {
    loadAutomation()
      .catch((error: Error) => notifyError(error.message))
      .finally(() => setLoading(false));
  }, []);

  async function savePreferences() {
    if (!preferences) return;
    setSaving(true);
    try {
      const updated = await updateJson<AutomationPreferences>('/automation/preferences', {
        quiet_hours_enabled: preferences.quiet_hours_enabled,
        quiet_hours_start: preferences.quiet_hours_start,
        quiet_hours_end: preferences.quiet_hours_end,
        escalation_delay_hours: preferences.escalation_delay_hours,
        sla_enabled: preferences.sla_enabled,
        recurring_task_generation_enabled: preferences.recurring_task_generation_enabled,
        allow_weekend_automation: preferences.allow_weekend_automation,
        automation_aggressiveness: preferences.automation_aggressiveness,
        automation_mode: preferences.automation_mode,
        safe_auto_send_enabled: preferences.safe_auto_send_enabled,
        max_unanswered_outbound: preferences.max_unanswered_outbound,
        human_review_on_financing: preferences.human_review_on_financing,
        human_review_on_negative_sentiment: preferences.human_review_on_negative_sentiment,
        stage_sla_hours: preferences.stage_sla_hours,
      });
      setPreferences(updated);
      setAnalytics(await fetchJson<AutomationAnalytics>('/automation/analytics'));
      setWorkerStatus(await fetchJson<AutomationWorkerStatus>('/automation/worker-status'));
      notifySuccess('Automation rules saved.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to save automation rules.');
    } finally {
      setSaving(false);
    }
  }

  async function runAutomation() {
    setRunning(true);
    try {
      await sendJson('/automation/run', {});
      await loadAutomation();
      notifySuccess('Automation cycle completed.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to run automation cycle.');
    } finally {
      setRunning(false);
    }
  }

  async function saveWorkerControls() {
    if (!workerStatus) return;
    setSavingWorker(true);
    try {
      const updated = await updateJson<AutomationWorkerStatus>('/automation/worker-status', {
        enabled: workerStatus.enabled,
        interval_seconds: workerStatus.interval_seconds,
      });
      setWorkerStatus(updated);
      await loadAutomation();
      notifySuccess('Automation runtime updated.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update worker runtime.');
    } finally {
      setSavingWorker(false);
    }
  }

  async function refreshPerformance(nextSearch = performanceSearch, nextStatus = performanceStatus) {
    try {
      const rows = await loadPerformance(nextSearch, nextStatus);
      setPerformance(rows);
      setLeadControlDrafts((current) => mergeLeadControlDrafts(current, rows));
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to load automation performance.');
    }
  }

  async function saveLeadControls(leadId: number) {
    const draft = leadControlDrafts[leadId];
    if (!draft) return;
    try {
      await updateJson(`/leads/${leadId}/automation-state`, {
        automation_mode: draft.automationMode,
        sequence_template_id: draft.sequenceTemplateId || null,
      });
      await loadAutomation();
      notifySuccess('Lead automation controls saved.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to save lead automation controls.');
    }
  }

  async function resolveReviewItem(item: AutomationReviewQueueItem, action: 'approve_send' | 'discard' | 'pause_automation' | 'mark_manual') {
    try {
      await sendJson(`/leads/${item.lead_id}/followup-drafts/${item.draft_id}/review`, {
        action,
        provider: providerStatus?.twilio_send_ready ? 'twilio' : undefined,
      });
      await loadAutomation();
      notifySuccess(
        action === 'approve_send'
          ? 'Queued automation message sent.'
          : action === 'discard'
            ? 'Queued draft discarded.'
            : action === 'pause_automation'
              ? 'Lead automation paused.'
              : 'Lead switched to manual handling.',
      );
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update review queue item.');
    }
  }

  async function copyText(value: string, label: string) {
    if (!navigator.clipboard) {
      notifyError('Clipboard access is unavailable.');
      return;
    }
    await navigator.clipboard.writeText(value);
    notifySuccess(`${label} copied.`);
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.hero}>
        <div className={styles.eyebrow}>Automation Governance</div>
        <h1 className={styles.title}>Tune how hard the operating system pushes follow-up, escalation, and recurring workflow.</h1>
        <p className={styles.subtitle}>
          Set quiet hours, escalation timing, and SLA intensity so automation stays useful instead of noisy.
        </p>
      </section>

      {loading || !preferences || !analytics || !workerStatus || !providerStatus ? (
        <section className={styles.panel}>Loading automation rules...</section>
      ) : (
        <section className={styles.grid}>
          <section className={`${styles.panel} ${styles.fullWidth}`}>
            <div className={styles.sectionHeader}>
              <h2>Execution Overview</h2>
              <span>Live worker state and automation pressure</span>
            </div>
            <div className={styles.metricsGrid}>
              <div className={styles.metricCard}>
                <strong>{analytics.worker_runs}</strong>
                <span>worker runs logged</span>
              </div>
              <div className={styles.metricCard}>
                <strong>{analytics.escalations}</strong>
                <span>escalations triggered</span>
              </div>
              <div className={styles.metricCard}>
                <strong>{analytics.holds}</strong>
                <span>holds from governance</span>
              </div>
              <div className={styles.metricCard}>
                <strong>{analytics.sla_tasks_created}</strong>
                <span>SLA tasks generated</span>
              </div>
              <div className={styles.metricCard}>
                <strong>{analytics.suppressed_recommendations}</strong>
                <span>suppressed recommendations</span>
              </div>
            </div>
            <div className={styles.workerRow}>
              <div className={styles.workerMeta}>
                <div className={styles.label}>Worker cadence</div>
                <div className={styles.hint}>
                  Runs every {Math.round(workerStatus.interval_seconds / 60)} minutes. Last completed:{' '}
                  {workerStatus.last_completed_at ? new Date(workerStatus.last_completed_at).toLocaleString() : 'not yet'}.
                </div>
                {workerStatus.last_error ? <div className={styles.warningText}>Last worker error: {workerStatus.last_error}</div> : null}
              </div>
              <button type="button" className={styles.buttonPrimary} onClick={runAutomation} disabled={running}>
                {running ? 'Running...' : 'Run Automation Now'}
              </button>
            </div>
            {workerStatus.last_sequence_summary ? (
              <div className={styles.runtimeStrip}>
                <div className={styles.runtimeCard}><span>Processed</span><strong>{Number(workerStatus.last_sequence_summary.processed_leads ?? 0)}</strong></div>
                <div className={styles.runtimeCard}><span>Drafts</span><strong>{Number(workerStatus.last_sequence_summary.drafts_prepared ?? 0)}</strong></div>
                <div className={styles.runtimeCard}><span>Review Queue</span><strong>{Number(workerStatus.last_sequence_summary.review_queued ?? 0)}</strong></div>
                <div className={styles.runtimeCard}><span>Sent</span><strong>{Number(workerStatus.last_sequence_summary.messages_sent ?? 0)}</strong></div>
                <div className={styles.runtimeCard}><span>Blocked</span><strong>{Number(workerStatus.last_sequence_summary.blocked_sequences ?? 0)}</strong></div>
                <div className={styles.runtimeCard}><span>Paused</span><strong>{Number(workerStatus.last_sequence_summary.paused_sequences ?? 0)}</strong></div>
                <div className={styles.runtimeCard}><span>Completed</span><strong>{Number(workerStatus.last_sequence_summary.completed_sequences ?? 0)}</strong></div>
              </div>
            ) : null}
          </section>

          <section className={styles.panel}>
            <div className={styles.sectionHeader}>
              <h2>Runtime Controls</h2>
              <span>Persisted worker state</span>
            </div>
            <label className={styles.toggleRow}>
              <div>
                <div className={styles.label}>Automation enabled</div>
                <div className={styles.hint}>Disable this to stop the background worker and all scheduled lead sequence execution.</div>
              </div>
              <input
                type="checkbox"
                checked={workerStatus.enabled}
                onChange={(event) => setWorkerStatus((current) => current ? { ...current, enabled: event.target.checked } : current)}
              />
            </label>
            <div className={styles.fieldGrid}>
              <label className={styles.field}>
                <span>Worker interval (seconds)</span>
                <input
                  type="number"
                  min={60}
                  max={86400}
                  value={workerStatus.interval_seconds}
                  onChange={(event) => setWorkerStatus((current) => current ? { ...current, interval_seconds: Number(event.target.value) || 60 } : current)}
                />
              </label>
            </div>
            <div className={styles.hint}>
              Lower intervals increase follow-up speed but put more load on the worker. Anything below 300 seconds is aggressive.
            </div>
            {!workerStatus.enabled ? <div className={styles.warningText}>Automation is currently disabled. Sequences will not advance until it is turned back on.</div> : null}
            <div className={styles.toolbar}>
              <button type="button" className={styles.buttonPrimary} onClick={saveWorkerControls} disabled={savingWorker}>
                {savingWorker ? 'Saving runtime...' : 'Save Runtime Controls'}
              </button>
            </div>
          </section>

          <section className={styles.panel}>
            <div className={styles.sectionHeader}>
              <h2>Provider Setup</h2>
              <span>Webhook and SMS readiness</span>
            </div>
            <div className={styles.setupList}>
              {providerStatus.cards.map((card) => (
                <div key={card.id} className={styles.setupCard}>
                  <div className={styles.setupHeader}>
                    <strong>{card.label}</strong>
                    <span className={card.status === 'configured' ? styles.setupReady : styles.setupMissing}>{card.status}</span>
                  </div>
                  <div className={styles.checklist}>
                    {card.checklist.map((item) => (
                      <div key={item.label} className={styles.checklistItem}>
                        <span className={item.configured ? styles.checkReadyDot : styles.checkMissingDot} />
                        <span>{item.label}</span>
                      </div>
                    ))}
                  </div>
                  {Object.entries(providerStatus.endpoints)
                    .filter(([key]) => card.id === 'shared' ? ['website', 'zillow'].includes(key) : card.id === 'facebook' ? key === 'facebook' : key === 'twilio_sms')
                    .map(([key, value]) => (
                      <div key={key} className={styles.endpointRow}>
                        <code className={styles.codeBlock}>{value}</code>
                        <button type="button" className={styles.buttonSecondary} onClick={() => copyText(value, `${card.label} webhook URL`)}>
                          Copy URL
                        </button>
                      </div>
                    ))}
                  <div className={styles.hint}>Docs/examples: <code className={styles.inlineCode}>{providerStatus.docs_path}</code></div>
                </div>
              ))}
            </div>
          </section>

          <section className={styles.panel}>
            <div className={styles.sectionHeader}>
              <h2>Core Controls</h2>
              <span>{preferences.updated_at ? `Updated ${new Date(preferences.updated_at).toLocaleString()}` : 'Default profile'}</span>
            </div>

            <label className={styles.toggleRow}>
              <div>
                <div className={styles.label}>Enable SLA follow-up tasks</div>
                <div className={styles.hint}>Automatically create lead-stage follow-up tasks when records drift toward inactivity.</div>
              </div>
              <input type="checkbox" checked={preferences.sla_enabled} onChange={(event) => setPreferences((current) => current ? { ...current, sla_enabled: event.target.checked } : current)} />
            </label>

            <label className={styles.toggleRow}>
              <div>
                <div className={styles.label}>Enable recurring successors</div>
                <div className={styles.hint}>When recurring or SLA tasks are completed, automatically create the next occurrence.</div>
              </div>
              <input
                type="checkbox"
                checked={preferences.recurring_task_generation_enabled}
                onChange={(event) => setPreferences((current) => current ? { ...current, recurring_task_generation_enabled: event.target.checked } : current)}
              />
            </label>

            <label className={styles.toggleRow}>
              <div>
                <div className={styles.label}>Run automation on weekends</div>
                <div className={styles.hint}>Disable this if weekend escalation and automated follow-up should wait until Monday.</div>
              </div>
              <input
                type="checkbox"
                checked={preferences.allow_weekend_automation}
                onChange={(event) => setPreferences((current) => current ? { ...current, allow_weekend_automation: event.target.checked } : current)}
              />
            </label>

            <div className={styles.fieldGrid}>
              <label className={styles.field}>
                <span>Automation mode</span>
                <select
                  value={preferences.automation_mode}
                  onChange={(event) =>
                    setPreferences((current) =>
                      current ? { ...current, automation_mode: event.target.value as AutomationPreferences['automation_mode'] } : current,
                    )
                  }
                >
                  <option value="manual_only">Manual Only</option>
                  <option value="review_before_send">Review Before Send</option>
                  <option value="safe_auto_send">Safe Auto-Send</option>
                </select>
              </label>
              <label className={styles.field}>
                <span>Automation aggressiveness</span>
                <select
                  value={preferences.automation_aggressiveness}
                  onChange={(event) =>
                    setPreferences((current) =>
                      current ? { ...current, automation_aggressiveness: event.target.value as AutomationPreferences['automation_aggressiveness'] } : current,
                    )
                  }
                >
                  <option value="conservative">Conservative</option>
                  <option value="balanced">Balanced</option>
                  <option value="aggressive">Aggressive</option>
                </select>
              </label>

              <label className={styles.field}>
                <span>Escalation delay (hours overdue)</span>
                <input
                  type="number"
                  min={1}
                  max={168}
                  value={preferences.escalation_delay_hours}
                  onChange={(event) =>
                    setPreferences((current) => current ? { ...current, escalation_delay_hours: Number(event.target.value) || 1 } : current)
                  }
                />
              </label>
              <label className={styles.field}>
                <span>Max unanswered outbound</span>
                <input
                  type="number"
                  min={1}
                  max={5}
                  value={preferences.max_unanswered_outbound}
                  onChange={(event) =>
                    setPreferences((current) => current ? { ...current, max_unanswered_outbound: Number(event.target.value) || 1 } : current)
                  }
                />
              </label>
            </div>

            <label className={styles.toggleRow}>
              <div>
                <div className={styles.label}>Allow safe auto-send</div>
                <div className={styles.hint}>Only low-risk touchpoints can send automatically, and only when provider/channel readiness is valid.</div>
              </div>
              <input
                type="checkbox"
                checked={preferences.safe_auto_send_enabled}
                onChange={(event) => setPreferences((current) => current ? { ...current, safe_auto_send_enabled: event.target.checked } : current)}
              />
            </label>

            <label className={styles.toggleRow}>
              <div>
                <div className={styles.label}>Require human review for financing questions</div>
                <div className={styles.hint}>Financing-sensitive messages will queue for review instead of auto-sending.</div>
              </div>
              <input
                type="checkbox"
                checked={preferences.human_review_on_financing}
                onChange={(event) => setPreferences((current) => current ? { ...current, human_review_on_financing: event.target.checked } : current)}
              />
            </label>

            <label className={styles.toggleRow}>
              <div>
                <div className={styles.label}>Require review for negative sentiment</div>
                <div className={styles.hint}>Upset, frustrated, or opt-out-adjacent threads are forced back to a human before anything sends.</div>
              </div>
              <input
                type="checkbox"
                checked={preferences.human_review_on_negative_sentiment}
                onChange={(event) => setPreferences((current) => current ? { ...current, human_review_on_negative_sentiment: event.target.checked } : current)}
              />
            </label>
          </section>

          <section className={styles.panel}>
            <div className={styles.sectionHeader}>
              <h2>Review Queue</h2>
              <span>{reviewQueue.length ? `${reviewQueue.length} items waiting` : 'Nothing waiting for approval'}</span>
            </div>
            <div className={styles.draftList}>
              {reviewQueue.length ? reviewQueue.map((item) => (
                <article key={`${item.lead_id}-${item.draft_id}`} className={styles.draftCard}>
                  <div className={styles.messageMeta}>
                    <span>{item.lead_name} | {item.channel}</span>
                    <span>{item.created_at ? new Date(item.created_at).toLocaleString() : 'Queued now'}</span>
                  </div>
                  <strong>{item.sequence_step || item.template || 'Automation follow-up'}</strong>
                  <div className={styles.hint}>{item.review_reason}</div>
                  <div className={styles.draftBody}>{item.body_preview}</div>
                  <div className={styles.rowActions}>
                    <button type="button" className={styles.buttonPrimary} onClick={() => resolveReviewItem(item, 'approve_send')}>Approve + Send</button>
                    <button type="button" className={styles.buttonSecondary} onClick={() => resolveReviewItem(item, 'discard')}>Discard</button>
                    <button type="button" className={styles.buttonSecondary} onClick={() => resolveReviewItem(item, 'pause_automation')}>Pause Lead</button>
                    <Link href={item.action_path} className={styles.buttonSecondary}>Open Lead</Link>
                  </div>
                </article>
              )) : (
                <div className={styles.emptyState}>Low-risk messages can auto-send, and anything nuanced will land here with a reason before it goes out.</div>
              )}
            </div>
          </section>

          <section className={styles.panel}>
            <div className={styles.sectionHeader}>
              <h2>Quiet Hours</h2>
              <span>Suppress new automation during off-hours</span>
            </div>

            <label className={styles.toggleRow}>
              <div>
                <div className={styles.label}>Enable quiet hours</div>
                <div className={styles.hint}>During quiet hours, the system pauses new SLA task generation and escalation pushes.</div>
              </div>
              <input
                type="checkbox"
                checked={preferences.quiet_hours_enabled}
                onChange={(event) => setPreferences((current) => current ? { ...current, quiet_hours_enabled: event.target.checked } : current)}
              />
            </label>

            <div className={styles.fieldGrid}>
              <label className={styles.field}>
                <span>Quiet hours start</span>
                <input
                  type="time"
                  value={preferences.quiet_hours_start}
                  onChange={(event) => setPreferences((current) => current ? { ...current, quiet_hours_start: event.target.value } : current)}
                />
              </label>
              <label className={styles.field}>
                <span>Quiet hours end</span>
                <input
                  type="time"
                  value={preferences.quiet_hours_end}
                  onChange={(event) => setPreferences((current) => current ? { ...current, quiet_hours_end: event.target.value } : current)}
                />
              </label>
            </div>
          </section>

          <section className={`${styles.panel} ${styles.fullWidth}`}>
            <div className={styles.sectionHeader}>
              <h2>Per-Lead Automation Performance</h2>
              <span>Sequence health, reply outcomes, and last run state</span>
            </div>
            <div className={styles.fieldGrid}>
              <label className={styles.field}>
                <span>Search leads</span>
                <input
                  type="text"
                  value={performanceSearch}
                  placeholder="Search name, source, or sequence step"
                  onChange={(event) => setPerformanceSearch(event.target.value)}
                />
              </label>
              <label className={styles.field}>
                <span>Status</span>
                <select value={performanceStatus} onChange={(event) => setPerformanceStatus(event.target.value)}>
                  <option value="all">All statuses</option>
                  <option value="Active">Active</option>
                  <option value="Awaiting reply">Awaiting reply</option>
                  <option value="Replied">Replied</option>
                  <option value="Paused">Paused</option>
                  <option value="Completed">Completed</option>
                  <option value="Failed">Failed</option>
                </select>
              </label>
            </div>
            <div className={styles.toolbar}>
              <button type="button" className={styles.buttonPrimary} onClick={() => refreshPerformance()} disabled={savingWorker}>
                Refresh Reporting
              </button>
            </div>
            <div className={styles.performanceList}>
              {performance.length ? performance.map((item) => (
                <article key={item.lead_id} className={styles.performanceCard}>
                  <div className={styles.performanceTop}>
                    <div>
                      <div className={styles.logTitle}>{item.lead_name}</div>
                      <div className={styles.logTime}>{item.source} • {item.current_sequence_stage}</div>
                    </div>
                    <span className={statusClassName(item.performance_status, styles)}>{item.performance_status}</span>
                  </div>
                  <div className={styles.performanceMetrics}>
                    <div><span>Attempted</span><strong>{item.total_messages_attempted}</strong></div>
                    <div><span>Sent</span><strong>{item.total_messages_sent}</strong></div>
                    <div><span>Failures</span><strong>{item.total_delivery_failures}</strong></div>
                    <div><span>Reply rate</span><strong>{item.response_rate}%</strong></div>
                    <div><span>Next run</span><strong>{item.next_scheduled_run_at ? new Date(item.next_scheduled_run_at).toLocaleString() : 'None'}</strong></div>
                  </div>
                  <p className={styles.logSummary}>{item.last_outcome_summary}</p>
                  <div className={styles.fieldGrid}>
                    <label className={styles.field}>
                      <span>Lead mode override</span>
                      <select
                        value={leadControlDrafts[item.lead_id]?.automationMode ?? (item.automation_mode_override || 'default')}
                        onChange={(event) =>
                          setLeadControlDrafts((current) => ({
                            ...current,
                            [item.lead_id]: {
                              automationMode: event.target.value as AutomationMode | 'default',
                              sequenceTemplateId: current[item.lead_id]?.sequenceTemplateId ?? item.sequence_template_id ?? '',
                            },
                          }))
                        }
                      >
                        <option value="default">Use global default</option>
                        <option value="manual_only">Manual Only</option>
                        <option value="review_before_send">Review Before Send</option>
                        <option value="safe_auto_send">Safe Auto-Send</option>
                      </select>
                    </label>
                    <label className={styles.field}>
                      <span>Sequence template</span>
                      <select
                        value={leadControlDrafts[item.lead_id]?.sequenceTemplateId ?? item.sequence_template_id ?? ''}
                        onChange={(event) =>
                          setLeadControlDrafts((current) => ({
                            ...current,
                            [item.lead_id]: {
                              automationMode: current[item.lead_id]?.automationMode ?? item.automation_mode_override ?? 'default',
                              sequenceTemplateId: event.target.value,
                            },
                          }))
                        }
                      >
                        {sequenceTemplates.map((template) => (
                          <option key={template.id} value={template.id}>{template.name}</option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <div className={styles.toolbar}>
                    <button type="button" className={styles.buttonSecondary} onClick={() => saveLeadControls(item.lead_id)}>
                      Save Lead Controls
                    </button>
                  </div>
                  <div className={styles.performanceFlags}>
                    {item.reply_detected ? <span className={styles.flag}>Reply detected</span> : null}
                    {item.appointment_booked ? <span className={styles.flag}>Appointment booked</span> : null}
                    {item.conversion_ready ? <span className={styles.flag}>Conversion ready</span> : null}
                    {item.high_engagement ? <span className={styles.flag}>High engagement</span> : null}
                    {item.automation_mode_override ? <span className={styles.flag}>Lead override active</span> : null}
                    {item.sequence_template_name ? <span className={styles.flag}>{item.sequence_template_name}</span> : null}
                  </div>
                  <Link href={item.action_path} className={styles.logLink}>Open lead thread</Link>
                </article>
              )) : <div className={styles.emptyState}>No automated leads match the current filter yet.</div>}
            </div>
          </section>

          <section className={`${styles.panel} ${styles.fullWidth}`}>
            <div className={styles.sectionHeader}>
              <h2>Lead Stage SLA Windows</h2>
              <span>How quickly each stage should trigger follow-up work</span>
            </div>

            <div className={styles.stageGrid}>
              {STAGE_LABELS.map((stage) => (
                <label key={stage.key} className={styles.field}>
                  <span>{stage.label}</span>
                  <input
                    type="number"
                    min={1}
                    max={168}
                    value={preferences.stage_sla_hours[stage.key] ?? 24}
                    onChange={(event) =>
                      setPreferences((current) =>
                        current
                          ? {
                              ...current,
                              stage_sla_hours: {
                                ...current.stage_sla_hours,
                                [stage.key]: Number(event.target.value) || 1,
                              },
                            }
                          : current,
                      )
                    }
                  />
                </label>
              ))}
            </div>
          </section>

          <div className={styles.toolbar}>
            <button type="button" className={styles.buttonPrimary} onClick={savePreferences} disabled={saving}>
              {saving ? 'Saving...' : 'Save Automation Rules'}
            </button>
          </div>

          <section className={`${styles.panel} ${styles.fullWidth}`}>
            <div className={styles.sectionHeader}>
              <h2>Automation Change Log</h2>
              <span>Why tasks escalated, held, or were created</span>
            </div>
            <div className={styles.logList}>
              {events.map((event) => (
                <article key={event.id} className={styles.logItem}>
                  <div className={styles.logTop}>
                    <div>
                      <div className={styles.logTitle}>{event.title}</div>
                      <div className={styles.logTime}>{new Date(event.created_at).toLocaleString()}</div>
                    </div>
                    <div className={event.severity === 'warning' || event.severity === 'critical' ? styles.logBadgeWarning : styles.logBadge}>
                      {event.event_type}
                    </div>
                  </div>
                  <p className={styles.logSummary}>{event.summary}</p>
                  {event.action_path ? (
                    <Link href={event.action_path} className={styles.logLink}>
                      Open linked record
                    </Link>
                  ) : null}
                </article>
              ))}
            </div>
          </section>
        </section>
      )}
    </main>
  );
}

function statusClassName(status: string, stylesMap: Record<string, string>) {
  if (status === 'Active') return stylesMap.statusActive;
  if (status === 'Awaiting reply' || status === 'Paused' || status === 'Failed') return stylesMap.statusWaiting;
  if (status === 'Completed' || status === 'Replied') return stylesMap.statusDone;
  return stylesMap.statusWarn;
}

function buildLeadControlDrafts(rows: LeadAutomationPerformance[]): Record<number, LeadAutomationControlDraft> {
  return Object.fromEntries(
    rows.map((item) => [
      item.lead_id,
      {
        automationMode: item.automation_mode_override || 'default',
        sequenceTemplateId: item.sequence_template_id || '',
      },
    ]),
  );
}

function mergeLeadControlDrafts(
  current: Record<number, LeadAutomationControlDraft>,
  rows: LeadAutomationPerformance[],
): Record<number, LeadAutomationControlDraft> {
  const next = { ...current };
  for (const item of rows) {
    if (next[item.lead_id]) continue;
    next[item.lead_id] = {
      automationMode: item.automation_mode_override || 'default',
      sequenceTemplateId: item.sequence_template_id || '',
    };
  }
  return next;
}
