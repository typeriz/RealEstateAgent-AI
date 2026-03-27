'use client';

import React, { useState } from 'react';
import styles from './IntelligenceDrawer.module.css';
import type { LeadDetail, Recommendation } from '@/types/dashboard';
import { useDailyBrief, type IntelligenceItem } from '@/hooks/useDailyBrief';

type Props = {
  sessionId?: string | null;
  lead?: LeadDetail | null;
  recommendations: Recommendation[];
  onApplyPrompt: (prompt: string) => void;
  onUpdateRecommendation: (rec: Recommendation, status: 'snoozed' | 'not_relevant' | 'done') => void;
  onActionPrepared?: (message: any) => void;
  onBulkActionsPrepared?: (messages: any[]) => void;
};

function UrgencyBadge({ urgency }: { urgency: IntelligenceItem['urgency'] }) {
  const labels: Record<string, string> = {
    critical: '🔴',
    high: '🟠',
    medium: '🟡',
    low: '🟢',
  };
  return <span className={`${styles.urgencyBadge} ${styles[`urgency_${urgency}`]}`}>{labels[urgency] ?? '⚪'} {urgency}</span>;
}

function TypeIcon({ type }: { type: IntelligenceItem['type'] }) {
  const icons: Record<string, string> = {
    reply: '💬',
    appointment: '📅',
    crm: '👤',
    doc: '📄',
    task: '✅',
    workflow: '⚙️',
    pipeline: '💼',
    deal: '💰',
    lead: '👤',
    calendar: '📅',
    mail: '📧',
  };
  return <span className={styles.typeIconWrapper}>{icons[type] ?? '•'}</span>;
}

function MetricTile({ label, value, icon, accent }: { label: string; value: number; icon: string; accent?: string }) {
  return (
    <div className={`${styles.metricTile} ${value > 0 && accent ? styles[`accent_${accent}`] : ''}`}>
      <span className={styles.metricIcon}>{icon}</span>
      <span className={styles.metricValue}>{value}</span>
      <span className={styles.metricLabel}>{label}</span>
    </div>
  );
}

