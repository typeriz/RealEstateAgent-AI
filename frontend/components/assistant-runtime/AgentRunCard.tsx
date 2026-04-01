'use client';

import type { AgentDecisionType, AgentRun } from '@/types/dashboard';
import AgentStepList from './AgentStepList';
import AgentRunSummaryCard from './AgentRunSummaryCard';
import PendingAgentApprovalCard from './PendingAgentApprovalCard';
import styles from './AgentRun.module.css';

type Props = {
  run: AgentRun;
  onDecision?: (decision: AgentDecisionType, options?: { targetStepId?: string }) => void;
};

function statusClass(status: AgentRun['status']) {
  if (status === 'planning') return styles.planning;
  if (status === 'running') return styles.running;
  if (status === 'waiting_approval' || status === 'waiting_input') return styles.waiting;
  if (status === 'completed') return styles.completed;
  return styles.failed;
}

export default function AgentRunCard({ run, onDecision }: Props) {
  return (
    <section className={styles.card}>
      <div className={styles.header}>
        <div>
          <div className={styles.eyebrow}>Agent Run</div>
          <h3 className={styles.title}>{run.goal.goal}</h3>
          <p className={styles.subcopy}>{run.plan.summary}</p>
        </div>
        <span className={`${styles.badge} ${statusClass(run.status)}`}>{run.status.replace(/_/g, ' ')}</span>
      </div>

      <AgentRunSummaryCard summary={run.summary} />
      <PendingAgentApprovalCard run={run} onDecision={onDecision} />
      <AgentStepList steps={run.steps} />
    </section>
  );
}
