import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import MailPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const sendFormData = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  sendFormData: (...args: unknown[]) => sendFormData(...args),
}));

describe('MailPage', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    sendFormData.mockReset();
    window.sessionStorage.clear();
    window.history.replaceState({}, '', '/mail');
    window.confirm = jest.fn(() => true);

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

  it('shows a delete draft pill in compose and removes the draft', async () => {
    fetchJson.mockImplementation((path: string, init?: RequestInit) => {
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
      if (path === '/integrations/mail/drafts/draft-1' && init?.method === 'DELETE') {
        return Promise.resolve({ id: 'draft-1', deleted: true });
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

    window.sessionStorage.setItem('assistant-workflow', JSON.stringify({ type: 'mail.draft', draft_id: 'draft-1' }));

    const user = userEvent.setup();
    render(<MailPage />);

    expect(await screen.findByDisplayValue('client@example.com')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Delete Draft' }));

    await waitFor(() => expect(fetchJson).toHaveBeenCalledWith('/integrations/mail/drafts/draft-1', { method: 'DELETE' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Delete Draft' })).not.toBeInTheDocument());
  });

  it('shows delete draft for unsaved compose content and discards locally', async () => {
    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: 'Compose' }));

    const subjectInput = screen.getByPlaceholderText('Subject');
    await user.type(subjectInput, 'Test subject');

    expect(screen.getByRole('button', { name: 'Delete Draft' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Delete Draft' }));

    await waitFor(() => expect(screen.queryByPlaceholderText('Subject')).not.toBeInTheDocument());
  });

  it('lets draft queue entries be deleted directly', async () => {
    fetchJson.mockImplementation((path: string, init?: RequestInit) => {
      if (path === '/integrations/mail') {
        return Promise.resolve({ providers: [], callback_ready: false, message: '' });
      }
      if (path === '/dashboard/stats') {
        return Promise.resolve({ recommendations: [], hot_leads: [], at_risk_deals: [] });
      }
      if (path === '/integrations/mail/messages') {
        return Promise.resolve({ messages: [] });
      }
      if (path === '/integrations/mail/drafts/draft-1' && init?.method === 'DELETE') {
        return Promise.resolve({ id: 'draft-1', deleted: true });
      }
      if (path === '/integrations/mail/drafts') {
        return Promise.resolve({
          drafts: [
            {
              id: 'draft-1',
              to_email: 'client@example.com',
              subject: 'Follow-up',
              body: 'Checking in.',
              status: 'draft',
            },
          ],
        });
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });

    const user = userEvent.setup();
    render(<MailPage />);

    expect(await screen.findByText('Follow-up')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Delete' }));

    await waitFor(() => expect(fetchJson).toHaveBeenCalledWith('/integrations/mail/drafts/draft-1', { method: 'DELETE' }));
  });

  it('decodes provider text and strips quoted reply noise in inbox rendering', async () => {
    fetchJson.mockImplementation((path: string) => {
      if (path === '/integrations/mail') {
        return Promise.resolve({ providers: [], callback_ready: false, message: '' });
      }
      if (path === '/dashboard/stats') {
        return Promise.resolve({ recommendations: [], hot_leads: [], at_risk_deals: [] });
      }
      if (path === '/integrations/mail/messages') {
        return Promise.resolve({
          account_email: 'ziza.mailer@gmail.com',
          messages: [
            {
              id: 'msg-1',
              from_: 'Rzwan Aziz &lt;typeriz@gmail.com&gt;',
              subject: 'Re: test email',
              preview:
                'Ok Got it On Mon, Mar 30, 2026 at 11:56 AM &lt;ziza.mailer@gmail.com&gt; wrote: hi Riz, im testing my email out',
              received_at: '2026-03-30T19:10:25Z',
            },
          ],
        });
      }
      if (path === '/integrations/mail/drafts') {
        return Promise.resolve({ drafts: [] });
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });

    render(<MailPage />);

    expect(await screen.findByText('Rzwan Aziz')).toBeInTheDocument();
    expect(screen.getAllByText('typeriz@gmail.com')).toHaveLength(2);
    expect(screen.getAllByText('Ok Got it')[0]).toBeInTheDocument();
    expect(screen.queryByText(/&lt;ziza\.mailer@gmail\.com&gt;/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/On Mon, Mar 30, 2026/i)).not.toBeInTheDocument();
  });

  it('creates a draft if needed and uploads manual attachments from the composer', async () => {
    sendJson.mockResolvedValueOnce({
      id: 'draft-new',
      to_email: '',
      subject: 'Attachment draft',
      body: 'Please see attached.',
      status: 'draft',
      download_attachments: [],
    });
    sendFormData.mockResolvedValueOnce({
      id: 'draft-new',
      to_email: '',
      subject: 'Attachment draft',
      body: 'Please see attached.',
      status: 'draft',
      download_attachments: [
        {
          id: 'file-1',
          filename: 'contract.pdf',
          category: 'pdf',
          source_label: 'mail_upload',
          file_url: '/api/downloads/file-1/file',
          app_url: '/downloads?download=file-1',
        },
      ],
    });

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: 'Compose' }));

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInput).toBeInTheDocument();

    await user.upload(fileInput, new File(['pdf'], 'contract.pdf', { type: 'application/pdf' }));

    await waitFor(() => {
      expect(sendJson).toHaveBeenCalledWith('/integrations/mail/drafts', {
        draft_id: undefined,
        to_email: null,
        subject: 'Attachment draft',
        body: 'Please see attached.',
        tone: 'professional and warm',
      });
    });

    await waitFor(() => {
      expect(sendFormData).toHaveBeenCalled();
    });
  });
});
