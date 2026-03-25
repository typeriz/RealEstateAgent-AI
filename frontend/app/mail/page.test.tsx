import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import MailPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
}));

describe('MailPage', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    window.sessionStorage.clear();
    window.history.replaceState({}, '', '/mail');

    fetchJson.mockImplementation((path: string) => {
      if (path === '/integrations/mail') {
        return Promise.resolve({ providers: [], callback_ready: false, message: '' });
      }
      if (path === '/dashboard/stats') {
        return Promise.resolve({ recommendations: [], hot_leads: [], at_risk_deals: [] });
      }
      if (path === '/integrations/mail/messages') {
        return Promise.resolve({ messages: [] });
      }
      if (path === '/integrations/mail/drafts') {
        return Promise.resolve({ drafts: [] });
      }
      if (path === '/integrations/mail/drafts/draft-1') {
        return Promise.resolve({
          id: 'draft-1',
          to_email: 'client@example.com',
          subject: 'Follow-up',
          body: 'Checking in.',
          status: 'draft',
        });
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });
  });

  it('opens an assistant-created draft and supports save/send actions', async () => {
    window.sessionStorage.setItem('assistant-workflow', JSON.stringify({ type: 'mail.draft', draft_id: 'draft-1' }));
    sendJson
      .mockResolvedValueOnce({ id: 'draft-1', to_email: 'client@example.com', subject: 'Follow-up', body: 'Checking in.', status: 'draft' })
      .mockResolvedValueOnce({ draft: { id: 'draft-1', to_email: 'client@example.com', subject: 'Follow-up', body: 'Checking in.', status: 'sent' }, provider: 'gmail' });

    const user = userEvent.setup();
    render(<MailPage />);

    expect(await screen.findByDisplayValue('client@example.com')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Follow-up')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Save Draft' }));
    await user.click(screen.getByRole('button', { name: 'Send Email' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/integrations/mail/drafts/draft-1/send', {}));
  });
});
