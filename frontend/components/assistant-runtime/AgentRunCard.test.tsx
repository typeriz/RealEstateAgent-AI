import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import type { AgentRun } from '@/types/dashboard';
import AgentRunCard from './AgentRunCard';
import styles from './AgentRun.module.css';

function buildRun(overrides: Partial<AgentRun> = {}): AgentRun {
  return {
    id: 'run-1',
    session_id: 'session-1',
    status: 'awaiting_approval',
    mode: 'assist',
    goal: {
      type: 'handle_lead',
      goal: 'Handle this lead',
      scope: 'Jamie Buyer',
      source_message: 'Handle this lead',
    },
    context: {},
    plan: {
      summary: 'Review Jamie Buyer, prepare the next task, and stage outbound follow-up.',
      success_criteria: ['Lead context reviewed'],
      steps: [],
    },
    state: {
      status: 'awaiting_approval',
      current_step_index: 6,
      waiting_on: 'Stage outbound follow-up',
      last_error: null,
    },
    steps: [
      {
        id: 'step-1',
        step_index: 0,
        step_type: 'tool',
        title: 'Create internal follow-up task',
        description: 'Prepare the next internal task.',
        status: 'completed',
        tool_name: 'createTask',
        tool_arguments: {},
        result_payload: {},
        requires_approval: false,
        risk_level: 'low',
        step_group: 'Auto actions',
        execution_expectation: 'auto',
        created_at: new Date().toISOString(),
      },
      {
        id: 'step-2',
        step_index: 1,
        step_type: 'approval',
        title: 'Stage outbound follow-up',
        description: 'Pause before sending the follow-up.',
        status: 'awaiting_approval',
        tool_name: 'sendLeadMessage',
        tool_arguments: { lead_reference: '1', channel: 'sms' },
        result_payload: { preview: { subject: 'Follow-up for Jamie Buyer' } },
        requires_approval: true,
        risk_level: 'high',
        step_group: 'Pending approval',
        execution_expectation: 'approval',
        approval_action_id: 'step-2',
        created_at: new Date().toISOString(),
      },
    ],
    summary: {
      headline: 'Paused: Handle this lead',
      title: 'Lead handled',
      bullets: ['Created internal follow-up task'],
      waiting_for: 'Stage outbound follow-up',
      completed: ['Created internal follow-up task'],
      auto_actions: ['Created internal follow-up task'],
      pending_approval: ['Stage outbound follow-up: Follow-up for Jamie Buyer'],
      insights: ['Risk: No reply in 2 days'],
      next_steps: ['Review the staged approval item: Stage outbound follow-up'],
    },
    pending_decision: {
      target_step_id: 'step-2',
      title: 'Stage outbound follow-up',
      preview: { subject: 'Follow-up for Jamie Buyer' },
    },
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    completed_at: null,
    ...overrides,
  };
}

describe('AgentRunCard', () => {
  it('renders badge, progress, summary, and pending approval together', async () => {
    const user = userEvent.setup();

    render(<AgentRunCard run={buildRun()} onDecision={jest.fn()} />);

    expect(screen.getByText('Lead')).toBeInTheDocument();
    expect(screen.getByText('1/2 steps')).toBeInTheDocument();
    expect(screen.getByText('Lead handled')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Confirm' })).toBeInTheDocument();
    expect(screen.getByText('high risk')).toBeInTheDocument();
    expect(screen.getByText('approval')).toBeInTheDocument();
    expect(screen.getByText('sendLeadMessage')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Hide plan' }));
    expect(screen.queryByText('sendLeadMessage')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Show plan' }));
    expect(screen.getByText('sendLeadMessage')).toBeInTheDocument();
  });

  it('renders the shared runtime card inside a chrome-themed wrapper', () => {
    const { container } = render(
      <div data-theme="chrome">
        <AgentRunCard run={buildRun()} onDecision={jest.fn()} />
      </div>,
    );

    expect(screen.getByText('Lead handled')).toBeInTheDocument();
    expect(container.querySelector(`.${styles.card}`)).not.toBeNull();
    expect(screen.queryByText('0/2 steps')).not.toBeInTheDocument();
    expect(screen.getByText('1/2 steps')).toBeInTheDocument();
  });

  it('shows the last runtime error when a run has failed', () => {
    render(<AgentRunCard run={buildRun({
      status: 'failed',
      state: {
        status: 'failed',
        current_step_index: 1,
        waiting_on: null,
        last_error: 'Assistant run failed: Stream connection dropped',
      },
    })} onDecision={jest.fn()} />);

    expect(screen.getAllByText('Assistant run failed: Stream connection dropped')).toHaveLength(2);
    expect(screen.getByText('failed')).toBeInTheDocument();
  });
});
