import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import LearningInsightsPanel from './LearningInsightsPanel';

describe('LearningInsightsPanel', () => {
  it('renders learning insights sections and refresh action', async () => {
    const user = userEvent.setup();
    const onRefresh = jest.fn();

    render(
      <LearningInsightsPanel
        loading={false}
        onRefresh={onRefresh}
        insights={{
          learning_enabled: true,
          summary: 'The assistant is using recent outcomes to improve timing and message style.',
          highlights: ['Short messages are getting faster replies.'],
          message_insights: ['Email follow-ups within 4 hours perform best.'],
          priority_insights: ['Overdue hot leads are being ranked higher.'],
          auto_mode_insights: ['Safe internal tasks are consistently succeeding.'],
          sample_count: 18,
          updated_at: '2026-04-01T17:00:00Z',
        }}
      />,
    );

    expect(screen.getByText('Learning Insights')).toBeInTheDocument();
    expect(screen.getByText(/18 signals/i)).toBeInTheDocument();
    expect(screen.queryByText('Highlights')).not.toBeInTheDocument();
    expect(screen.queryByText('Message Patterns')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Details' }));

    expect(screen.getByText('Highlights')).toBeInTheDocument();
    expect(screen.getByText('Message Patterns')).toBeInTheDocument();
    expect(screen.getByText('Priority Patterns')).toBeInTheDocument();
    expect(screen.getByText('Auto Mode')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Refresh' }));
    expect(onRefresh).toHaveBeenCalledTimes(1);
  });

  it('renders a safe fallback when no learning data is available yet', () => {
    render(<LearningInsightsPanel insights={null} loading={false} />);

    expect(screen.getByText('The assistant is still gathering outcome data.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Refresh' })).not.toBeInTheDocument();
  });
});
