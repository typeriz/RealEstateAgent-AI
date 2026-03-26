'use client';

import { useEffect, useMemo, useState } from 'react';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import type { BrokerApprovalQueueItem, LeadOwnershipItem, TeamAgent, TeamControlCenter, TeamPolicy, TeamSequence } from '@/types/dashboard';

import styles from './page.module.css';

const defaultNewAgent = { name: '', email: '', role: 'agent' as const };

export default function TeamPage() {
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const [center, setCenter] = useState<TeamControlCenter | null>(null);
  const [policyDraft, setPolicyDraft] = useState<TeamPolicy | null>(null);
  const [newAgent, setNewAgent] = useState(defaultNewAgent);
  const [working, setWorking] = useState(false);

  async function load() {
    const payload = await fetchJson<TeamControlCenter>('/team/control-center');
    setCenter(payload);
    setPolicyDraft(payload.policy);
  }

  useEffect(() => {
    load().catch((error: Error) => notifyError(error.message));
  }, []);

  const summaryCards = useMemo(() => {
    if (!center) return [];
    return [
      { label: 'Pending review', value: center.performance.pending_review },
      { label: 'Reply rate', value: `${center.performance.team_reply_rate}%` },
      { label: 'Pipeline', value: `$${Math.round(center.performance.pipeline_value).toLocaleString()}` },
    ];
  }, [center]);

  async function savePolicy() {
    if (!policyDraft) return;
    setWorking(true);
    try {
      const updated = await updateJson<TeamPolicy>('/team/policy', {
        allowed_automation_mode: policyDraft.allowed_automation_mode,
        max_unanswered_messages: policyDraft.max_unanswered_messages,
        allowed_auto_send_message_types: policyDraft.allowed_auto_send_message_types,
        require_approval_for_all_auto_send: policyDraft.require_approval_for_all_auto_send,
        require_approval_for_risky_messages: policyDraft.require_approval_for_risky_messages,
        allowed_send_window_start: policyDraft.allowed_send_window_start,
        allowed_send_window_end: policyDraft.allowed_send_window_end,
        frequency_limit_per_day: policyDraft.frequency_limit_per_day,
        sequence_limit_per_lead: policyDraft.sequence_limit_per_lead,
        enforce_opt_out_handling: policyDraft.enforce_opt_out_handling,
        restricted_keywords: policyDraft.restricted_keywords,
        allow_agent_override: policyDraft.allow_agent_override,
        safe_auto_send_enabled: policyDraft.safe_auto_send_enabled,
      });
      setPolicyDraft(updated);
      await load();
      notifySuccess('Team policy updated.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update policy.');
    } finally {
      setWorking(false);
    }
  }

  async function createAgent() {
    if (!newAgent.name.trim() || !newAgent.email.trim()) {
      notifyError('Name and email are required.');
      return;
    }
    setWorking(true);
    try {
      await sendJson<TeamAgent>('/team/agents', newAgent);
      setNewAgent(defaultNewAgent);
      await load();
      notifySuccess('Agent added to the team.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to add agent.');
    } finally {
      setWorking(false);
    }
  }

  async function reassignLead(leadId: number, agentId: number) {
    setWorking(true);
    try {
      await sendJson<LeadOwnershipItem>(`/team/leads/${leadId}/assign`, { agent_id: agentId });
      await load();
      notifySuccess('Lead reassigned.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to reassign lead.');
    } finally {
      setWorking(false);
    }
  }

  async function decideApproval(item: BrokerApprovalQueueItem, action: 'approve' | 'reject' | 'pause') {
    setWorking(true);
    try {
      await sendJson(`/team/approval-queue/${item.lead_id}/${item.draft_id}`, { action, resolver_name: center?.acting_as.name || 'Broker' });
      await load();
      notifySuccess(`Review item ${action}d.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update approval item.');
    } finally {
      setWorking(false);
    }
  }

  async function toggleSequence(sequence: TeamSequence) {
    setWorking(true);
    try {
      await updateJson(`/team/sequences/${sequence.id}`, { enforced: !sequence.enforced });
      await load();
      notifySuccess('Sequence policy updated.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update sequence.');
    } finally {
      setWorking(false);
    }
  }

  if (!center || !policyDraft) {
    return <main className={styles.state}>Loading broker control center...</main>;
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.hero}>
        <div className={styles.heroCopy}>
          <div className={styles.eyebrow}>Broker / Team Control Center</div>
          <h1 className={styles.title}>{center.team_name}</h1>
          <p className={styles.subtitle}>
            Manage approvals, assignment, and team-wide automation guardrails without turning the workspace into an admin grid.
          </p>
        </div>
        <div className={styles.heroControls}>
          <div className={styles.meta}>Signed in as {center.acting_as.name}</div>
          <div className={styles.rolePill}>{center.acting_as.role.replace('_', ' ')}</div>
        </div>
      </section>

      <section className={styles.summaryGrid}>
        {summaryCards.map((card) => (
          <article key={card.label} className={styles.summaryCard}>
            <span>{card.label}</span>
            <strong>{card.value}</strong>
          </article>
        ))}
      </section>

      <section className={styles.grid}>
        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <div>
              <div className={styles.sectionLabel}>Pending Review</div>
              <strong>Approval Queue</strong>
            </div>
          </div>
          <div className={styles.cardStack}>
            {center.approval_queue.length ? center.approval_queue.map((item) => (
              <article key={item.id} className={styles.card}>
                <div className={styles.rowTop}>
                  <div>
                    <strong>{item.lead_name}</strong>
                    <div className={styles.meta}>{item.assigned_agent_name || 'Unassigned'} · {item.priority}</div>
                  </div>
                  <div className={styles.metricBadge}>{item.review_reason}</div>
                </div>
                <p className={styles.preview}>{item.message_preview}</p>
                <div className={styles.buttonRow}>
                  <button type="button" className={styles.buttonPrimary} onClick={() => decideApproval(item, 'approve')} disabled={working}>Approve</button>
                  <button type="button" className={styles.buttonSecondary} onClick={() => decideApproval(item, 'reject')} disabled={working}>Reject</button>
                  <button type="button" className={styles.buttonSecondary} onClick={() => decideApproval(item, 'pause')} disabled={working}>Pause</button>
                </div>
              </article>
            )) : <div className={styles.emptyState}>No broker approvals are waiting right now.</div>}
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <div>
              <div className={styles.sectionLabel}>Policy Engine</div>
              <strong>Global guardrails</strong>
            </div>
          </div>
          <div className={styles.formGrid}>
            <label className={styles.field}>
              <span>Mode</span>
              <select className={styles.select} value={policyDraft.allowed_automation_mode} onChange={(event) => setPolicyDraft((current) => current ? { ...current, allowed_automation_mode: event.target.value as TeamPolicy['allowed_automation_mode'] } : current)}>
                <option value="manual_only">Manual only</option>
                <option value="review_before_send">Review required</option>
                <option value="safe_auto_send">Safe auto-send</option>
              </select>
            </label>
            <label className={styles.field}>
              <span>Max unanswered</span>
              <input className={styles.input} type="number" value={policyDraft.max_unanswered_messages} onChange={(event) => setPolicyDraft((current) => current ? { ...current, max_unanswered_messages: Number(event.target.value || 0) } : current)} />
            </label>
            <label className={styles.field}>
              <span>Window start</span>
              <input className={styles.input} value={policyDraft.allowed_send_window_start} onChange={(event) => setPolicyDraft((current) => current ? { ...current, allowed_send_window_start: event.target.value } : current)} />
            </label>
            <label className={styles.field}>
              <span>Window end</span>
              <input className={styles.input} value={policyDraft.allowed_send_window_end} onChange={(event) => setPolicyDraft((current) => current ? { ...current, allowed_send_window_end: event.target.value } : current)} />
            </label>
          </div>
          <div className={styles.toggleRow}>
            <label className={styles.check}><input type="checkbox" checked={policyDraft.require_approval_for_all_auto_send} onChange={(event) => setPolicyDraft((current) => current ? { ...current, require_approval_for_all_auto_send: event.target.checked } : current)} />Approve all auto-send</label>
            <label className={styles.check}><input type="checkbox" checked={policyDraft.require_approval_for_risky_messages} onChange={(event) => setPolicyDraft((current) => current ? { ...current, require_approval_for_risky_messages: event.target.checked } : current)} />Approve risky messages</label>
            <label className={styles.check}><input type="checkbox" checked={policyDraft.safe_auto_send_enabled} onChange={(event) => setPolicyDraft((current) => current ? { ...current, safe_auto_send_enabled: event.target.checked } : current)} />Safe auto-send</label>
            <label className={styles.check}><input type="checkbox" checked={policyDraft.allow_agent_override} onChange={(event) => setPolicyDraft((current) => current ? { ...current, allow_agent_override: event.target.checked } : current)} />Allow override</label>
          </div>
          <details className={styles.disclosure}>
            <summary className={styles.disclosureSummary}>Advanced guardrails</summary>
            <div className={styles.formGrid}>
              <label className={styles.field}>
                <span>Daily frequency</span>
                <input className={styles.input} type="number" value={policyDraft.frequency_limit_per_day} onChange={(event) => setPolicyDraft((current) => current ? { ...current, frequency_limit_per_day: Number(event.target.value || 1) } : current)} />
              </label>
              <label className={styles.field}>
                <span>Sequence limit</span>
                <input className={styles.input} type="number" value={policyDraft.sequence_limit_per_lead} onChange={(event) => setPolicyDraft((current) => current ? { ...current, sequence_limit_per_lead: Number(event.target.value || 1) } : current)} />
              </label>
              <label className={styles.field}>
                <span>Restricted keywords</span>
                <input className={styles.input} value={policyDraft.restricted_keywords.join(', ')} onChange={(event) => setPolicyDraft((current) => current ? { ...current, restricted_keywords: event.target.value.split(',').map((item) => item.trim()).filter(Boolean) } : current)} />
              </label>
            </div>
          </details>
          <button type="button" className={styles.buttonPrimary} onClick={savePolicy} disabled={working || !center.can_manage_team}>Save Policy</button>
        </section>
      </section>

      <section className={styles.grid}>
        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <div>
              <div className={styles.sectionLabel}>Leaderboard</div>
              <strong>Agent performance</strong>
            </div>
          </div>
          <div className={styles.cardStack}>
            {center.leaderboard.map((agent) => (
              <article key={agent.id} className={styles.card}>
                <div className={styles.rowTop}>
                  <div>
                    <strong>{agent.name}</strong>
                    <div className={styles.meta}>{agent.role} · {agent.email}</div>
                  </div>
                  <div className={styles.metricBadge}>{agent.conversion_rate}% conv.</div>
                </div>
                <div className={styles.metricGrid}>
                  <div><span>Leads</span><strong>{agent.leads_assigned}</strong></div>
                  <div><span>Response</span><strong>{agent.response_time_hours}h</strong></div>
                  <div><span>Reply rate</span><strong>{agent.reply_rate}%</strong></div>
                  <div><span>Pipeline</span><strong>${Math.round(agent.pipeline_value).toLocaleString()}</strong></div>
                </div>
                <div className={styles.meta}>{agent.automation_settings.effective_mode.replace(/_/g, ' ')}</div>
              </article>
            ))}
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <div>
              <div className={styles.sectionLabel}>Ownership</div>
              <strong>Lead coverage</strong>
            </div>
          </div>
          <div className={styles.cardStack}>
            {center.lead_ownership.map((lead) => (
              <article key={lead.lead_id} className={styles.card}>
                <div className={styles.rowTop}>
                  <div>
                    <strong>{lead.lead_name}</strong>
                    <div className={styles.meta}>{lead.stage} · {lead.heat_score}</div>
                  </div>
                  <select className={styles.selectCompact} value={lead.assigned_agent_id || ''} onChange={(event) => reassignLead(lead.lead_id, Number(event.target.value))} disabled={working || !center.can_manage_team}>
                    {center.leaderboard.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
                  </select>
                </div>
                <div className={styles.meta}>Visibility: {lead.broker_visibility}</div>
              </article>
            ))}
          </div>
        </section>
      </section>

      <section className={styles.grid}>
        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <div>
              <div className={styles.sectionLabel}>Agent Management</div>
              <strong>Add team members</strong>
            </div>
          </div>
          <div className={styles.formGrid}>
            <label className={styles.field}>
              <span>Name</span>
              <input className={styles.input} value={newAgent.name} onChange={(event) => setNewAgent((current) => ({ ...current, name: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Email</span>
              <input className={styles.input} value={newAgent.email} onChange={(event) => setNewAgent((current) => ({ ...current, email: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Role</span>
              <select className={styles.select} value={newAgent.role} onChange={(event) => setNewAgent((current) => ({ ...current, role: event.target.value as typeof newAgent.role }))}>
                <option value="agent">Agent</option>
                <option value="team_lead">Team Lead</option>
                <option value="admin">Admin</option>
              </select>
            </label>
          </div>
          <button type="button" className={styles.buttonPrimary} onClick={createAgent} disabled={working || !center.can_manage_team}>Add Agent</button>
        </section>

        <section className={styles.panel}>
          <details className={styles.disclosure} open>
            <summary className={styles.disclosureSummary}>Sequence standards</summary>
            <div className={styles.cardStack}>
              {center.sequences.map((sequence) => (
                <article key={sequence.id} className={styles.card}>
                  <div className={styles.rowTop}>
                    <div>
                      <strong>{sequence.name}</strong>
                      <div className={styles.meta}>{sequence.assignment_rule || 'optional'} · {sequence.default_channel}</div>
                    </div>
                    <button type="button" className={sequence.enforced ? styles.buttonPrimary : styles.buttonSecondary} onClick={() => toggleSequence(sequence)} disabled={working || !center.can_manage_team}>
                      {sequence.enforced ? 'Enforced' : 'Optional'}
                    </button>
                  </div>
                  <p className={styles.preview}>{sequence.description}</p>
                </article>
              ))}
            </div>
          </details>
          <details className={styles.disclosure}>
            <summary className={styles.disclosureSummary}>Recent audit log</summary>
            <div className={styles.auditList}>
              {center.audit_log.length ? center.audit_log.map((entry) => (
                <article key={entry.id} className={styles.auditItem}>
                  <div className={styles.rowTop}>
                    <strong>{entry.event_type.replace(/_/g, ' ')}</strong>
                    <span className={styles.meta}>{new Date(entry.created_at).toLocaleString()}</span>
                  </div>
                  <p className={styles.preview}>{entry.summary}</p>
                </article>
              )) : <div className={styles.emptyState}>Audit entries will appear as automation decisions, approvals, and reassignment events happen.</div>}
            </div>
          </details>
        </section>
      </section>
    </main>
  );
}
