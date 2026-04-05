'use client';

import type { AgentDecisionType, AgentRun } from '@/types/dashboard';
import styles from './AgentRun.module.css';

type Props = {
  run: AgentRun;
  onDecision?: (decision: AgentDecisionType, options?: { targetStepId?: string }) => void;
};

export default function PendingAgentApprovalCard({ run, onDecision }: Props) {
  if (run.status !== 'awaiting_approval') return null;
  const preview = run.pending_decision?.preview;
  const previewText = preview ? JSON.stringify(preview, null, 2) : null;
  const title = typeof run.pending_decision?.title === 'string' ? run.pending_decision.title : 'Approval required';
  const targetStepId = typeof run.pending_decision?.target_step_id === 'string' ? run.pending_decision.target_step_id : undefined;

  return (
    <section className={styles.approval}>
      <div className={styles.approvalTitle}>{title}</div>
      {previewText ? <pre className={styles.preview}>{previewText}</pre> : null}
      <div className={styles.actions}>
        <button type="button" className={`${styles.button} ${styles.primary}`} onClick={() => onDecision?.('confirm', { targetStepId })}>
          Confirm
        </button>
        <button type="button" className={`${styles.button} ${styles.secondary}`} onClick={() => onDecision?.('skip', { targetStepId })}>
          Skip
        </button>
        <button type="button" className={`${styles.button} ${styles.secondary}`} onClick={() => onDecision?.('safe_only', { targetStepId })}>
          Safe only
        </button>
        <button type="button" className={`${styles.button} ${styles.danger}`} onClick={() => onDecision?.('cancel', { targetStepId })}>
          Cancel run
        </button>
      </div>
    </section>
  );
}
