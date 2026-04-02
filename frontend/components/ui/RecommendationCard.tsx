import Link from 'next/link';

import type { Recommendation } from '@/types/dashboard';

import ScoreBadge from './ScoreBadge';
import styles from './RecommendationCard.module.css';

export default function RecommendationCard({
  recommendation,
  actionLabel,
  actionHref,
  onAction,
  secondaryActionLabel,
  onSecondaryAction,
  tertiaryActionLabel,
  onTertiaryAction,
  disabled = false,
}: {
  recommendation: Recommendation;
  actionLabel?: string;
  actionHref?: string;
  onAction?: () => void;
  secondaryActionLabel?: string;
  onSecondaryAction?: () => void;
  tertiaryActionLabel?: string;
  onTertiaryAction?: () => void;
  disabled?: boolean;
}) {
  const resolvedActionLabel = actionLabel ?? recommendation.cta_label ?? null;
  return (
    <article className={styles.card}>
      <div className={styles.header}>
        <h3 className={styles.title}>{recommendation.title}</h3>
        <ScoreBadge value={recommendation.priority} variant={recommendation.priority} />
      </div>
      <div className={styles.reason}>{recommendation.reason}</div>
      {recommendation.source_signals?.length ? (
        <div className={styles.meta}>{recommendation.source_signals.slice(0, 3).join(' · ')}</div>
      ) : null}
      {recommendation.learning_explanation ? (
        <div className={styles.learningNote}>{recommendation.learning_explanation}</div>
      ) : null}
      <div className={styles.footer}>
        <div className={styles.meta}>{recommendation.entity_label || recommendation.related_entity_type || 'general'}</div>
        <div className={styles.actions}>
          {tertiaryActionLabel && onTertiaryAction ? (
            <button type="button" className={styles.subtleAction} onClick={onTertiaryAction} disabled={disabled}>
              {tertiaryActionLabel}
            </button>
          ) : null}
          {secondaryActionLabel && onSecondaryAction ? (
            <button type="button" className={styles.secondaryAction} onClick={onSecondaryAction} disabled={disabled}>
              {secondaryActionLabel}
            </button>
          ) : null}
          {resolvedActionLabel && onAction ? (
            <button type="button" className={styles.action} onClick={onAction} disabled={disabled}>
              {resolvedActionLabel}
            </button>
          ) : resolvedActionLabel && actionHref ? (
            <Link href={actionHref} className={styles.action}>
              {resolvedActionLabel}
            </Link>
          ) : null}
        </div>
      </div>
    </article>
  );
}
