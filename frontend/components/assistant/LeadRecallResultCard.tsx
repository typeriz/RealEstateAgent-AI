import React from 'react';
import styles from './LeadRecallResultCard.module.css';

interface MatchReason {
  signal: string;
  reason: string;
  snippet?: string;
  score_contribution: number;
}

interface LeadRecall {
  id: number;
  name: string;
  status: string;
  heat_score: string;
  explanation: string;
  match_reasons: MatchReason[];
  route: string;
}

interface LeadRecallResultCardProps {
  lead: LeadRecall;
  onOpenLead: (id: number) => void;
  onAction: (leadId: number, actionType: string) => void;
}

export const LeadRecallResultCard: React.FC<LeadRecallResultCardProps> = ({
  lead,
  onOpenLead,
  onAction,
}) => {
  const getInitials = (name: string) => name.split(' ').map((part) => part[0]).join('').toUpperCase().slice(0, 2);

  const getReasonLabel = (signal: string) => {
    switch (signal) {
      case 'note_memory': return 'NOTE';
      case 'intelligence': return 'AI';
      case 'structured_field': return 'FIELD';
      case 'timeline': return 'TIME';
      default: return 'MATCH';
    }
  };

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <div className={styles.avatar}>{getInitials(lead.name)}</div>
        <div className={styles.headerInfo}>
          <div className={styles.name}>{lead.name}</div>
          <div className={styles.meta}>
            <span className={`${styles.badge} ${styles.statusBadge}`}>{lead.status.replace('_', ' ')}</span>
            <span className={`${styles.badge} ${styles.heatBadge}`}>{lead.heat_score}</span>
          </div>
        </div>
      </div>

      <div className={styles.explanation}>
        <div className={styles.explanationTitle}>Reason for match</div>
        <div className={styles.explanationText}>{lead.explanation}</div>
      </div>

      <div className={styles.matchReasons}>
        {lead.match_reasons.slice(0, 2).map((reason, index) => (
          <div key={index} className={styles.reasonItem}>
            <div className={styles.reasonIcon}>{getReasonLabel(reason.signal)}</div>
            <div className={styles.reasonContent}>
              <div className={styles.reasonLabel}>{reason.reason}</div>
              {reason.snippet ? <div className={styles.reasonSnippet}>"{reason.snippet}..."</div> : null}
            </div>
          </div>
        ))}
      </div>

      <div className={styles.actions}>
        <button type="button" className={`${styles.actionBtn} ${styles.primaryBtn}`} onClick={() => onOpenLead(lead.id)}>
          Open Lead
        </button>
        <button type="button" className={`${styles.actionBtn} ${styles.secondaryBtn}`} onClick={() => onAction(lead.id, 'task')}>
          Create Task
        </button>
        <button type="button" className={`${styles.actionBtn} ${styles.secondaryBtn}`} onClick={() => onAction(lead.id, 'sms')}>
          Draft SMS
        </button>
      </div>
    </div>
  );
};