export default function IntelligenceDrawer({ 
  sessionId, 
  lead, 
  recommendations, 
  onApplyPrompt, 
  onUpdateRecommendation, 
  onActionPrepared,
  onBulkActionsPrepared
}: Props) {
  const { brief, loading, error, refresh, preparePriorityAction, prepareBulkActions } = useDailyBrief(sessionId);
  const [processing, setProcessing] = useState(false);

  const handlePriority = async (id: string) => {
    try {
      const message = await preparePriorityAction(id);
      if (message && onActionPrepared) {
        onActionPrepared(message);
      }
    } catch (err) {
      console.error('Failed to prepare priority:', err);
    }
  };

  const handleBulk = async () => {
    if (!brief || processing) return;
    console.log('[Autopilot] Starting bulk preparation for IDs:', brief.priority_items.map(i => i.id));
    console.log('[Autopilot] Current sessionId:', sessionId);
    setProcessing(true);
    try {
      const ids = brief.priority_items.map(i => i.id);
      const messages = await prepareBulkActions(ids);
      console.log('[Autopilot] Bulk preparation response:', messages);
      if (messages && messages.length > 0 && onBulkActionsPrepared) {
        onBulkActionsPrepared(messages);
      }
    } catch (err) {
      console.error('[Autopilot] Failed to prepare bulk actions:', err);
    } finally {
      setProcessing(false);
    }
  };

  return (
    <div className={styles.drawer}>
      {/* ── Daily Brief ── */}
      <section className={styles.section}>
        <div className={styles.briefHeader}>
          <span className={styles.sectionTitle}>System Brief</span>
          <div className={styles.headerActions}>
            {brief && brief.priority_items.length > 0 && (
              <button 
                className={styles.bulkActionBtn} 
                onClick={handleBulk} 
                title="Handle All Priority Items"
                disabled={processing}
              >
                {processing ? '⏳ Processing...' : '🚀 Handle All'}
              </button>
            )}
            <button className={styles.refreshBtn} onClick={refresh} title="Refresh brief" aria-label="Refresh daily brief">
              ↻
            </button>
          </div>
        </div>

        {loading && !brief && (
          <div className={styles.loadingState}>
            <div className={styles.loadingPulse} />
            <div className={styles.loadingPulse} style={{ width: '75%' }} />
            <div className={styles.loadingPulse} style={{ width: '60%' }} />
          </div>
        )}

        {error && (
          <div className={styles.errorState}>
            <span>⚠</span>
            <p>{error}</p>
          </div>
        )}

        {brief && (
          <>
            <p className={styles.briefSummary}>{brief.summary}</p>

            <div className={styles.metricsGrid}>
              <MetricTile label="Hot Leads" value={brief.hot_leads_count} icon="🔥" accent="warn" />
              <MetricTile label="Overdue" value={brief.overdue_tasks_count} icon="⏰" accent="danger" />
              <MetricTile label="Events Today" value={brief.upcoming_events_count} icon="📅" />
              <MetricTile label="Deals at Risk" value={brief.deals_at_risk_count} icon="💼" accent="danger" />
            </div>

            {brief.priority_items.length > 0 && (
              <div className={styles.priorityStack}>
                <div className={styles.priorityHeader}>Priority Queue</div>
                {brief.priority_items.slice(0, 5).map((item) => (
                  <div key={item.id} className={`${styles.priorityItem} ${styles[`urgency_border_${item.urgency}`]}`}>
                    <div className={styles.priorityTop}>
                      <span className={styles.priorityType}><TypeIcon type={item.type} /></span>
                      <UrgencyBadge urgency={item.urgency} />
                    </div>
                    <div className={styles.priorityLabel}>{item.title}</div>
                    <div className={styles.priorityReason}>{item.description}</div>
                    <div className={styles.priorityActions}>
                      {item.tool_name && (
                        <button
                          className={`${styles.priorityActionBtn} ${styles.actionHandle}`}
                          onClick={() => handlePriority(item.id)}
                        >
                          ⚡ Handle
                        </button>
                      )}
                      {item.action_prompt && (
                        <button
                          className={styles.priorityPromptBtn}
                          onClick={() => onApplyPrompt(item.action_prompt!)}
                        >
                          Ask Ziza →
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </section>

      {/* ── Lead Context ── */}
      {lead && (
        <section className={styles.section}>
          <div className={styles.sectionTitle}>Lead Intelligence</div>
          <div className={styles.leadInfo}>
            <div className={styles.leadName}>{lead.name}</div>
            <div className={styles.leadMeta}>{lead.stage.replace(/_/g, ' ')} · {lead.heat_score}</div>
          </div>

          <div className={styles.statsGrid}>
            <div className={styles.statCard}>
              <span className={styles.statLabel}>Timeline</span>
              <span className={styles.statValue}>{lead.qualification_summary.timeline || 'Unknown'}</span>
            </div>
            <div className={styles.statCard}>
              <span className={styles.statLabel}>Financing</span>
              <span className={styles.statValue}>{lead.qualification_summary.financing_status || 'Unknown'}</span>
            </div>
            <div className={styles.statCard}>
              <span className={styles.statLabel}>Heat</span>
              <span className={styles.statValue}>{lead.heat_score}</span>
            </div>
            <div className={styles.statCard}>
              <span className={styles.statLabel}>Next Best Action</span>
              <span className={styles.statValue}>{lead.next_best_action || 'Review context'}</span>
            </div>
          </div>

          <div className={styles.summary}>{lead.ai_summary}</div>
        </section>
      )}

      {/* ── Proactive Guidance ── */}
      {recommendations.length > 0 && (
        <section className={styles.section}>
          <div className={styles.sectionTitle}>Proactive Guidance</div>
          <div className={styles.recommendationsList}>
            {recommendations.slice(0, 5).map((rec) => (
              <div key={rec.id} className={styles.recommendationCard}>
                <div className={styles.recTitle}>{rec.title}</div>
                <div className={styles.recReason}>{rec.reason}</div>
                <div className={styles.recActions}>
                  {rec.suggested_prompt && (
                    <button
                      className={`${styles.recButton} ${styles.recButtonPrimary}`}
                      onClick={() => onApplyPrompt(rec.suggested_prompt!)}
                    >
                      Use Prompt
                    </button>
                  )}
                  <button
                    className={styles.recButton}
                    onClick={() => onUpdateRecommendation(rec, 'snoozed')}
                  >
                    Snooze
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {(!brief && !lead && !recommendations.length && !loading) && (
        <div className={styles.emptyState}>
          No active context. Start a conversation to see AI guidance here.
        </div>
      )}
    </div>
  );
}
