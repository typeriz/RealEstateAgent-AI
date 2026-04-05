'use client';

import styles from './AgentRun.module.css';

type Props = {
  title: string;
  reason: string;
  executedSteps: string[];
  skippedSteps: string[];
  retryLabel?: string;
  onRetry?: () => void;
};

export default function FailureCard({ title, reason, executedSteps, skippedSteps, retryLabel = 'Retry', onRetry }: Props) {
  return (
    <section className={styles.failure}>
      <div className={styles.failureTitle}>{title}</div>
      <div className={styles.failureReason}>{reason}</div>
      {executedSteps.length ? (
        <div className={styles.failureSection}>
          <div className={styles.failureSectionTitle}>Executed</div>
          <ul className={styles.failureList}>
            {executedSteps.map((item) => <li key={item}>{item}</li>)}
          </ul>
        </div>
      ) : null}
      {skippedSteps.length ? (
        <div className={styles.failureSection}>
          <div className={styles.failureSectionTitle}>Not Executed</div>
          <ul className={styles.failureList}>
            {skippedSteps.map((item) => <li key={item}>{item}</li>)}
          </ul>
        </div>
      ) : null}
      {onRetry ? (
        <div className={styles.actions}>
          <button type="button" className={`${styles.button} ${styles.secondary}`} onClick={onRetry}>
            {retryLabel}
          </button>
        </div>
      ) : null}
    </section>
  );
}
