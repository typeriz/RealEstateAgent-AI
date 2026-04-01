'use client';

import type { AgentRunSummary } from '@/types/dashboard';
import styles from './AgentRun.module.css';

type Props = {
  summary?: AgentRunSummary | null;
};

export default function AgentRunSummaryCard({ summary }: Props) {
  if (!summary) return null;
  return (
    <section className={styles.summary}>
      <div className={styles.summaryTitle}>{summary.headline}</div>
      {summary.bullets.length ? (
        <ul className={styles.summaryList}>
          {summary.bullets.map((bullet) => (
            <li key={bullet}>{bullet}</li>
          ))}
        </ul>
      ) : null}
      {summary.waiting_for ? <div className={styles.stepMeta}>Waiting for: {summary.waiting_for}</div> : null}
    </section>
  );
}
