import Link from 'next/link';

import { formatDateTimeValue, getClientLocale } from '@/lib/locale';
import type {
  LeadTransactionCoordinatorResponse,
  TCDocumentConceptStatus,
  TCMissingItem,
  TCQuickAction,
  TCRecommendation,
  TCRisk,
} from '@/types/dashboard';

import styles from './DealTimelinePanel.module.css';

type Props = {
  data: LeadTransactionCoordinatorResponse | null;
  loading?: boolean;
  error?: string | null;
  onActionPrompt: (prompt: string) => void;
};

type TimelineSignal = {
  id: string;
  title: string;
  description: string;
  source: string;
  status: string;
  date?: string | null;
};

type DocumentActivity = {
  document_id: string;
  filename: string;
  uploaded_at?: string | null;
  document_type_label?: string | null;
  summary?: string | null;
  deadlines?: Array<{ title?: string | null; date?: string | null; description?: string | null }>;
  action_items?: Array<{ title?: string | null; description?: string | null; priority?: string | null }>;
  ocr_required?: boolean;
};

function formatDate(value?: string | null) {
  if (!value) return 'No date';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return formatDateTimeValue(parsed, getClientLocale(), {
    dateStyle: 'medium',
    timeStyle: value.includes('T') ? 'short' : undefined,
  }) || value;
}

function relativeDate(value?: string | null) {
  if (!value) return 'No deadline';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  const now = new Date();
  const diffDays = Math.round((parsed.getTime() - now.getTime()) / (24 * 60 * 60 * 1000));
  if (diffDays === 0) return 'Today';
  if (diffDays === 1) return 'Tomorrow';
  if (diffDays === -1) return 'Yesterday';
  if (diffDays > 1) return `In ${diffDays} days`;
  return `${Math.abs(diffDays)} days ago`;
}

function severityClass(severity: 'high' | 'medium' | 'low') {
  if (severity === 'high') return styles.badgeHigh;
  if (severity === 'medium') return styles.badgeMedium;
  return styles.badgeLow;
}

function conceptClass(status: TCDocumentConceptStatus['status']) {
  if (status === 'found') return styles.badgeHealthy;
  if (status === 'likely_found') return styles.badgeWatch;
  if (status === 'unclear') return styles.badgeMedium;
  return styles.badgeHigh;
}

function healthClass(status: LeadTransactionCoordinatorResponse['health']['status']) {
  if (status === 'green') return styles.badgeHealthy;
  if (status === 'yellow') return styles.badgeMedium;
  return styles.badgeHigh;
}

function obligationClass(status: string) {
  if (status === 'overdue') return styles.badgeHigh;
  if (status === 'due_soon') return styles.badgeMedium;
  if (status === 'covered') return styles.badgeHealthy;
  return styles.badgeWatch;
}

function actionLabel(kind: TCRecommendation['action_kind'] | TCMissingItem['preferred_action_kind']) {
  if (kind === 'message') return 'Draft Follow-Up';
  if (kind === 'calendar') return 'Schedule Reminder';
  if (kind === 'note') return 'Add Note';
  return 'Create Task';
}

function renderQuickAction(action: TCQuickAction, onActionPrompt: (prompt: string) => void) {
  if (action.kind === 'route' && action.route) {
    return (
      <Link key={action.id} href={action.route} className={styles.quickActionLink}>
        {action.label}
      </Link>
    );
  }

  if (action.prompt) {
    return (
      <button key={action.id} type="button" className={styles.quickActionButton} onClick={() => onActionPrompt(action.prompt || '')}>
        {action.label}
      </button>
    );
  }

  return null;
}

function normalizeTimelineItem(item: Record<string, unknown>, fallbackIndex: number): TimelineSignal {
  return {
    id: String(item.id ?? `timeline-${fallbackIndex}`),
    title: String(item.title ?? 'Timeline update'),
    description: String(item.description ?? 'Recent transaction activity.'),
    source: String(item.source ?? 'transaction_coordinator'),
    status: String(item.status ?? 'observed'),
    date: typeof item.date === 'string' ? item.date : null,
  };
}

function normalizeDocument(item: Record<string, unknown>, fallbackIndex: number): DocumentActivity {
  return {
    document_id: String(item.document_id ?? `document-${fallbackIndex}`),
    filename: String(item.filename ?? 'Document'),
    uploaded_at: typeof item.uploaded_at === 'string' ? item.uploaded_at : null,
    document_type_label: typeof item.document_type_label === 'string' ? item.document_type_label : null,
    summary: typeof item.summary === 'string' ? item.summary : null,
    deadlines: Array.isArray(item.deadlines) ? (item.deadlines as DocumentActivity['deadlines']) : [],
    action_items: Array.isArray(item.action_items) ? (item.action_items as DocumentActivity['action_items']) : [],
    ocr_required: Boolean(item.ocr_required),
  };
}

