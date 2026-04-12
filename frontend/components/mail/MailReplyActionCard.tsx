'use client';

import styles from './MailReplyActionCard.module.css';

type Props = {
  isSentView: boolean;
  onDraftReply: () => void;
  onScheduleFollowUp: () => void;
  webLink?: string | null;
};

export default function MailReplyActionCard({
  isSentView,
  onDraftReply,
  onScheduleFollowUp,
  webLink,
}: Props) {
  return (
    <section className={styles.card}>
      <div className={styles.header}>
        <div>
          <div className={styles.eyebrow}>AI reply</div>
          <h3 className={styles.title}>{isSentView ? 'Follow up with AI' : 'Reply with AI'}</h3>
          <p className={styles.description}>
            {isSentView
              ? 'Shape a polished follow-up from the thread, keep the wording editable, and send only when you are ready.'
              : 'Draft a polished response from the thread with supporting app context when available, then review every word before sending.'}
          </p>
        </div>
      </div>

      <div className={styles.chips}>
        <span className={styles.chip}>Thread-aware</span>
        <span className={styles.chip}>App context when available</span>
        <span className={styles.chip}>Never auto-sends</span>
      </div>

      <div className={styles.primaryRow}>
        <button type="button" className={styles.primaryButton} onClick={onDraftReply}>
          {isSentView ? 'Draft Follow-up' : 'Draft Reply'}
        </button>
        <span className={styles.primaryHint}>Creates the first pass in the composer and keeps you in control of the final draft.</span>
      </div>

      <div className={styles.secondaryRow}>
        <button type="button" className={styles.secondaryButton} onClick={onScheduleFollowUp}>
          Schedule Follow-up
        </button>
        {webLink ? (
          <a href={webLink} target="_blank" rel="noreferrer" className={styles.secondaryButton}>
            Open in provider
          </a>
        ) : null}
      </div>
    </section>
  );
}
