import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';

import type { AssistantTranscriptMessage } from '@/types/dashboard';
import ChatMessage from './ChatMessage';

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn() }),
}));

jest.mock('@/lib/assistantWorkflow', () => ({
  dispatchAssistantWorkflow: jest.fn(),
  persistAssistantWorkflow: jest.fn(),
}));

function baseMessage(actions: AssistantTranscriptMessage['actions']): AssistantTranscriptMessage {
  return {
    id: 'm1',
    role: 'assistant',
    content: 'Running scenarios now.',
    suggested_prompts: [],
    actions,
    attachments: [],
    created_at: new Date().toISOString(),
  };
}

describe('ChatMessage mortgage rendering', () => {
  it('renders combined multi-scenario mortgage comparison from multiple actions', () => {
    const message = baseMessage([
      {
        id: 'a1',
        tool_name: 'calculateMortgageScenario',
        title: 'Mortgage scenario calculated',
        description: 'Estimated total monthly payment is $5,122.',
        status: 'completed',
        requires_confirmation: false,
        route: '/finance',
        result_payload: {
          scenario_label: '30-Year Fixed',
          scenario_type: 'fixed',
          annual_rate_percent: 6.5,
          loan_amount: 821000,
          down_payment_percent: 31.6,
          total_monthly_payment: 5122,
        },
      },
      {
        id: 'a2',
        tool_name: 'calculateMortgageScenario',
        title: 'Mortgage scenario calculated',
        description: 'Estimated total monthly payment is $7,180.',
        status: 'completed',
        requires_confirmation: false,
        route: '/finance',
        result_payload: {
          scenario_label: '15-Year Fixed',
          scenario_type: 'fixed',
          annual_rate_percent: 6.1,
          loan_amount: 821000,
          down_payment_percent: 31.6,
          total_monthly_payment: 7180,
        },
      },
    ]);

    render(<ChatMessage message={message} />);

    expect(screen.getByText('Mortgage scenarios compared')).toBeInTheDocument();
    expect(screen.getByText('30-Year Fixed')).toBeInTheDocument();
    expect(screen.getByText('15-Year Fixed')).toBeInTheDocument();
  });

  it('renders ARM note when mortgage scenario is ARM', () => {
    const message = baseMessage([
      {
        id: 'a3',
        tool_name: 'calculateMortgageScenario',
        title: 'Mortgage scenario calculated',
        description: 'Estimated total monthly payment is $4,980.',
        status: 'completed',
        requires_confirmation: false,
        route: '/finance',
        result_payload: {
          scenario_label: '5/6 ARM',
          scenario_type: 'arm',
          annual_rate_percent: 5.75,
          loan_amount: 821000,
          down_payment_percent: 31.6,
          total_monthly_payment: 4980,
          arm_note: 'Initial rate shown; payment may adjust after fixed period.',
        },
      },
    ]);

    render(<ChatMessage message={message} />);

    expect(screen.getByText('5/6 ARM')).toBeInTheDocument();
    expect(screen.getByText('Initial rate shown; payment may adjust after fixed period.')).toBeInTheDocument();
  });
});
