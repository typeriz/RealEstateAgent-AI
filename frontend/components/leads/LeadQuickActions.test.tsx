import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';

import LeadQuickActions from './LeadQuickActions';

const push = jest.fn();
const dispatchAssistantWorkflow = jest.fn();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push }),
}));

jest.mock('@/lib/assistantWorkflow', () => ({
  dispatchAssistantWorkflow: (...args: unknown[]) => dispatchAssistantWorkflow(...args),
}));

jest.mock('@/components/system/systemMemory', () => ({
  recordRecentAction: jest.fn(),
}));

describe('LeadQuickActions', () => {
  beforeEach(() => {
    push.mockReset();
    dispatchAssistantWorkflow.mockReset();
  });

  it('opens fast workflows for text, task, and schedule actions', () => {
    render(
      <LeadQuickActions
        lead={{
          id: 7,
          name: 'Jamie Buyer',
          email: 'jamie@example.com',
          phone: '555-0102',
          next_best_action: 'Confirm inspection availability.',
        }}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Text' }));
    fireEvent.click(screen.getByRole('button', { name: 'Task' }));
    fireEvent.click(screen.getByRole('button', { name: 'Schedule' }));

    expect(dispatchAssistantWorkflow).toHaveBeenNthCalledWith(1, expect.objectContaining({
      type: 'lead.message',
      lead_id: 7,
      channel: 'sms',
      lead_name: 'Jamie Buyer',
      lead_context: 'Confirm inspection availability.',
    }));
    expect(dispatchAssistantWorkflow).toHaveBeenNthCalledWith(2, expect.objectContaining({
      type: 'task.create',
      related_entity_id: 7,
      lead_name: 'Jamie Buyer',
    }));
    expect(dispatchAssistantWorkflow).toHaveBeenNthCalledWith(3, expect.objectContaining({
      type: 'calendar.compose',
      title: 'Follow up with Jamie Buyer',
      lead_name: 'Jamie Buyer',
    }));
  });

  it('routes to the lead record from the open button', () => {
    render(
      <LeadQuickActions
        lead={{
          id: 11,
          name: 'Sam Seller',
        }}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Open' }));
    expect(push).toHaveBeenCalledWith('/leads/11');
  });
});
