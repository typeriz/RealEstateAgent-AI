import type {
  DealDocumentSnapshot,
  DealMilestone,
  MissingDealAction,
  DealNextBestAction,
  DealRisk,
  DealTimelineItem,
  DealTimelineResponse,
} from '@/types/dashboard';

import styles from './DealTimelinePanel.module.css';

type Props = {
  data: DealTimelineResponse | null;
  loading?: boolean;
  error?: string | null;
  onActionPrompt: (prompt: string) => void;
};

function formatDate(value?: string | null) {
  if (!value) return 'No date';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: value.includes('T') ? 'short' : undefined });
}

function relativeDate(value?: string | null) {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return null;
  const now = new Date();
  const diffMs = parsed.getTime() - now.getTime();
  const diffDays = Math.round(diffMs / (24 * 60 * 60 * 1000));
  if (diffDays === 0) return 'Today';
  if (diffDays === 1) return 'Tomorrow';
  if (diffDays === -1) return 'Yesterday';
  if (diffDays > 1) return `In ${diffDays} days`;
  return `${Math.abs(diffDays)} days ago`;
}

function severityClass(severity: 'high' | 'medium' | 'low') {
  if (severity === 'high') return styles.severityHigh;
  if (severity === 'medium') return styles.severityMedium;
  return styles.severityLow;
}

function milestoneClass(status: DealMilestone['status']) {
  if (status === 'at_risk') return styles.milestoneRisk;
  if (status === 'upcoming') return styles.milestoneUpcoming;
  return styles.milestoneComplete;
}

function statusClass(status: DealTimelineItem['status']) {
  if (status === 'overdue') return styles.itemOverdue;
  if (status === 'upcoming') return styles.itemUpcoming;
  if (status === 'missing') return styles.itemMissing;
  return styles.itemCompleted;
}

function actionLabel(kind: DealNextBestAction['kind'] | MissingDealAction['preferred_action_kind']) {
  if (kind === 'message') return 'Draft Message';
  if (kind === 'calendar') return 'Schedule Event';
  if (kind === 'note') return 'Add Note';
  return 'Create Task';
}

function actionMeta(item: DealNextBestAction | DealRisk | MissingDealAction) {
  if ('due_date' in item && item.due_date) return formatDate(item.due_date);
  return null;
}

function documentMeta(document: DealDocumentSnapshot) {
  const deadlineCount = document.deadlines.length;
  if (deadlineCount > 0) return `${deadlineCount} deadline${deadlineCount === 1 ? '' : 's'}`;
  if (document.ocr_required) return 'OCR recommended';
  return 'Document analyzed';
}

