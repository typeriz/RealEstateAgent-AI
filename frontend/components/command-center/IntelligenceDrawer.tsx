'use client';

import { useState } from 'react';

import LearningInsightsPanel from '@/components/assistant/LearningInsightsPanel';
import { useDailyBrief, type IntelligenceItem } from '@/hooks/useDailyBrief';
import type { AssistantLearningInsights, LeadDetail, Recommendation } from '@/types/dashboard';

import styles from './IntelligenceDrawer.module.css';

type Props = {
  sessionId?: string | null;
  lead?: LeadDetail | null;
  recommendations: Recommendation[];
  learningInsights?: AssistantLearningInsights | null;
  learningLoading?: boolean;
  onRefreshLearning?: () => void;
  onApplyPrompt: (prompt: string) => void;
  onUpdateRecommendation: (rec: Recommendation, status: 'snoozed' | 'not_relevant' | 'done') => void;
  onActionPrepared?: (message: any) => void;
  onBulkActionsPrepared?: (messages: any[]) => void;
};

function UrgencyBadge({ urgency }: { urgency: IntelligenceItem['urgency'] }) {
  return <span className={`${styles.urgencyBadge} ${styles[`urgency_${urgency}`]}`}>{urgency}</span>;
}

function TypeIcon({ type }: { type: IntelligenceItem['type'] }) {
  const icons: Record<string, string> = {
    reply: 'RP',
    appointment: 'AP',
    crm: 'CRM',
    doc: 'DOC',
    task: 'TK',
    workflow: 'WF',
    pipeline: 'PL',
    deal: 'DL',
    lead: 'LD',
    calendar: 'CAL',
    mail: 'MAIL',
  };

  return <span className={styles.typeIconWrapper}>{icons[type] ?? '--'}</span>;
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

function previewActionLabel(item: IntelligenceItem) {
  switch (item.tool_name) {
    case 'sendLeadMessage':
      return 'Review message draft';
    case 'createTask':
    case 'createReminder':
      return 'Review task draft';
    case 'updateTask':
      return 'Review task update';
    case 'proposeAppointmentSlots':
      return 'Review time options';
    case 'navigateToRoute':
      return 'Review navigation';
    default:
      return 'Review action';
  }
}

function previewActionSummary(item: IntelligenceItem) {
  const args = item.tool_arguments || {};
  switch (item.tool_name) {
    case 'sendLeadMessage':
      return `Next click adds a ${String(args.channel || 'message').toUpperCase()} draft to chat for review. Nothing sends until you confirm.`;
    case 'createTask':
    case 'createReminder':
      return `Next click adds a task draft${args.title ? `: ${String(args.title)}` : ''} to chat for review. Nothing is added until you confirm.`;
    case 'updateTask':
      return `Next click adds a task update${args.due_date ? ` to ${String(args.due_date)}` : ''} to chat for review. Nothing changes until you confirm.`;
    case 'proposeAppointmentSlots':
      return 'Next click adds appointment options to chat for review before anything is sent.';
    case 'navigateToRoute':
      return `Next click adds a navigation card${args.route ? ` for ${String(args.route)}` : ''} to chat for review.`;
    default:
      return 'Next click adds a review card to chat. Nothing updates until you confirm.';
  }
}

export default function IntelligenceDrawer({
  sessionId,
  lead,
  recommendations,
  learningInsights,
  learningLoading = false,
  onRefreshLearning,
  onApplyPrompt,
  onUpdateRecommendation,
  onActionPrepared,
  onBulkActionsPrepared,
}: Props) {
  const { brief, loading, error, refresh, preparePriorityAction, prepareBulkActions } = useDailyBrief(sessionId);
  const [processing, setProcessing] = useState(false);
  const [processingPriorityId, setProcessingPriorityId] = useState<string | null>(null);
  const [priorityError, setPriorityError] = useState<string | null>(null);
  const [showBulkPreview, setShowBulkPreview] = useState(false);
  const visiblePriorityItems = brief?.priority_items.slice(0, 4) ?? [];
  const visibleUrgentItems = visiblePriorityItems.filter((item) => item.urgency === 'critical' || item.urgency === 'high');
  const visibleRecommendations = recommendations.slice(0, 3);

  const handlePriority = async (id: string) => {
    setPriorityError(null);
    setProcessingPriorityId(id);
    try {
      const message = await preparePriorityAction(id);
      if (message && onActionPrepared) {
        onActionPrepared(message);
      } else {
        setPriorityError('Unable to add the review card to chat.');
      }
    } catch (err) {
      setPriorityError(err instanceof Error ? err.message : 'Unable to prepare this review action.');
      console.error('Failed to prepare priority:', err);
    } finally {
      setProcessingPriorityId(null);
    }
  };

  const handleBulk = async () => {
    if (!brief || processing) return;
    setProcessing(true);
    try {
      const ids = visibleUrgentItems.map((item) => item.id);
      if (!ids.length) return;
      const messages = await prepareBulkActions(ids);
      if (messages && messages.length > 0 && onBulkActionsPrepared) {
        onBulkActionsPrepared(messages);
      }
      setShowBulkPreview(false);
    } catch (err) {
      console.error('Failed to prepare bulk actions:', err);
    } finally {
      setProcessing(false);
    }
  };

  return (
    <div className={styles.drawer}>
      <section className={styles.section}>
        <LearningInsightsPanel
          insights={learningInsights ?? null}
          loading={learningLoading}
          onRefresh={onRefreshLearning}
        />
      </section>

      <section className={styles.section}>
        <div className={styles.briefHeader}>
          <span className={styles.sectionTitle}>System Brief</span>
          <div className={styles.headerActions}>
            {visibleUrgentItems.length > 0 ? (
              <button
                className={styles.bulkActionBtn}
                onClick={() => setShowBulkPreview(true)}
                title={`Queue ${visibleUrgentItems.length} urgent item${visibleUrgentItems.length === 1 ? '' : 's'}`}
                disabled={processing}
              >
                {processing ? 'Preparing...' : `Queue ${visibleUrgentItems.length} urgent`}
              </button>
            ) : null}
            <button className={styles.refreshBtn} onClick={refresh} title="Refresh brief" aria-label="Refresh daily brief">
              R
            </button>
          </div>
        </div>
        <p className={styles.headerNote}>
          These actions add review cards to chat. Nothing is updated or sent until you confirm it there.
        </p>

        {priorityError ? (
          <div className={styles.inlineNotice} role="status">
            {priorityError}
          </div>
        ) : null}

        {showBulkPreview && visibleUrgentItems.length > 0 ? (
          <div className={styles.bulkPreviewCard}>
            <div className={styles.bulkPreviewHeader}>
              <div>
                <div className={styles.bulkPreviewTitle}>Queue urgent actions</div>
                <p className={styles.bulkPreviewNote}>
                  Add these items to chat to review them before anything is sent or updated.
                </p>
              </div>
            </div>
            <div className={styles.bulkPreviewList}>
              {visibleUrgentItems.map((item) => (
                <div key={item.id} className={styles.bulkPreviewItem}>
                  <div className={styles.bulkPreviewItemTop}>
                    <span className={styles.bulkPreviewType}>
                      <TypeIcon type={item.type} />
                      <span>{item.type}</span>
                    </span>
                    <UrgencyBadge urgency={item.urgency} />
                  </div>
                  <div className={styles.bulkPreviewItemTitle}>{item.title}</div>
                  <div className={styles.bulkPreviewItemReason}>{item.description}</div>
                </div>
              ))}
            </div>
            <div className={styles.bulkPreviewActions}>
              <button
                className={styles.bulkPreviewCancel}
                type="button"
                onClick={() => setShowBulkPreview(false)}
                disabled={processing}
              >
                Cancel
              </button>
              <button
                className={styles.bulkPreviewConfirm}
                type="button"
                onClick={handleBulk}
                disabled={processing}
              >
                {processing ? 'Preparing...' : 'Add to Chat'}
              </button>
            </div>
          </div>
        ) : null}

        {loading && !brief ? (
          <div className={styles.loadingState}>
            <div className={styles.loadingPulse} />
            <div className={styles.loadingPulse} style={{ width: '75%' }} />
            <div className={styles.loadingPulse} style={{ width: '60%' }} />
          </div>
        ) : null}

        {error ? (
          <div className={styles.errorState}>
            <span>!</span>
            <p>{error}</p>
          </div>
        ) : null}

        {brief ? (
          <>
            <p className={styles.briefSummary}>{brief.summary}</p>

            <div className={styles.metricsGrid}>
              <MetricTile label="Hot Leads" value={brief.hot_leads_count} icon="HL" accent="warn" />
              <MetricTile label="Overdue" value={brief.overdue_tasks_count} icon="OD" accent="danger" />
              <MetricTile label="Events" value={brief.upcoming_events_count} icon="EV" />
              <MetricTile label="At Risk" value={brief.deals_at_risk_count} icon="DR" accent="danger" />
            </div>

            {brief.priority_items.length > 0 ? (
              <div className={styles.priorityStack}>
                <div className={styles.priorityHeader}>Priority Queue</div>
                {visiblePriorityItems.map((item) => (
                  <div key={item.id} className={`${styles.priorityItem} ${styles[`urgency_border_${item.urgency}`]}`}>
                    <div className={styles.priorityHeading}>
                      <div className={styles.priorityTitleWrap}>
                        <span className={styles.priorityType}>
                          <TypeIcon type={item.type} />
                        </span>
                        <div className={styles.priorityLabel}>{item.title}</div>
                      </div>
                      <UrgencyBadge urgency={item.urgency} />
                    </div>
                    <div className={styles.priorityReason}>{item.description}</div>
                    {item.tool_name ? (
                      <div className={styles.priorityPreview}>{previewActionSummary(item)}</div>
                    ) : null}
                    <div className={styles.priorityActions}>
                      {item.tool_name ? (
                        <button
                          className={`${styles.priorityActionBtn} ${styles.actionHandle}`}
                          disabled={processingPriorityId === item.id}
                          onClick={() => handlePriority(item.id)}
                        >
                          {processingPriorityId === item.id ? 'Adding to chat...' : previewActionLabel(item)}
                        </button>
                      ) : null}
                      {item.action_prompt ? (
                        <button className={styles.priorityPromptBtn} onClick={() => onApplyPrompt(item.action_prompt!)}>
                          Ask Ziza
                        </button>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            ) : null}
          </>
        ) : null}
      </section>

      {lead ? (
        <section className={styles.section}>
          <div className={styles.sectionTitle}>Lead Intelligence</div>
          <div className={styles.leadInfo}>
            <div className={styles.leadName}>{lead.name}</div>
            <div className={styles.leadMeta}>{lead.stage.replace(/_/g, ' ')} | {lead.heat_score}</div>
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
      ) : null}

      {visibleRecommendations.length > 0 ? (
        <section className={styles.section}>
          <div className={styles.sectionTitle}>Proactive Guidance</div>
          <div className={styles.recommendationsList}>
            {visibleRecommendations.map((rec) => (
              <div key={rec.id} className={styles.recommendationCard}>
                <div className={styles.recTitle}>{rec.title}</div>
                <div className={styles.recReason}>{rec.reason}</div>
                <div className={styles.recActions}>
                  {rec.suggested_prompt ? (
                    <button
                      className={`${styles.recButton} ${styles.recButtonPrimary}`}
                      onClick={() => onApplyPrompt(rec.suggested_prompt!)}
                    >
                      Use
                    </button>
                  ) : null}
                  <button className={styles.recButton} onClick={() => onUpdateRecommendation(rec, 'snoozed')}>
                    Snooze
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {!brief && !lead && !recommendations.length && !loading ? (
        <div className={styles.emptyState}>
          Open a workflow or start a conversation. The operator will surface what matters and the next actions here.
        </div>
      ) : null}
    </div>
  );
}