export default function DealTimelinePanel({ data, loading = false, error, onActionPrompt }: Props) {
  if (loading && !data) {
    return <section className={styles.panel}>Loading transaction coordinator...</section>;
  }

  if (error && !data) {
    return <section className={styles.panel}>Transaction coordinator unavailable: {error}</section>;
  }

  if (!data) {
    return <section className={styles.panel}>No transaction coordinator snapshot is available for this lead yet.</section>;
  }

  const upcomingObligations = data.obligations.slice(0, 4);
  const timelineItems = data.timeline.map((item, index) => normalizeTimelineItem(item, index)).slice(0, 6);
  const documentItems = data.documents.map((item, index) => normalizeDocument(item, index)).slice(0, 6);
  const quickActions = data.quick_actions.map((action) => renderQuickAction(action, onActionPrompt)).filter(Boolean);

  return (
    <section className={styles.panel}>
      <div className={styles.hero}>
        <div className={styles.heroCopy}>
          <div className={styles.eyebrow}>Transaction coordination</div>
          <h2 className={styles.title}>Transaction Coordinator</h2>
          <p className={styles.summary}>{data.health.summary}</p>
        </div>
        <div className={styles.heroMeta}>
          <span className={`${styles.pill} ${healthClass(data.health.status)}`}>{data.health.label}</span>
          <span className={styles.generatedAt}>Updated {formatDate(data.generated_at)}</span>
        </div>
      </div>

      <div className={styles.signalGrid}>
        <article className={styles.signalCard}>
          <span>Health</span>
          <strong>{data.health.status === 'green' ? 'Stable' : data.health.status === 'yellow' ? 'Needs follow-up' : 'Escalate now'}</strong>
          <small>{data.health.top_risks[0] || 'No immediate portfolio-level risk was surfaced.'}</small>
        </article>
        <article className={styles.signalCard}>
          <span>Next deadline</span>
          <strong>{data.health.next_deadline ? formatDate(data.health.next_deadline) : 'No date found'}</strong>
          <small>{relativeDate(data.health.next_deadline)}</small>
        </article>
        <article className={styles.signalCard}>
          <span>Missing items</span>
          <strong>{data.health.missing_item_count}</strong>
          <small>
            {data.missing_items.length
              ? `${data.missing_items.length} review item${data.missing_items.length === 1 ? '' : 's'} need attention.`
              : 'No open follow-up gaps.'}
          </small>
        </article>
        <article className={styles.signalCard}>
          <span>Coverage</span>
          <strong>{data.document_coverage.counts.found}</strong>
          <small>{data.document_coverage.summary}</small>
        </article>
      </div>

      {quickActions.length ? (
        <div className={styles.quickActions}>
          {quickActions}
        </div>
      ) : null}

      <div className={styles.columns}>
        <div className={styles.column}>
          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Document Coverage</h3>
              <span>{data.document_coverage.concepts.length} tracked concepts</span>
            </div>
            <div className={styles.cardList}>
              {data.document_coverage.concepts.map((concept) => (
                <article key={concept.concept} className={styles.coverageCard}>
                  <div className={styles.cardTop}>
                    <span className={`${styles.pill} ${conceptClass(concept.status)}`}>{concept.status.replace('_', ' ')}</span>
                    {concept.should_verify ? <small>Should verify</small> : null}
                  </div>
                  <strong>{concept.label}</strong>
                  <p>{concept.recommendation || concept.evidence_snippets[0] || 'No supporting detail captured yet.'}</p>
                  <div className={styles.evidenceList}>
                    {concept.source_document_names[0] ? <span>{concept.source_document_names[0]}</span> : null}
                    {concept.evidence_snippets[0] ? <span>{concept.evidence_snippets[0]}</span> : null}
                  </div>
                </article>
              ))}
            </div>
          </div>

          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Missing Items</h3>
              <span>{data.missing_items.length}</span>
            </div>
            <div className={styles.cardList}>
              {data.missing_items.length ? (
                data.missing_items.map((item) => (
                  <article key={item.id} className={styles.actionCard}>
                    <div className={styles.cardTop}>
                      <span className={`${styles.pill} ${severityClass(item.severity)}`}>{item.status.replace('_', ' ')}</span>
                      <small>{item.category.replace('_', ' ')}</small>
                    </div>
                    <strong>{item.title}</strong>
                    <p>{item.description}</p>
                    <small>{item.reason}</small>
                    <button type="button" className={styles.primaryButton} onClick={() => onActionPrompt(item.suggested_prompt)}>
                      {actionLabel(item.preferred_action_kind)}
                    </button>
                  </article>
                ))
              ) : (
                <div className={styles.empty}>No obvious missing transaction items were detected.</div>
              )}
            </div>
          </div>
        </div>

        <div className={styles.column}>
          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Upcoming Obligations</h3>
              <span>{data.obligations.length}</span>
            </div>
            <div className={styles.cardList}>
              {upcomingObligations.length ? (
                upcomingObligations.map((obligation) => (
                  <article key={obligation.id} className={styles.obligationCard}>
                    <div className={styles.cardTop}>
                      <span className={`${styles.pill} ${obligationClass(obligation.status)}`}>{obligation.status.replace('_', ' ')}</span>
                      <small>{obligation.due_date ? formatDate(obligation.due_date) : 'No due date'}</small>
                    </div>
                    <strong>{obligation.title}</strong>
                    <p>{obligation.description}</p>
                    <small>{obligation.has_task_coverage ? 'Task coverage found' : 'No task coverage found yet'}</small>
                  </article>
                ))
              ) : (
                <div className={styles.empty}>No obligations are currently being tracked.</div>
              )}
            </div>
          </div>

          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Risk Alerts</h3>
              <span>{data.risks.length}</span>
            </div>
            <div className={styles.cardList}>
              {data.risks.length ? (
                data.risks.map((risk: TCRisk) => (
                  <article key={risk.id} className={styles.actionCard}>
                    <div className={styles.cardTop}>
                      <span className={`${styles.pill} ${severityClass(risk.severity)}`}>{risk.severity}</span>
                      <small>{risk.signal.replace(/_/g, ' ')}</small>
                    </div>
                    <strong>{risk.title}</strong>
                    <p>{risk.description}</p>
                    <small>{risk.suggested_action}</small>
                  </article>
                ))
              ) : (
                <div className={styles.empty}>No active transaction risks are open right now.</div>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className={styles.columns}>
        <div className={styles.column}>
          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Next Actions</h3>
              <span>{data.next_actions.length}</span>
            </div>
            <div className={styles.cardList}>
              {data.next_actions.length ? (
                data.next_actions.map((action) => (
                  <article key={action.id} className={styles.actionCard}>
                    <div className={styles.cardTop}>
                      <span className={`${styles.pill} ${severityClass(action.priority)}`}>{action.priority}</span>
                      <small>{action.external_requires_approval ? 'Approval required' : 'Safe internal action'}</small>
                    </div>
                    <strong>{action.title}</strong>
                    <p>{action.description}</p>
                    <small>{action.source.replace(/_/g, ' ')}</small>
                    <button type="button" className={styles.primaryButton} onClick={() => onActionPrompt(action.suggested_prompt)}>
                      {actionLabel(action.action_kind)}
                    </button>
                  </article>
                ))
              ) : (
                <div className={styles.empty}>No next actions were suggested yet.</div>
              )}
            </div>
          </div>
        </div>

        <div className={styles.column}>
          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Recent Activity</h3>
              <span>{timelineItems.length}</span>
            </div>
            <div className={styles.cardList}>
              {timelineItems.length ? (
                timelineItems.map((item) => (
                  <article key={item.id} className={styles.timelineCard}>
                    <div className={styles.cardTop}>
                      <span className={`${styles.pill} ${obligationClass(item.status)}`}>{item.status.replace('_', ' ')}</span>
                      <small>{item.date ? formatDate(item.date) : 'No date'}</small>
                    </div>
                    <strong>{item.source === 'deal_timeline' ? `Timeline signal: ${item.title}` : item.title}</strong>
                    <p>{item.description}</p>
                    <small>{item.source.replace(/_/g, ' ')}</small>
                  </article>
                ))
              ) : (
                <div className={styles.empty}>No recent timeline signals are available yet.</div>
              )}
            </div>
          </div>

          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <h3>Document Activity</h3>
              <span>{documentItems.length}</span>
            </div>
            <div className={styles.cardList}>
              {documentItems.length ? (
                documentItems.map((document) => (
                  <article key={document.document_id} className={styles.timelineCard}>
                    <div className={styles.cardTop}>
                      <span className={styles.documentType}>{document.document_type_label || 'Transaction document'}</span>
                      <small>{document.uploaded_at ? formatDate(document.uploaded_at) : 'No upload time'}</small>
                    </div>
                    <strong>{document.filename}</strong>
                    <p>{document.summary || 'Document updated for transaction review.'}</p>
                    <small>{document.ocr_required ? 'Low-text file: should verify extraction.' : 'Document analyzed.'}</small>
                  </article>
                ))
              ) : (
                <div className={styles.empty}>No linked transaction documents are available yet.</div>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