export default function DealTimelinePanel({ data, loading = false, error, onActionPrompt }: Props) {
  if (loading && !data) {
    return <section className={styles.panel}>Loading deal timeline...</section>;
  }

  if (error && !data) {
    return <section className={styles.panel}>Deal timeline unavailable: {error}</section>;
  }

  if (!data) {
    return <section className={styles.panel}>No deal timeline is available for this lead yet.</section>;
  }

  const actionableRisks = data.risks.filter((risk) => risk.suggested_prompt);
  const upcoming = data.timeline.filter((item) => item.status === 'upcoming' || item.status === 'overdue' || item.status === 'missing');
  const completed = data.timeline.filter((item) => item.status === 'completed').slice(-6).reverse();

  return (
    <section className={styles.panel}>
      <div className={styles.header}>
        <div>
          <div className={styles.eyebrow}>Deal Timeline Intelligence</div>
          <h2 className={styles.title}>Where the deal stands</h2>
          <p className={styles.summary}>{data.summary.headline}</p>
        </div>
        <div className={styles.generatedAt}>Updated {formatDate(data.generated_at)}</div>
      </div>

      <div className={styles.signalGrid}>
        <article className={styles.signalCard}>
          <span>Stage</span>
          <strong>{data.summary.stage.replaceAll('_', ' ')}</strong>
          <small>{data.summary.next_up_title ? `Next: ${data.summary.next_up_title}` : 'No next milestone yet'}</small>
        </article>
        <article className={styles.signalCard}>
          <span>Upcoming</span>
          <strong>{data.summary.upcoming_count}</strong>
          <small>{data.summary.next_up_date ? relativeDate(data.summary.next_up_date) || formatDate(data.summary.next_up_date) : 'Nothing scheduled'}</small>
        </article>
        <article className={styles.signalCard}>
          <span>Risk Alerts</span>
          <strong>{data.summary.risk_count}</strong>
          <small>{data.summary.missing_action_count} missing action{data.summary.missing_action_count === 1 ? '' : 's'}</small>
        </article>
        <article className={styles.signalCard}>
          <span>Documents</span>
          <strong>{data.summary.document_count}</strong>
          <small>{data.documents[0] ? data.documents[0].document_type_label : 'No analyzed docs yet'}</small>
        </article>
      </div>

      {data.milestones.length ? (
        <div className={styles.section}>
          <div className={styles.sectionHeader}>
            <h3>Milestones</h3>
            <span>{data.milestones.length} tracked</span>
          </div>
          <div className={styles.milestones}>
            {data.milestones.map((milestone) => (
              <div key={milestone.id} className={`${styles.milestone} ${milestoneClass(milestone.status)}`}>
                <strong>{milestone.label}</strong>
                <span>{milestone.date ? formatDate(milestone.date) : 'No date'}</span>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      <div className={styles.columns}>
        <div className={styles.column}>
          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Risk Alerts</h3>
              <span>{data.risks.length}</span>
            </div>
            <div className={styles.cardList}>
              {data.risks.length ? data.risks.map((risk) => (
                <article key={risk.id} className={styles.riskCard}>
                  <div className={styles.cardTop}>
                    <span className={`${styles.severityBadge} ${severityClass(risk.severity)}`}>{risk.severity}</span>
                    {actionMeta(risk) ? <small>{actionMeta(risk)}</small> : null}
                  </div>
                  <strong>{risk.title}</strong>
                  <p>{risk.description}</p>
                  <small>{risk.suggested_action}</small>
                  {risk.suggested_prompt ? (
                    <button type="button" className={styles.actionButton} onClick={() => onActionPrompt(risk.suggested_prompt || '')}>
                      Resolve In Assistant
                    </button>
                  ) : null}
                </article>
              )) : <div className={styles.empty}>No active risk alerts right now.</div>}
            </div>
          </div>

          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Missing Actions</h3>
              <span>{data.missing_actions.length}</span>
            </div>
            <div className={styles.cardList}>
              {data.missing_actions.length ? data.missing_actions.map((item) => (
                <article key={item.id} className={styles.missingActionCard}>
                  <div className={styles.cardTop}>
                    <span className={`${styles.severityBadge} ${severityClass(item.severity)}`}>{item.severity}</span>
                    {actionMeta(item) ? <small>{actionMeta(item)}</small> : null}
                  </div>
                  <strong>{item.title}</strong>
                  <p>{item.description}</p>
                  <small>{item.reason}</small>
                  <button type="button" className={styles.actionButton} onClick={() => onActionPrompt(item.suggested_prompt)}>
                    {actionLabel(item.preferred_action_kind)}
                  </button>
                </article>
              )) : <div className={styles.empty}>No obvious missing follow-ups were detected.</div>}
            </div>
          </div>

          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Next Actions</h3>
              <span>{data.next_best_actions.length}</span>
            </div>
            <div className={styles.cardList}>
              {data.next_best_actions.length ? data.next_best_actions.map((action) => (
                <article key={action.id} className={styles.nextActionCard}>
                  <div className={styles.cardTop}>
                    <span className={`${styles.severityBadge} ${severityClass(action.priority)}`}>{action.priority}</span>
                    {actionMeta(action) ? <small>{actionMeta(action)}</small> : null}
                  </div>
                  <strong>{action.title}</strong>
                  <p>{action.rationale}</p>
                  <button type="button" className={styles.actionButton} onClick={() => onActionPrompt(action.suggested_prompt)}>
                    {actionLabel(action.kind)}
                  </button>
                </article>
              )) : <div className={styles.empty}>No recommended actions yet.</div>}
            </div>
          </div>
        </div>

        <div className={styles.column}>
          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Timeline</h3>
              <span>{data.timeline.length} signals</span>
            </div>

            <div className={styles.timelineGroup}>
              <div className={styles.groupLabel}>Upcoming and At Risk</div>
              <div className={styles.cardList}>
                {upcoming.length ? upcoming.map((item) => (
                  <article key={item.id} className={styles.timelineItem}>
                    <div className={styles.cardTop}>
                      <span className={`${styles.statusBadge} ${statusClass(item.status)}`}>{item.status.replace('_', ' ')}</span>
                      <small>{formatDate(item.date)}</small>
                    </div>
                    <strong>{item.title}</strong>
                    <p>{item.description}</p>
                    <small>{item.source}</small>
                  </article>
                )) : <div className={styles.empty}>No upcoming deadlines or open signals.</div>}
              </div>
            </div>

            <div className={styles.timelineGroup}>
              <div className={styles.groupLabel}>Recent Activity</div>
              <div className={styles.cardList}>
                {completed.length ? completed.map((item) => (
                  <article key={item.id} className={styles.timelineItem}>
                    <div className={styles.cardTop}>
                      <span className={`${styles.statusBadge} ${statusClass(item.status)}`}>{item.type}</span>
                      <small>{formatDate(item.date)}</small>
                    </div>
                    <strong>{item.title}</strong>
                    <p>{item.description}</p>
                  </article>
                )) : <div className={styles.empty}>No recent completed activity yet.</div>}
              </div>
            </div>
          </div>

          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Document Activity</h3>
              <span>{data.documents.length}</span>
            </div>
            <div className={styles.cardList}>
              {data.documents.length ? data.documents.map((document) => (
                <article key={document.document_id} className={styles.documentCard}>
                  <div className={styles.cardTop}>
                    <span className={styles.documentType}>{document.document_type_label}</span>
                    <small>{document.uploaded_at ? formatDate(document.uploaded_at) : 'No upload date'}</small>
                  </div>
                  <strong>{document.filename}</strong>
                  <p>{document.summary}</p>
                  <small>{documentMeta(document)}</small>
                </article>
              )) : <div className={styles.empty}>No analyzed documents are linked to this lead yet.</div>}
            </div>
          </div>
        </div>
      </div>

      {actionableRisks.length ? (
        <div className={styles.footerHint}>
          High-signal recommendations are staged through the assistant so task, calendar, and message actions can still use the existing approval flow.
        </div>
      ) : null}
    </section>
  );
}
