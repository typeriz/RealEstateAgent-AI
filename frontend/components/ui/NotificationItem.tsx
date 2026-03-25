import Link from 'next/link';

import type { Notification } from '@/types/dashboard';

import ScoreBadge from './ScoreBadge';
import styles from './NotificationItem.module.css';

export default function NotificationItem({
  notification,
  actionLabel,
  actionHref,
  onAction,
  secondaryActionLabel,
  onSecondaryAction,
  disabled = false,
}: {
  notification: Notification;
  actionLabel?: string;
  actionHref?: string;
  onAction?: () => void;
  secondaryActionLabel?: string;
  onSecondaryAction?: () => void;
  disabled?: boolean;
}) {
  return (
    <article className={styles.item}>
      <div className={styles.content}>
        <div className={styles.title}>{notification.title}</div>
        <div className={styles.message}>{notification.message}</div>
        <div className={styles.timestamp}>{new Date(notification.created_at).toLocaleString()}</div>
      </div>
      <div className={styles.meta}>
        <ScoreBadge value={notification.priority} variant={notification.priority} />
        <div className={styles.actions}>
          {secondaryActionLabel && onSecondaryAction ? (
            <button type="button" className={styles.secondaryAction} onClick={onSecondaryAction} disabled={disabled}>
              {secondaryActionLabel}
            </button>
          ) : null}
          {actionLabel && onAction ? (
            <button type="button" className={styles.action} onClick={onAction} disabled={disabled}>
              {actionLabel}
            </button>
          ) : actionLabel && actionHref ? (
            <Link href={actionHref} className={styles.action}>
              {actionLabel}
            </Link>
          ) : null}
        </div>
      </div>
    </article>
  );
}
