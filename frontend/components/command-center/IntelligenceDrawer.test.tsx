import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';

import IntelligenceDrawer from './IntelligenceDrawer';

const preparePriorityAction = jest.fn();
const prepareBulkActions = jest.fn();
const refresh = jest.fn();
let consoleErrorSpy: jest.SpyInstance;

jest.mock('@/hooks/useDailyBrief', () => ({
  useDailyBrief: () => ({
    brief: {
      summary: 'You have work to review.',
      hot_leads_count: 1,
      overdue_tasks_count: 2,
      upcoming_events_count: 0,
      deals_at_risk_count: 1,
      unread_messages_count: 0,
      pending_documents_count: 0,
      generated_at: '2026-03-29T12:00:00Z',
      priority_items: [
        {
          id: 'priority-1',
          type: 'task',
          title: 'Task Overdue: Confirm twilight showing schedule',
          urgency: 'critical',
          description: 'This task was due 14h ago.',
          tool_name: 'updateTask',
          tool_arguments: {
            task_id: 42,
            due_date: '2026-03-30T10:00:00Z',
          },
        },
        {
          id: 'priority-2',
          type: 'reply',
          title: 'Hot Lead: Follow up with Elena',
          urgency: 'high',
          description: 'Elena asked for financing help.',
          tool_name: 'sendLeadMessage',
          tool_arguments: {
            lead_reference: '12',
            channel: 'sms',
          },
        },
      ],
    },
    loading: false,
    error: null,
    refresh,
    preparePriorityAction,
    prepareBulkActions,
  }),
}));

describe('IntelligenceDrawer', () => {
  beforeEach(() => {
    preparePriorityAction.mockReset();
    prepareBulkActions.mockReset();
    refresh.mockReset();
    consoleErrorSpy = jest.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    consoleErrorSpy.mockRestore();
  });

  it('explains that priority actions only stage review cards', () => {
    render(
      <IntelligenceDrawer
        sessionId="session-1"
        recommendations={[]}
        onApplyPrompt={jest.fn()}
        onUpdateRecommendation={jest.fn()}
        onActionPrepared={jest.fn()}
        onBulkActionsPrepared={jest.fn()}
      />,
    );

    expect(screen.getByText(/nothing is updated or sent until you confirm it there/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Queue 2 urgent' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Review task update' })).toBeInTheDocument();
    expect(screen.getByText(/next click adds a task update to 2026-03-30t10:00:00z to chat for review/i)).toBeInTheDocument();
  });

  it('opens a preview panel before preparing bulk review cards', async () => {
    const onBulkActionsPrepared = jest.fn();
    prepareBulkActions.mockResolvedValue([{ id: 'bulk-1' }]);

    render(
      <IntelligenceDrawer
        sessionId="session-1"
        recommendations={[]}
        onApplyPrompt={jest.fn()}
        onUpdateRecommendation={jest.fn()}
        onActionPrepared={jest.fn()}
        onBulkActionsPrepared={onBulkActionsPrepared}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Queue 2 urgent' }));

    expect(screen.getByText('Queue urgent actions')).toBeInTheDocument();
    expect(prepareBulkActions).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'Add to Chat' }));

    await waitFor(() => {
      expect(prepareBulkActions).toHaveBeenCalledWith(['priority-1', 'priority-2']);
      expect(onBulkActionsPrepared).toHaveBeenCalledWith([{ id: 'bulk-1' }]);
      expect(screen.queryByText('Queue urgent actions')).not.toBeInTheDocument();
    });
  });

  it('prepares a single priority through the review flow', async () => {
    preparePriorityAction.mockResolvedValue({ id: 'message-1' });
    const onActionPrepared = jest.fn();

    render(
      <IntelligenceDrawer
        sessionId="session-1"
        recommendations={[]}
        onApplyPrompt={jest.fn()}
        onUpdateRecommendation={jest.fn()}
        onActionPrepared={onActionPrepared}
        onBulkActionsPrepared={jest.fn()}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Review task update' }));

    await waitFor(() => {
      expect(preparePriorityAction).toHaveBeenCalledWith('priority-1');
      expect(onActionPrepared).toHaveBeenCalledWith({ id: 'message-1' });
    });
  });

  it('shows a visible inline error when a single review action fails', async () => {
    preparePriorityAction.mockRejectedValue(new Error('Prepare failed'));

    render(
      <IntelligenceDrawer
        sessionId="session-1"
        recommendations={[]}
        onApplyPrompt={jest.fn()}
        onUpdateRecommendation={jest.fn()}
        onActionPrepared={jest.fn()}
        onBulkActionsPrepared={jest.fn()}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Review task update' }));

    expect(await screen.findByText('Prepare failed')).toBeInTheDocument();
    expect(consoleErrorSpy).toHaveBeenCalledWith('Failed to prepare priority:', expect.any(Error));
  });
});
