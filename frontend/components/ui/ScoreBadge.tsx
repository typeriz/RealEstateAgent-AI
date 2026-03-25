import styles from './ScoreBadge.module.css';

type Variant = 'hot' | 'warm' | 'cold' | 'critical' | 'high' | 'medium' | 'low';

export default function ScoreBadge({
  value,
  variant,
  label,
}: {
  value: number | string;
  variant: Variant;
  label?: string;
}) {
  return (
    <span className={`${styles.badge} ${styles[variant]}`}>
      <span className={styles.dot} />
      <span>{label ? `${label}: ${value}` : value}</span>
    </span>
  );
}
