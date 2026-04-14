import styles from './CommandCenter.module.css';

type EmptyAction = {
  label: string;
  onClick: () => void;
  variant?: 'primary' | 'secondary';
};

type Props = {
  eyebrow?: string;
  title?: string;
  body?: string;
  helperTitle?: string;
  helperBody?: string;
  actions?: EmptyAction[];
};

export default function EmptyStatePrompts({
  eyebrow = 'Start Here',
  title = 'Ask a question or drop in a document.',
  body = 'Keep the main lane simple: read the transcript here, use the composer for direct requests, and open context only when you need extra detail.',
  helperTitle = 'Best first move',
  helperBody = 'Use the composer below for a direct request, then keep the thread moving from there.',
  actions = [],
}: Props) {
  return (
    <div className={styles.emptyShell}>
      <div className={styles.emptyIntro}>
        <div className={styles.eyebrow}>{eyebrow}</div>
        <h2 className={styles.emptyHeading}>{title}</h2>
        <p className={styles.emptyBody}>{body}</p>
        <div className={styles.emptyHelperInline}>
          <strong>{helperTitle}:</strong>
          <span>{helperBody}</span>
        </div>
        {actions.length ? (
          <div className={styles.emptyActionRowCompact}>
            {actions.map((action) => (
              <button
                key={action.label}
                type="button"
                className={action.variant === 'primary' ? styles.primaryButton : styles.secondaryButton}
                onClick={action.onClick}
              >
                {action.label}
              </button>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}
