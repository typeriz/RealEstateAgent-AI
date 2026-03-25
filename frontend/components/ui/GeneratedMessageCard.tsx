import type { GeneratedMessage } from '@/types/dashboard';

import styles from './GeneratedMessageCard.module.css';

export default function GeneratedMessageCard({
  message,
  actionLabel = 'Copy',
  onAction,
}: {
  message: GeneratedMessage;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <article className={styles.card}>
      <div className={styles.header}>
        <h3 className={styles.subject}>{message.subject ?? 'Generated Message'}</h3>
        <div className={styles.headerMeta}>
          {message.tone ? <span className={styles.tone}>{message.tone}</span> : null}
          {message.status ? <span className={styles.status}>{message.status}</span> : null}
        </div>
      </div>
      <p className={styles.body}>{message.body}</p>
      <div className={styles.footer}>
        <span className={styles.type}>{message.type}</span>
        {onAction ? (
          <button type="button" className={styles.action} onClick={onAction}>
            {actionLabel}
          </button>
        ) : null}
      </div>
    </article>
  );
}
