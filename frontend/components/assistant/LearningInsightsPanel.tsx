'use client';

import type { AssistantLearningInsights } from '@/types/dashboard';

import styles from './LearningInsightsPanel.module.css';

type Props = {
  insights: AssistantLearningInsights | null;
  loading?: boolean;
  onRefresh?: () => void;
};

function Section({ title, items }: { title: string; items: string[] | undefined }) {
  if (!items?.length) return null;
  return (
    <section className={styles.section}>
      <div className={styles.sectionTitle}>{title}</div>
      <ul className={styles.list}>
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  );
}

export default function LearningInsightsPanel({ insights, loading = false, onRefresh }: Props) {
  if (loading && !insights) {
    return <div className={styles.card}>Loading learning insights...</div>;
  }

  if (!insights) {
    return (
      <div className={styles.card}>
        <div className={styles.eyebrow}>Learning Insights</div>
        <div className={styles.summary}>The assistant is still gathering outcome data.</div>
      </div>
    );
  }

  return (
    <div className={styles.card}>
      <div className={styles.header}>
        <div>
          <div className={styles.eyebrow}>Learning Insights</div>
          <div className={styles.summary}>{insights.summary}</div>
          <div className={styles.meta}>
            {insights.learning_enabled ? 'Learning on' : 'Learning off'} · {insights.sample_count} signals
          </div>
        </div>
        {onRefresh ? (
          <button type="button" className={styles.refreshButton} onClick={onRefresh}>
            Refresh
          </button>
        ) : null}
      </div>
      <Section title="Highlights" items={insights.highlights} />
      <Section title="Message Patterns" items={insights.message_insights} />
      <Section title="Priority Patterns" items={insights.priority_insights} />
      <Section title="Auto Mode" items={insights.auto_mode_insights} />
    </div>
  );
}
