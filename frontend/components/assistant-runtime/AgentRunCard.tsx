'use client';

import { useState } from 'react';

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
  if (status === 'stale' || status === 'superseded') return styles.failed;
  return styles.failed;
}

function goalLabel(goalType: AgentRun['goal']['type']) {
  switch (goalType) {
    case 'handle_lead':
      return 'Lead';
    case 'handle_deal':
      return 'Deal';
    case 'handle_document':
      return 'Document';
    case 'prepare_showing':
      return 'Showing';
    case 'handle_priorities':
      return 'Priorities';
    case 'review_missing_items':
      return 'Missing items';
    case 'create_follow_up_plan':
      return 'Follow-up';
    default:
      return 'Goal';
  }
}

export default function AgentRunCard({ run, onDecision }: Props) {
  const [showPlan, setShowPlan] = useState(run.status !== 'completed');
  const completedSteps = run.steps.filter((step) => ['completed', 'skipped', 'canceled'].includes(step.status)).length;
  const progressLabel = `${completedSteps}/${run.steps.length} steps`;
  const lifecycleNote = run.status === 'stale'
    ? 'This run is stale and will not continue until you start a fresh run.'
    : run.status === 'superseded'
      ? 'This run was replaced by a newer request.'
      : null;

  return (
    <section className={styles.card}>
      <div className={styles.header}>
        <div className={styles.headerCopy}>
          <div className={styles.badgeRow}>
            <span className={`${styles.badge} ${styles.goalBadge}`}>{goalLabel(run.goal.type)}</span>
            <span className={`${styles.badge} ${statusClass(run.status)}`}>{run.status.replace(/_/g, ' ')}</span>
          </div>
          <div className={styles.eyebrow}>Agent Run</div>
          <h3 className={styles.title}>{run.goal.goal}</h3>
          <p className={styles.subcopy}>{run.plan.summary}</p>
        </div>
        <div className={styles.headerControls}>
          <div className={styles.progress}>{progressLabel}</div>
          <button type="button" className={styles.toggleButton} onClick={() => setShowPlan((current) => !current)}>
            {showPlan ? 'Hide plan' : 'Show plan'}
          </button>
        </div>
      </div>

      {lifecycleNote ? <div className={styles.stepMeta}>{lifecycleNote}</div> : null}
      {run.state.last_error ? <div className={styles.stepMeta}>{run.state.last_error}</div> : null}
      <AgentRunSummaryCard summary={run.summary} />
      <PendingAgentApprovalCard run={run} onDecision={onDecision} />
      {showPlan ? <AgentStepList steps={run.steps} /> : null}
    </section>
  );
}
