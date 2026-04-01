'use client';

import type { AgentRunStep } from '@/types/dashboard';
import styles from './AgentRun.module.css';

type Props = {
  steps: AgentRunStep[];
};

export default function AgentStepList({ steps }: Props) {
  return (
    <div className={styles.stepList}>
      {steps.map((step) => (
        <div key={step.id} className={styles.step}>
          <span className={styles.stepIndex}>{step.step_index + 1}</span>
          <div className={styles.stepBody}>
            <div className={styles.stepTitle}>{step.title}</div>
            {step.description ? <div className={styles.stepDescription}>{step.description}</div> : null}
            {step.tool_name ? <div className={styles.stepMeta}>{step.tool_name}</div> : null}
            {step.error_message ? <div className={styles.stepMeta}>{step.error_message}</div> : null}
          </div>
          <span className={styles.stepStatus}>{step.status.replace(/_/g, ' ')}</span>
        </div>
      ))}
    </div>
  );
}
