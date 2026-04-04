import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import PipelinePage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const push = jest.fn();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push }),
  useSearchParams: () => new URLSearchParams('item=44'),
}));

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  updateJson: (...args: unknown[]) => updateJson(...args),
}));

jest.mock('@/hooks/useToastStack', () => ({
  useToastStack: () => ({
    toasts: [],
    dismissToast: jest.fn(),
    notifyError: jest.fn(),
    notifySuccess: jest.fn(),
  }),
}));

jest.mock('@/components/ui/ToastStack', () => () => null);
jest.mock('@/components/ui/RecommendationCard', () => () => <div>recommendation</div>);
jest.mock('@/components/ui/ScoreBadge', () => () => <div>score</div>);

describe('PipelinePage', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    push.mockReset();
    Element.prototype.scrollIntoView = jest.fn();

    fetchJson.mockImplementation((path: string) => {
      if (path === '/pipeline') {
        return Promise.resolve([
          {
            id: 44,
            title: '123 Main Street Purchase',
            client_name: 'Jamie Buyer',
            stage: 'offer',
            deal_value: 950000,
            probability: 0.62,
            confidence_label: 'medium',
            at_risk: true,
            days_in_stage: 5,
            next_action: 'Confirm lender docs and seller response.',
            lead_id: 7,
            listing_id: null,
            recommendations: [],
          },
        ]);
      }
      if (path === '/proactive/recommendations?surface=pipeline&limit=4') {
        return Promise.resolve([]);
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });
  });

  it('creates a recovery task with exact pipeline origin context', async () => {
    const user = userEvent.setup();
    render(<PipelinePage />);

    expect(await screen.findByText('Jamie Buyer')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Recovery Task' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/tasks', expect.objectContaining({
      origin_action_path: '/pipeline?item=44',
      notes: expect.stringContaining('Stage: offer'),
    })));
    expect(sendJson.mock.calls[0]?.[1]?.notes).toContain('Current next action: Confirm lender docs and seller response.');
  });
});
