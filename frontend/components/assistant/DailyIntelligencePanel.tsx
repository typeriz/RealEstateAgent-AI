'use client';

import React, { useEffect, useState } from 'react';
import { PriorityCard, type OperationalPriority } from './PriorityCard';
import styles from './DailyIntelligencePanel.module.css';
import { fetchJson, sendJson } from '@/lib/api';

interface DailyIntelligenceBrief {
  summary: string;
  priority_items: OperationalPriority[];
  priority_groups: { type: string; items: OperationalPriority[] }[];
}

interface DailyIntelligencePanelProps {
  sessionId: string;
  onActionComplete: (message: any) => void;
}

export const DailyIntelligencePanel: React.FC<DailyIntelligencePanelProps> = ({ 
  sessionId, 
  onActionComplete 
}) => {
  const [brief, setBrief] = useState<DailyIntelligenceBrief | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const visiblePriorityItems = brief?.priority_items.slice(0, 5) ?? [];
  const visibleUrgentItems = visiblePriorityItems.filter((priority) => priority.urgency === 'critical' || priority.urgency === 'high');

  const fetchBrief = async () => {
    try {
      setLoading(true);
      setErrorMessage(null);
      const data = await fetchJson<DailyIntelligenceBrief>('/assistant/daily-brief');
      setBrief(data);
    } catch (error) {
      setBrief(null);
      setErrorMessage(error instanceof Error ? error.message : 'Daily intelligence is temporarily unavailable.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchBrief();
  }, []);

  const handleAction = async (priorityId: string) => {
    try {
      setErrorMessage(null);
      const message = await sendJson<any>(`/assistant/sessions/${sessionId}/priorities/${priorityId}/prepare`, {});
      onActionComplete(message);
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : 'Unable to prepare this action right now.');
    }
  };

  const handleReviewAll = async () => {
    if (!brief) return;
    const criticalIds = visibleUrgentItems.map((priority) => priority.id);

    if (criticalIds.length === 0) return;

    try {
      setErrorMessage(null);
      const messages = await sendJson<any[]>(`/assistant/sessions/${sessionId}/bulk-prepare-priorities`, {
        priority_ids: criticalIds,
      });
      messages.forEach((message) => onActionComplete(message));
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : 'Unable to prepare the high-priority actions right now.');
    }
  };

  if (loading) {
    return <div className={styles.loading}>Generating Intelligence Brief...</div>;
  }

  if (errorMessage) {
    return (
      <div className={styles.notice}>
        <div className={styles.noticeTitle}>Daily intelligence unavailable</div>
        <div className={styles.noticeBody}>{errorMessage}</div>
        <button type="button" className={styles.retryButton} onClick={fetchBrief}>
          Retry
        </button>
      </div>
    );
  }

  if (!brief || brief.priority_items.length === 0) {
    return <div className={styles.emptyState}>No urgent priorities right now.</div>;
  }

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <div className={styles.headerTitle}>
          <span className={styles.eyebrow}>Daily Intelligence</span>
          <h2 className={styles.summary}>{brief.summary}</h2>
          <div className={styles.helperText}>Adds review cards to chat. Nothing changes until you confirm there.</div>
        </div>
        {visibleUrgentItems.length ? (
          <div className={styles.headerActions}>
            <button type="button" className={styles.handleAllBtn} onClick={handleReviewAll}>
              {`Review ${visibleUrgentItems.length} items`}
            </button>
          </div>
        ) : null}
      </header>

      <div className={styles.scrollArea}>
        <div className={styles.priorityGrid}>
          {visiblePriorityItems.map((priority) => (
            <PriorityCard
              key={priority.id}
              priority={priority}
              onAction={handleAction}
              onSnooze={(id) => console.log('Snooze', id)}
              onDismiss={(id) => setBrief(prev => prev ? ({
                ...prev,
                priority_items: prev.priority_items.filter(p => p.id !== id)
              }) : null)}
            />
          ))}
        </div>
      </div>
    </div>
  );
};
