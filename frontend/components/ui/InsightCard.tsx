import type { Insight } from '@/types/dashboard';

import ScoreBadge from './ScoreBadge';
import styles from './InsightCard.module.css';

export default function InsightCard({ insight }: { insight: Insight }) {
  const variant = insight.severity === 'opportunity' ? 'high' : insight.severity === 'warning' ? 'medium' : 'low';
  return (
    <article className={styles.card}>
      <ScoreBadge value={insight.severity ?? 'info'} variant={variant} />
      <div className={styles.title}>{insight.title}</div>
      <div className={styles.summary}>{insight.summary}</div>
    </article>
  );
}
