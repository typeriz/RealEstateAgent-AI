'use client';

import type { AgentRunStep } from '@/types/dashboard';
import styles from './AgentRun.module.css';

type Props = {
  steps: AgentRunStep[];
};

export default function AgentStepList({ steps }: Props) {
  const groupedSteps = steps.reduce<Array<{ label: string; steps: AgentRunStep[] }>>((groups, step) => {
    const label = step.step_group || 'Plan';
    const existing = groups.find((group) => group.label === label);
    if (existing) {
      existing.steps.push(step);
      return groups;
    }
    groups.push({ label, steps: [step] });
    return groups;
  }, []);

  return (
    <div className={styles.stepList}>
      {groupedSteps.map((group) => (
        <section key={group.label} className={styles.stepGroup}>
          <div className={styles.stepGroupTitle}>{group.label}</div>
          {group.steps.map((step) => (
            <div key={step.id} className={styles.step} data-status={step.status}>
              <span className={styles.stepIndex}>{step.step_index + 1}</span>
              <div className={styles.stepBody}>
                <div className={styles.stepTitle}>{step.title}</div>
                {step.description ? <div className={styles.stepDescription}>{step.description}</div> : null}
                <div className={styles.stepMetaRow}>
                  {step.tool_name ? <span className={styles.stepMetaPill}>{step.tool_name}</span> : null}
                  {step.risk_level ? <span className={styles.stepMetaPill}>{step.risk_level} risk</span> : null}
                  {step.execution_expectation ? <span className={styles.stepMetaPill}>{step.execution_expectation}</span> : null}
                </div>
                {step.error_message ? <div className={styles.stepMeta}>{step.error_message}</div> : null}
              </div>
              <span className={styles.stepStatus}>{step.status.replace(/_/g, ' ')}</span>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
