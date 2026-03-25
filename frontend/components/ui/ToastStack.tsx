'use client';

import styles from './ToastStack.module.css';

export interface ToastItem {
  id: string;
  title: string;
  tone: 'success' | 'error' | 'info';
}

export default function ToastStack({
  toasts,
  onDismiss,
}: {
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}) {
  if (!toasts.length) {
    return null;
  }

  return (
    <div className={styles.stack} aria-live="polite" aria-atomic="true">
      {toasts.map((toast) => (
        <article key={toast.id} className={`${styles.toast} ${styles[toast.tone]}`}>
          <div className={styles.eyebrow}>{toast.tone === 'success' ? 'Saved' : toast.tone === 'error' ? 'Action failed' : 'Update'}</div>
          <div className={styles.title}>{toast.title}</div>
          <button type="button" className={styles.dismiss} onClick={() => onDismiss(toast.id)} aria-label="Dismiss notification">
            Close
          </button>
        </article>
      ))}
    </div>
  );
}
