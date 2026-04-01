'use client';

import type { AgentRunSummary } from '@/types/dashboard';
import styles from './AgentRun.module.css';

type Props = {
  summary?: AgentRunSummary | null;
};

export default function AgentRunSummaryCard({ summary }: Props) {
  if (!summary) return null;
  const sections = [
    { title: 'Completed', items: summary.completed ?? summary.bullets },
    { title: 'Auto actions', items: summary.auto_actions ?? [] },
    { title: 'Pending approval', items: summary.pending_approval ?? (summary.waiting_for ? [summary.waiting_for] : []) },
    { title: 'Insights', items: summary.insights ?? [] },
    { title: 'Next steps', items: summary.next_steps ?? [] },
  ].filter((section) => section.items.length);

  return (
    <section className={styles.summary}>
      <div className={styles.summaryTitle}>{summary.title || summary.headline}</div>
      {summary.title && summary.title !== summary.headline ? <div className={styles.summaryHeadline}>{summary.headline}</div> : null}
      <div className={styles.summarySections}>
        {sections.map((section) => (
          <div key={section.title} className={styles.summarySection}>
            <div className={styles.summarySectionTitle}>{section.title}</div>
            <ul className={styles.summaryList}>
              {section.items.map((item) => (
                <li key={`${section.title}-${item}`}>{item}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}
