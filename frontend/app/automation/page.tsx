'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { isAgentMode, isSingleUserMode } from '@/lib/productMode';
import type {
  AutomationAnalytics,
  AutomationEvent,
  AutomationMode,
  AutomationPolicyActiveBundle,
  AutomationPolicyCandidateList,
  AutomationPreferences,
  AutomationProviderSetupStatus,
  AutomationReviewQueueItem,
  AutomationWorkerStatus,
  LeadAutomationPerformance,
  LeadSequenceTemplate,
  PolicyEvalRun,
} from '@/types/dashboard';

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
  const agentMode = isAgentMode();
  const singleUserMode = isSingleUserMode();
  const [preferences, setPreferences] = useState<AutomationPreferences | null>(null);
  const [analytics, setAnalytics] = useState<AutomationAnalytics | null>(null);
  const [events, setEvents] = useState<AutomationEvent[]>([]);
  const [workerStatus, setWorkerStatus] = useState<AutomationWorkerStatus | null>(null);
  const [providerStatus, setProviderStatus] = useState<AutomationProviderSetupStatus | null>(null);
  const [activePolicy, setActivePolicy] = useState<AutomationPolicyActiveBundle | null>(null);
  const [policyCandidates, setPolicyCandidates] = useState<AutomationPolicyCandidateList | null>(null);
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
  const [evaluatingBundleId, setEvaluatingBundleId] = useState<string | null>(null);
  const [promotingBundleId, setPromotingBundleId] = useState<string | null>(null);
  const [rollingBackBundleId, setRollingBackBundleId] = useState<string | null>(null);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  async function loadPerformance(nextSearch = performanceSearch, nextStatus = performanceStatus) {
    const params = new URLSearchParams();
    if (nextSearch.trim()) params.set('search', nextSearch.trim());
    if (nextStatus !== 'all') params.set('status', nextStatus);
    return fetchJson<LeadAutomationPerformance[]>(`/automation/performance${params.toString() ? `?${params.toString()}` : ''}`);
  }

  async function loadAutomation() {
    const [prefs, metrics, logItems, worker, provider, performanceRows, reviewItems, templates, activeBundle, candidateBundles] = await Promise.all([
      fetchJson<AutomationPreferences>('/automation/preferences'),
      fetchJson<AutomationAnalytics>('/automation/analytics'),
      fetchJson<AutomationEvent[]>('/automation/logs?limit=18'),
      fetchJson<AutomationWorkerStatus>('/automation/worker-status'),
      fetchJson<AutomationProviderSetupStatus>('/automation/provider-status'),
      loadPerformance(),
      fetchJson<AutomationReviewQueueItem[]>('/automation/review-queue'),
      fetchJson<LeadSequenceTemplate[]>('/leads/sequence-templates'),
      fetchJson<AutomationPolicyActiveBundle>('/automation/policy/active'),
      fetchJson<AutomationPolicyCandidateList>('/automation/policy/candidates'),
    ]);
    setPreferences(prefs);
    setAnalytics(metrics);
    setEvents(logItems);
    setWorkerStatus(worker);
    setProviderStatus(provider);
    setActivePolicy(activeBundle);
    setPolicyCandidates(candidateBundles);
    setPerformance(performanceRows);
    setReviewQueue(reviewItems);
    setSequenceTemplates(templates);
    setLeadControlDrafts(buildLeadControlDrafts(performanceRows));
  }

  useEffect(() => {
    if (agentMode || singleUserMode) return;

    loadAutomation()
      .catch((error: Error) => notifyError(error.message))
      .finally(() => setLoading(false));
  }, [agentMode, singleUserMode]);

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
      await loadAutomation();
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

  async function evaluatePolicyBundle(bundleId?: string) {
    setEvaluatingBundleId(bundleId ?? '__active__');
    try {
      const result = await sendJson<PolicyEvalRun>('/automation/policy/evaluations/run', bundleId ? { bundle_id: bundleId } : {});
      await loadAutomation();
      notifySuccess(
        result.passed_hard_gates
          ? 'Policy evaluation passed the hard gates.'
          : 'Policy evaluation finished with hard-gate failures.',
      );
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to run the policy evaluation.');
    } finally {
      setEvaluatingBundleId(null);
    }
  }

  async function promoteBundle(bundleId: string) {
    setPromotingBundleId(bundleId);
    try {
      await sendJson<AutomationPolicyActiveBundle>(`/automation/policy/${bundleId}/promote`, {});
      await loadAutomation();
      notifySuccess('Policy bundle promoted.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to promote the policy bundle.');
    } finally {
      setPromotingBundleId(null);
    }
  }

  async function rollbackActiveBundle() {
    if (!activePolicy) return;
    setRollingBackBundleId(activePolicy.bundle.id);
    try {
      await sendJson<AutomationPolicyActiveBundle>(`/automation/policy/${activePolicy.bundle.id}/rollback`, {});
      await loadAutomation();
      notifySuccess('Rolled back to the previous active policy bundle.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to roll back the active policy bundle.');
    } finally {
      setRollingBackBundleId(null);
    }
  }

  if (singleUserMode) {
    return (
      <main style={{ padding: '40px 32px', display: 'grid', gap: 20 }}>
        <div style={{ display: 'grid', gap: 10, maxWidth: 720 }}>
          <div style={{ fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.12em', opacity: 0.7 }}>
            Unavailable
          </div>
          <h1 style={{ margin: 0, fontSize: 'clamp(2rem, 4vw, 3rem)', lineHeight: 1.02, letterSpacing: '-0.04em' }}>
            Automation workspace unavailable
          </h1>
          <p style={{ margin: 0, fontSize: '1rem', lineHeight: 1.6, opacity: 0.84 }}>
            This build is running in single-user mode, so shared automation governance, review queues, and runtime controls are hidden for now.
          </p>
        </div>

        <section style={{ display: 'grid', gap: 12, maxWidth: 760, padding: 20, borderRadius: 24, border: '1px solid var(--border-1)', background: 'var(--surface-1)' }}>
          <h2 style={{ margin: 0, fontSize: '1.1rem' }}>What stays available</h2>
          <ul style={{ margin: 0, paddingLeft: 20, lineHeight: 1.7, opacity: 0.9 }}>
            <li>Lead follow-up and drafting</li>
            <li>Inbox triage and task execution</li>
            <li>Daily priorities and pipeline work</li>
            <li>Personal workspace and deal support</li>
          </ul>
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
            <Link href="/dashboard">Go to Today</Link>
            <Link href="/leads">Open Leads</Link>
            <Link href="/tasks">Open Tasks</Link>
          </div>
        </section>
      </main>
    );
  }

  if (agentMode) {
    return (
      <main style={{ padding: '40px 32px', display: 'grid', gap: 20 }}>
        <div style={{ display: 'grid', gap: 10, maxWidth: 720 }}>
          <div style={{ fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.12em', opacity: 0.7 }}>
            Coming soon
          </div>
          <h1 style={{ margin: 0, fontSize: 'clamp(2rem, 4vw, 3rem)', lineHeight: 1.02, letterSpacing: '-0.04em' }}>
            Automation controls are on the way
          </h1>
          <p style={{ margin: 0, fontSize: '1rem', lineHeight: 1.6, opacity: 0.84 }}>
            Right now the product is focused on agent mode: leads, inbox, drafting, tasks, and daily workflow.
            Shared automation governance, review queues, sequence management, and runtime controls will come back with broker mode.
          </p>
        </div>

        <section style={{ display: 'grid', gap: 12, maxWidth: 760, padding: 20, borderRadius: 24, border: '1px solid var(--border-1)', background: 'var(--surface-1)' }}>
          <h2 style={{ margin: 0, fontSize: '1.1rem' }}>What stays available in agent mode</h2>
          <ul style={{ margin: 0, paddingLeft: 20, lineHeight: 1.7, opacity: 0.9 }}>
            <li>Lead follow-up and drafting</li>
            <li>Inbox triage and task execution</li>
            <li>Daily priorities and pipeline work</li>
            <li>Personal workspace and deal support</li>
          </ul>
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
            <Link href="/dashboard">Go to Today</Link>
            <Link href="/leads">Open Leads</Link>
            <Link href="/tasks">Open Tasks</Link>
          </div>
        </section>
      </main>
    );
  }

  if (loading || !preferences || !analytics || !workerStatus || !providerStatus || !activePolicy || !policyCandidates) {
    return <main className={styles.page}><section className={styles.panel}>Loading automation rules…</section></main>;
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.hero}>
        <div className={styles.eyebrow}>Automation Governance</div>
        <h1 className={styles.title}>Keep automation useful, quiet, and easy to intervene in.</h1>
        <p className={styles.subtitle}>
          The primary job here is deciding how much the system can send on its own and what needs a human in the loop.
        </p>
      </section>

      <section className={styles.metricsGrid}>
        <div className={styles.metricCard}><strong>{reviewQueue.length}</strong><span>waiting for review</span></div>
        <div className={styles.metricCard}><strong>{analytics.holds}</strong><span>held by guardrails</span></div>
        <div className={styles.metricCard}><strong>{workerStatus.last_completed_at ? new Date(workerStatus.last_completed_at).toLocaleTimeString() : 'Not yet'}</strong><span>last worker run</span></div>
      </section>

      <section className={styles.grid}>
        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Policy lab</h2>
            <span>{activePolicy.bundle.name}</span>
          </div>
          <div className={styles.performanceMetrics}>
            <div><span>Status</span><strong>{humanizeStatus(activePolicy.bundle.status)}</strong></div>
            <div><span>Eval score</span><strong>{formatScore(activePolicy.bundle.latest_eval_score)}</strong></div>
            <div><span>Lessons</span><strong>{activePolicy.approved_lessons.length}</strong></div>
          </div>
          <div className={styles.performanceTop}>
            <div>
              <div className={styles.logTitle}>{activePolicy.bundle.key}</div>
              <div className={styles.logTime}>
                Version {activePolicy.bundle.version}
                {activePolicy.bundle.last_promoted_at ? ` · Promoted ${formatTimestamp(activePolicy.bundle.last_promoted_at)}` : ''}
              </div>
            </div>
            <span className={policyBundleClassName(activePolicy.bundle.status, styles)}>{humanizeStatus(activePolicy.bundle.status)}</span>
          </div>
          <p className={styles.logSummary}>{activePolicy.bundle.description || 'The currently approved policy bundle for assistant, automation, and TC ranking.'}</p>
          <div className={styles.performanceFlags}>
            <span className={styles.flag}>Prompt overlay: {activePolicy.bundle.bundle.operator_prompt_overlay ? 'Active' : 'None'}</span>
            <span className={styles.flag}>Blocked tools: {activePolicy.bundle.bundle.tool_constraints.blocked_tools.length}</span>
            <span className={styles.flag}>Force confirmations: {activePolicy.bundle.bundle.tool_constraints.force_confirmation_tools.length}</span>
          </div>
          {activePolicy.last_eval_run ? (
            <div className={styles.logItem}>
              <div className={styles.logTop}>
                <div>
                  <div className={styles.logTitle}>Last evaluation</div>
                  <div className={styles.logTime}>{activePolicy.last_eval_run.created_at ? formatTimestamp(activePolicy.last_eval_run.created_at) : 'Just now'}</div>
                </div>
                <div className={activePolicy.last_eval_run.passed_hard_gates ? styles.statusActive : styles.statusWarn}>
                  {activePolicy.last_eval_run.passed_hard_gates ? 'Hard gates passed' : 'Hard gates failed'}
                </div>
              </div>
              <p className={styles.logSummary}>{activePolicy.last_eval_run.result_summary || 'No evaluation summary yet.'}</p>
            </div>
          ) : null}
          <div className={styles.toolbar}>
            <button
              type="button"
              className={styles.buttonSecondary}
              onClick={() => evaluatePolicyBundle(activePolicy.bundle.id)}
              disabled={evaluatingBundleId === activePolicy.bundle.id}
            >
              {evaluatingBundleId === activePolicy.bundle.id ? 'Evaluating…' : 'Re-run Active Evaluation'}
            </button>
            <button
              type="button"
              className={styles.buttonSecondary}
              onClick={rollbackActiveBundle}
              disabled={rollingBackBundleId === activePolicy.bundle.id || activePolicy.activation_history.length < 2}
            >
              {rollingBackBundleId === activePolicy.bundle.id ? 'Rolling back…' : 'Rollback'}
            </button>
          </div>
          <div className={styles.logList}>
            <article className={styles.logItem}>
              <div className={styles.logTop}>
                <div>
                  <div className={styles.logTitle}>Approved lessons</div>
                  <div className={styles.logTime}>What the live engine is allowed to reuse</div>
                </div>
              </div>
              {activePolicy.approved_lessons.length ? (
                <div className={styles.performanceFlags}>
                  {activePolicy.approved_lessons.map((lesson) => (
                    <span key={lesson.id} className={styles.flag}>{lesson.title}</span>
                  ))}
                </div>
              ) : (
                <p className={styles.logSummary}>No approved lessons are active yet.</p>
              )}
            </article>
            <article className={styles.logItem}>
              <div className={styles.logTop}>
                <div>
                  <div className={styles.logTitle}>Promotion history</div>
                  <div className={styles.logTime}>Most recent activations</div>
                </div>
              </div>
              {activePolicy.activation_history.length ? activePolicy.activation_history.slice(0, 4).map((item) => (
                <div key={item.id} className={styles.logSummary}>
                  {item.bundle_name} · {item.activated_at ? formatTimestamp(item.activated_at) : 'Just now'}
                </div>
              )) : <p className={styles.logSummary}>No prior activations recorded.</p>}
            </article>
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Candidate leaderboard</h2>
            <span>{policyCandidates.last_eval_run ? 'Latest evaluation available' : 'No evaluations yet'}</span>
          </div>
          <div className={styles.toolbar}>
            <button
              type="button"
              className={styles.buttonSecondary}
              onClick={() => evaluatePolicyBundle()}
              disabled={evaluatingBundleId === '__active__'}
            >
              {evaluatingBundleId === '__active__' ? 'Sampling…' : 'Evaluate Next Candidate'}
            </button>
          </div>
          <div className={styles.performanceList}>
            {policyCandidates.bundles.map((bundle) => (
              <article key={bundle.id} className={styles.performanceCard}>
                <div className={styles.performanceTop}>
                  <div>
                    <div className={styles.logTitle}>{bundle.name}</div>
                    <div className={styles.logTime}>{bundle.key} · Version {bundle.version}</div>
                  </div>
                  <span className={policyBundleClassName(bundle.status, styles)}>{humanizeStatus(bundle.status)}</span>
                </div>
                <p className={styles.logSummary}>{bundle.description || 'Structured policy bundle for assistant, automation, and TC behavior.'}</p>
                <div className={styles.performanceMetrics}>
                  <div><span>Eval score</span><strong>{formatScore(bundle.latest_eval_score)}</strong></div>
                  <div><span>Visits</span><strong>{bundle.visit_count}</strong></div>
                  <div><span>Hard gates</span><strong>{bundle.passed_hard_gates ? 'Passed' : 'Pending'}</strong></div>
                </div>
                <div className={styles.performanceFlags}>
                  <span className={styles.flag}>Reply weight {bundle.bundle.priority_weights.reply.toFixed(2)}</span>
                  <span className={styles.flag}>Task weight {bundle.bundle.priority_weights.task.toFixed(2)}</span>
                  <span className={styles.flag}>PA weight {bundle.bundle.tc_weights.missing_purchase_agreement.toFixed(2)}</span>
                </div>
                <div className={styles.toolbar}>
                  <button
                    type="button"
                    className={styles.buttonSecondary}
                    onClick={() => evaluatePolicyBundle(bundle.id)}
                    disabled={evaluatingBundleId === bundle.id}
                  >
                    {evaluatingBundleId === bundle.id ? 'Evaluating…' : 'Evaluate'}
                  </button>
                  <button
                    type="button"
                    className={styles.buttonPrimary}
                    onClick={() => promoteBundle(bundle.id)}
                    disabled={!bundle.can_promote || promotingBundleId === bundle.id}
                  >
                    {promotingBundleId === bundle.id ? 'Promoting…' : bundle.status === 'active' ? 'Active' : 'Promote'}
                  </button>
                </div>
              </article>
            ))}
          </div>
          {policyCandidates.last_eval_run ? (
            <div className={styles.logItem}>
              <div className={styles.logTop}>
                <div>
                  <div className={styles.logTitle}>Last run summary</div>
                  <div className={styles.logTime}>{policyCandidates.last_eval_run.created_at ? formatTimestamp(policyCandidates.last_eval_run.created_at) : 'Just now'}</div>
                </div>
                <div className={policyCandidates.last_eval_run.passed_hard_gates ? styles.statusActive : styles.statusWarn}>
                  {policyCandidates.last_eval_run.overall_score.toFixed(1)}
                </div>
              </div>
              <p className={styles.logSummary}>{policyCandidates.last_eval_run.result_summary || 'No result summary available.'}</p>
            </div>
          ) : null}
        </section>
      </section>

      <section className={styles.grid}>
        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Core controls</h2>
            <span>{preferences.updated_at ? `Updated ${new Date(preferences.updated_at).toLocaleString()}` : 'Default profile'}</span>
          </div>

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
              <div className={styles.label}>Safe auto-send</div>
              <div className={styles.hint}>Let low-risk touchpoints send without manual approval.</div>
            </div>
            <input type="checkbox" checked={preferences.safe_auto_send_enabled} onChange={(event) => setPreferences((current) => current ? { ...current, safe_auto_send_enabled: event.target.checked } : current)} />
          </label>

          <label className={styles.toggleRow}>
            <div>
              <div className={styles.label}>Review financing</div>
              <div className={styles.hint}>Financing-sensitive messages always stop for a human.</div>
            </div>
            <input type="checkbox" checked={preferences.human_review_on_financing} onChange={(event) => setPreferences((current) => current ? { ...current, human_review_on_financing: event.target.checked } : current)} />
          </label>

          <label className={styles.toggleRow}>
            <div>
              <div className={styles.label}>Review negative sentiment</div>
              <div className={styles.hint}>Upset or opt-out-adjacent threads never auto-send.</div>
            </div>
            <input type="checkbox" checked={preferences.human_review_on_negative_sentiment} onChange={(event) => setPreferences((current) => current ? { ...current, human_review_on_negative_sentiment: event.target.checked } : current)} />
          </label>

          <div className={styles.toolbar}>
            <button type="button" className={styles.buttonPrimary} onClick={savePreferences} disabled={saving}>
              {saving ? 'Saving…' : 'Save Global Automation Rules'}
            </button>
            <button type="button" className={styles.buttonSecondary} onClick={runAutomation} disabled={running}>
              {running ? 'Running…' : 'Run Automation Now'}
            </button>
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Review queue</h2>
            <span>{reviewQueue.length ? `${reviewQueue.length} waiting` : 'Nothing waiting'}</span>
          </div>
          <div className={styles.draftList}>
            {reviewQueue.length ? reviewQueue.map((item) => (
              <article key={`${item.lead_id}-${item.draft_id}`} className={styles.draftCard}>
                <div className={styles.messageMeta}>
                  <span>{item.lead_name}</span>
                  <span>{item.sequence_step || item.template || item.channel}</span>
                </div>
                <div className={styles.reviewMeta}>
                  <span className={reviewDecisionClassName(item.safety_decision, styles)}>{humanizeStatus(item.safety_decision)}</span>
                  <span>{item.created_at ? `Queued ${formatTimestamp(item.created_at)}` : 'Queued for intervention'}</span>
                </div>
                <div className={styles.reviewSummary}>Pending because {item.review_reason}</div>
                <div className={styles.draftBody}>{item.body_preview}</div>
                <div className={styles.rowActions}>
                  <button type="button" className={styles.buttonPrimary} onClick={() => resolveReviewItem(item, 'approve_send')}>Approve</button>
                  <button type="button" className={styles.buttonSecondary} onClick={() => resolveReviewItem(item, 'discard')}>Discard</button>
                  <button type="button" className={styles.buttonSecondary} onClick={() => resolveReviewItem(item, 'pause_automation')}>Pause automation</button>
                  <button type="button" className={styles.buttonSecondary} onClick={() => resolveReviewItem(item, 'mark_manual')}>Mark manual</button>
                  <Link href={item.action_path} className={styles.logLink}>Open lead</Link>
                </div>
              </article>
            )) : (
              <div className={styles.emptyState}>
                <div style={{ fontSize: '2rem', marginBottom: '12px' }}>✨</div>
                <div>Only blocked or risky messages surface here by default.</div>
                <div style={{ fontSize: '0.8rem', opacity: 0.6, marginTop: '4px' }}>No interventions needed right now.</div>
              </div>
            )}
          </div>
        </section>
      </section>

      <details className={styles.panel}>
        <summary className={styles.disclosureSummary}>
          <div className={styles.sectionHeader}>
            <h2>Runtime + setup details</h2>
            <span>Worker cadence, webhook readiness, quiet hours, and SLA windows</span>
          </div>
        </summary>
        <div className={styles.grid}>
          <section className={styles.panelInset}>
            <div className={styles.sectionHeader}>
              <h2>Worker runtime</h2>
              <span>{workerStatus.enabled ? 'Enabled' : 'Disabled'}</span>
            </div>
            <label className={styles.toggleRow}>
              <div>
                <div className={styles.label}>Automation enabled</div>
                <div className={styles.hint}>Stop the worker and sequence execution entirely.</div>
              </div>
              <input type="checkbox" checked={workerStatus.enabled} onChange={(event) => setWorkerStatus((current) => current ? { ...current, enabled: event.target.checked } : current)} />
            </label>
            <label className={styles.field}>
              <span>Worker interval (seconds)</span>
              <input type="number" min={60} max={86400} value={workerStatus.interval_seconds} onChange={(event) => setWorkerStatus((current) => current ? { ...current, interval_seconds: Number(event.target.value) || 60 } : current)} />
            </label>
            {workerStatus.last_error ? <div className={styles.warningText}>Last error: {workerStatus.last_error}</div> : null}
            <div className={styles.toolbar}>
              <button type="button" className={styles.buttonSecondary} onClick={saveWorkerControls} disabled={savingWorker}>
                {savingWorker ? 'Saving…' : 'Save Runtime Settings'}
              </button>
            </div>
          </section>

          <section className={styles.panelInset}>
            <div className={styles.sectionHeader}>
              <h2>Provider setup</h2>
              <span>Only needed when configuring webhooks or SMS.</span>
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
                </div>
              ))}
            </div>
          </section>
        </div>

        <div className={styles.grid}>
          <section className={styles.panelInset}>
            <div className={styles.sectionHeader}>
              <h2>Quiet hours</h2>
              <span>Suppress off-hours automation</span>
            </div>
            <label className={styles.toggleRow}>
              <div>
                <div className={styles.label}>Enable quiet hours</div>
                <div className={styles.hint}>Pause new automation during off-hours.</div>
              </div>
              <input type="checkbox" checked={preferences.quiet_hours_enabled} onChange={(event) => setPreferences((current) => current ? { ...current, quiet_hours_enabled: event.target.checked } : current)} />
            </label>
            <div className={styles.fieldGrid}>
              <label className={styles.field}>
                <span>Start</span>
                <input type="time" value={preferences.quiet_hours_start} onChange={(event) => setPreferences((current) => current ? { ...current, quiet_hours_start: event.target.value } : current)} />
              </label>
              <label className={styles.field}>
                <span>End</span>
                <input type="time" value={preferences.quiet_hours_end} onChange={(event) => setPreferences((current) => current ? { ...current, quiet_hours_end: event.target.value } : current)} />
              </label>
            </div>
          </section>

          <section className={styles.panelInset}>
            <div className={styles.sectionHeader}>
              <h2>Stage SLA windows</h2>
              <span>How fast follow-up should trigger per stage</span>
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
        </div>
      </details>

      <details className={styles.panel}>
        <summary className={styles.disclosureSummary}>
          <div className={styles.sectionHeader}>
            <h2>Per-lead reporting</h2>
            <span>Performance, overrides, and change history</span>
          </div>
        </summary>
        <div className={styles.fieldGrid}>
          <label className={styles.field}>
            <span>Search leads</span>
            <input type="text" name="lead-search" value={performanceSearch} placeholder="Search by lead, source, or step…" onChange={(event) => setPerformanceSearch(event.target.value)} />
          </label>
          <label className={styles.field}>
            <span>Status</span>
            <select value={performanceStatus} onChange={(event) => setPerformanceStatus(event.target.value)}>
              <option value="all">All statuses</option>
              <option value="Active">Active</option>
              <option value="Awaiting review">Awaiting review</option>
              <option value="Awaiting reply">Awaiting reply</option>
              <option value="Blocked">Blocked</option>
              <option value="Manual">Manual</option>
              <option value="Replied">Replied</option>
              <option value="Paused">Paused</option>
              <option value="Completed">Completed</option>
              <option value="Failed">Failed</option>
            </select>
          </label>
        </div>
        <div className={styles.toolbar}>
          <button type="button" className={styles.buttonSecondary} onClick={() => refreshPerformance()}>Refresh reporting</button>
        </div>
        <div className={styles.performanceList}>
          {performance.length ? performance.map((item) => (
            <article key={item.lead_id} className={styles.performanceCard}>
              <div className={styles.performanceTop}>
                <div>
                  <div className={styles.logTitle}>{item.lead_name}</div>
                  <div className={styles.logTime}>{item.source} · {item.current_sequence_stage}</div>
                </div>
                <span className={statusClassName(item.performance_status, styles)}>{item.performance_status}</span>
              </div>
              <div className={styles.performanceMetrics}>
                <div><span>Attempted</span><strong>{item.total_messages_attempted}</strong></div>
                <div><span>Sent</span><strong>{item.total_messages_sent}</strong></div>
                <div><span>Reply rate</span><strong>{item.response_rate}%</strong></div>
              </div>
              {(item.review_required_count > 0 || item.blocked_reason || item.automation_mode_override) ? (
                <div className={styles.performanceFlags}>
                  {item.review_required_count > 0 ? <span className={styles.flag}>{item.review_required_count} in review</span> : null}
                  {item.blocked_reason ? <span className={styles.statusWarn}>Blocked: {humanizeStatus(item.blocked_reason)}</span> : null}
                  {item.automation_mode_override ? <span className={styles.flag}>Override: {humanizeStatus(item.automation_mode_override)}</span> : null}
                </div>
              ) : null}
              <p className={styles.logSummary}>{item.last_outcome_summary}</p>
              <div className={styles.logTime}>
                {item.next_scheduled_run_at ? `Next run ${formatTimestamp(item.next_scheduled_run_at)}` : 'No next run scheduled'}
                {item.last_automation_run_at ? ` · Last run ${formatTimestamp(item.last_automation_run_at)}` : ''}
              </div>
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
                  Save Lead Overrides
                </button>
              </div>
            </article>
          )) : <div className={styles.emptyState}>No automated leads match the current filter yet.</div>}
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
              {event.action_path ? <Link href={event.action_path} className={styles.logLink}>Open linked record</Link> : null}
            </article>
          ))}
        </div>
      </details>
    </main>
  );
}

