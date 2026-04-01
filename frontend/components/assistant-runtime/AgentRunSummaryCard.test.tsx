import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';

import AgentRunSummaryCard from './AgentRunSummaryCard';

describe('AgentRunSummaryCard', () => {
  it('renders the richer operator summary sections', () => {
    render(
      <AgentRunSummaryCard
        summary={{
          headline: 'Paused: Handle this lead',
          title: 'Lead handled',
          bullets: ['Loaded lead context'],
          waiting_for: 'Stage outbound follow-up',
          completed: ['Loaded lead context', 'Created internal follow-up task'],
          auto_actions: ['Created internal follow-up task', 'Drafted follow-up message'],
          pending_approval: ['Stage outbound follow-up: Follow-up for Jamie Buyer'],
          insights: ['Risk: No reply in 2 days'],
          next_steps: ['Review the staged approval item: Stage outbound follow-up'],
        }}
      />,
    );

    expect(screen.getByText('Lead handled')).toBeInTheDocument();
    expect(screen.getByText('Completed')).toBeInTheDocument();
    expect(screen.getByText('Auto actions')).toBeInTheDocument();
    expect(screen.getByText('Pending approval')).toBeInTheDocument();
    expect(screen.getByText('Insights')).toBeInTheDocument();
    expect(screen.getByText('Next steps')).toBeInTheDocument();
    expect(screen.getAllByText('Created internal follow-up task')).toHaveLength(2);
  });

  it('renders cleanly inside a non-light themed wrapper', () => {
    render(
      <div data-theme="graphite">
        <AgentRunSummaryCard
          summary={{
            headline: 'Paused: Handle this lead',
            title: 'Lead handled',
            bullets: ['Loaded lead context'],
            waiting_for: 'Stage outbound follow-up',
            completed: ['Loaded lead context'],
            auto_actions: [],
            pending_approval: ['Stage outbound follow-up'],
            insights: ['Risk: No reply in 2 days'],
            next_steps: ['Review the staged approval item'],
          }}
        />
      </div>,
    );

    expect(screen.getByText('Lead handled')).toBeInTheDocument();
    expect(screen.getByText('Pending approval')).toBeInTheDocument();
    expect(screen.getByText('Review the staged approval item')).toBeInTheDocument();
  });
});
