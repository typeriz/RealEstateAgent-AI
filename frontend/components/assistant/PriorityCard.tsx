import React from 'react';
import styles from './PriorityCard.module.css';

export interface OperationalPriority {
  id: string;
  type: 'reply' | 'task' | 'appointment' | 'doc' | 'workflow' | 'crm' | 'pipeline' | 'deal';
  title: string;
  description: string;
  urgency: 'low' | 'medium' | 'high' | 'critical';
  recommended_action?: string;
  supporting_signals?: string[];
}

interface PriorityCardProps {
  priority: OperationalPriority;
  onAction: (id: string) => void;
  onSnooze: (id: string) => void;
  onDismiss: (id: string) => void;
}

export const PriorityCard: React.FC<PriorityCardProps> = ({ 
  priority, 
  onAction, 
  onSnooze, 
  onDismiss 
}) => {
  const urgencyColor = {
    critical: '#ff4d4f',
    high: '#faad14',
    medium: '#1890ff',
    low: '#52c41a',
  }[priority.urgency];

  return (
    <div className={styles.card} style={{ '--priority-accent': urgencyColor } as any}>
      <div className={styles.header}>
        <div className={styles.typeBadge}>{priority.type.replace('_', ' ')}</div>
        <div className={styles.urgencyBadge}>{priority.urgency}</div>
      </div>

      <div className={styles.content}>
        <h3 className={styles.title}>{priority.title}</h3>
        <p className={styles.description}>{priority.description}</p>

        {priority.supporting_signals && priority.supporting_signals.length > 0 && (
          <div className={styles.signals}>
            {priority.supporting_signals.map((signal) => (
              <span key={signal} className={styles.signalTag}>#{signal}</span>
            ))}
          </div>
        )}
      </div>

      <div className={styles.actions}>
        <button
          type="button"
          className={styles.primaryAction}
          onClick={() => onAction(priority.id)}
        >
          {priority.recommended_action || 'Review'}
        </button>
        <div className={styles.secondaryActions}>
          <button type="button" className={styles.iconButton} onClick={() => onSnooze(priority.id)} title="Snooze">
            Snooze
          </button>
          <button type="button" className={styles.iconButton} onClick={() => onDismiss(priority.id)} title="Dismiss">
            Dismiss
          </button>
        </div>
      </div>
    </div>
  );
};