function statusClassName(status: string, stylesMap: Record<string, string>) {
  if (status === 'Active') return stylesMap.statusActive;
  if (status === 'Completed' || status === 'Replied') return stylesMap.statusDone;
  if (status === 'Awaiting review' || status === 'Awaiting reply' || status === 'Paused' || status === 'Failed' || status === 'Manual') return stylesMap.statusWaiting;
  if (status === 'Blocked') return stylesMap.statusWarn;
  return stylesMap.statusWarn;
}

function reviewDecisionClassName(status: string, stylesMap: Record<string, string>) {
  if (status === 'blocked') return stylesMap.statusWarn;
  if (status === 'paused' || status === 'review_required' || status === 'manual_only') return stylesMap.statusWaiting;
  if (status === 'auto_send') return stylesMap.statusActive;
  return stylesMap.flag;
}

function policyBundleClassName(status: string, stylesMap: Record<string, string>) {
  if (status === 'active') return stylesMap.statusActive;
  if (status === 'candidate') return stylesMap.statusWaiting;
  if (status === 'rejected') return stylesMap.statusWarn;
  return stylesMap.flag;
}

function humanizeStatus(value: string) {
  return value.replace(/_/g, ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

function formatScore(value?: number | null) {
  if (typeof value !== 'number' || Number.isNaN(value)) return 'Not run';
  return `${value.toFixed(1)} / 100`;
}

function formatTimestamp(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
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
