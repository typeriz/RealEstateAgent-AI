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
  title = 'Ask a question, drop in a document, or launch a starter prompt.',
  body = 'Keep the main lane simple: read the transcript here, use the starter tray for common flows, and open context only when you need extra detail.',
  helperTitle = 'Best first move',
  helperBody = 'Use the composer below for a direct request, or open `Starters` for guided drafting flows.',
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
