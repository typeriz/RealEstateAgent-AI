import '@testing-library/jest-dom';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import MailPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const sendFormData = jest.fn();
const downloadBlobFile = jest.fn();
const openBlobFile = jest.fn();
const resolveApiUrl = jest.fn((path: string) => `resolved:${path}`);

jest.mock('@/lib/api', () => ({
  fetchJson: (path: string, init?: RequestInit) => fetchJson(path, init),
  sendJson: (path: string, body?: unknown) => sendJson(path, body),
  updateJson: (path: string, body?: unknown, init?: RequestInit) => updateJson(path, body, init),
  sendFormData: (path: string, body: FormData) => sendFormData(path, body),
  downloadBlobFile: (url: string, filename: string) => downloadBlobFile(url, filename),
  openBlobFile: (url: string, filename: string) => openBlobFile(url, filename),
  resolveApiUrl: (path: string) => resolveApiUrl(path),
}));

describe('MailPage', () => {
  let integrationsResponse: Record<string, unknown>;
  let dashboardResponse: Record<string, unknown>;
  let messagesResponse: Record<string, unknown>;
  let sentMessagesResponse: Record<string, unknown>;
  let draftsResponse: { drafts: Array<Record<string, unknown>> };
  let signatureResponse: Record<string, unknown>;

  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    sendFormData.mockReset();
    downloadBlobFile.mockReset();
    openBlobFile.mockReset();
    resolveApiUrl.mockClear();
    window.sessionStorage.clear();
    window.history.replaceState({}, '', '/mail');
    window.confirm = jest.fn(() => true);

    integrationsResponse = { providers: [], callback_ready: false, message: '' };
    dashboardResponse = { recommendations: [], hot_leads: [], at_risk_deals: [] };
    messagesResponse = { messages: [] };
    sentMessagesResponse = { messages: [] };
    draftsResponse = { drafts: [] };
    signatureResponse = {
      sign_off: null,
      name: null,
      title: null,
      mls_id: null,
      phone: null,
      brokerage_label: null,
      sender_email: null,
      text_preview: '',
      html_preview: '',
      logo: null,
    };

    fetchJson.mockImplementation((path: string, init?: RequestInit) => {
      if (path === '/integrations/mail') {
        return Promise.resolve(integrationsResponse);
      }
      if (path === '/dashboard/stats') {
        return Promise.resolve(dashboardResponse);
      }
      if (path === '/integrations/mail/messages') {
        return Promise.resolve(messagesResponse);
      }
      if (path === '/integrations/mail/messages?folder=sent') {
        return Promise.resolve(sentMessagesResponse);
      }
      if (path === '/integrations/mail/drafts') {
        return Promise.resolve(draftsResponse);
      }
      if (path === '/integrations/mail/signature') {
        return Promise.resolve(signatureResponse);
      }
      if (path === '/integrations/mail/drafts/draft-1' && init?.method === 'DELETE') {
        draftsResponse = { drafts: draftsResponse.drafts.filter((draft) => draft.id !== 'draft-1') };
        return Promise.resolve({ id: 'draft-1', deleted: true });
      }
      if (path === '/integrations/mail/drafts/draft-2' && init?.method === 'DELETE') {
        draftsResponse = { drafts: draftsResponse.drafts.filter((draft) => draft.id !== 'draft-2') };
        return Promise.resolve({ id: 'draft-2', deleted: true });
      }
      if (path === '/integrations/mail/drafts/draft-1') {
        return Promise.resolve({
          id: 'draft-1',
          to_email: 'client@example.com',
          subject: 'Draft follow-up',
          body: 'Checking in.',
          status: 'draft',
        });
      }
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });
  });

  it('defaults to inbox for a connected provider and lets folder buttons filter the center list', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    messagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'msg-1',
          from_: 'General Sender <general@example.com>',
          subject: 'General hello',
          preview: 'Just a note',
          received_at: '2026-03-30T18:10:25Z',
        },
        {
          id: 'msg-2',
          from_: 'Security Team <security@example.com>',
          subject: 'Security alert',
          preview: 'Action required today',
          received_at: '2026-03-30T19:10:25Z',
        },
        {
          id: 'msg-3',
          from_: 'Amber Farooqui <amber@example.com>',
          subject: 'Showing availability',
          preview: 'Can we schedule a tour this week?',
          received_at: '2026-03-30T20:10:25Z',
        },
      ],
    };

    const user = userEvent.setup();
    render(<MailPage />);

    await screen.findByText('General hello');
    await waitFor(() => expect(screen.getAllByRole('button', { name: /Inbox/i })[0]).toHaveAttribute('aria-pressed', 'true'));

    const listSection = screen.getByText('Viewing');
    const listPane = listSection.closest('section');
    expect(listPane).not.toBeNull();
    expect(within(listPane as HTMLElement).getByText('General hello')).toBeInTheDocument();

    await user.click(screen.getAllByRole('button', { name: /Priority/i })[0]);
    expect(within(listPane as HTMLElement).getByText('Security alert')).toBeInTheDocument();
    expect(within(listPane as HTMLElement).queryByText('General hello')).not.toBeInTheDocument();

    await user.click(screen.getAllByRole('button', { name: /Follow-ups/i })[0]);
    expect(within(listPane as HTMLElement).getByText('Showing availability')).toBeInTheDocument();
    expect(within(listPane as HTMLElement).queryByText('Security alert')).not.toBeInTheDocument();
  });

  it('shows folder-specific empty states when a filtered view has no items', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: /Follow-ups/i }));
    expect(screen.getByText('No follow-up threads are waiting on you right now.')).toBeInTheDocument();
  });

  it('shows a connect-your-first-mailbox workbench when no provider is connected', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: false,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: null,
        },
        {
          provider: 'outlook',
          label: 'Outlook',
          connected: false,
          configured: true,
          authorize_path: '/integrations/mail/outlook/authorize',
          scopes: ['openid', 'email', 'profile', 'Mail.Read'],
          account_email: null,
        },
      ],
      callback_ready: true,
      message: '',
    };

    render(<MailPage />);

    expect(await screen.findByRole('heading', { name: 'Connect your first mailbox' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Connect Gmail' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Connect Outlook' })).toBeInTheDocument();
    expect(screen.getByText('See live inbox and sent mail')).toBeInTheDocument();
    expect(screen.getByText('Draft replies with thread context')).toBeInTheDocument();
  });

  it('uses link semantics for Downloads and labeled composer fields', async () => {
    const user = userEvent.setup();
    render(<MailPage />);

    await screen.findByText('Draft Queue');
    expect(screen.getByRole('link', { name: 'Downloads' })).toHaveAttribute('href', '/downloads');

    await user.click(screen.getByRole('button', { name: 'Compose' }));

    expect(screen.getByLabelText('Recipient email')).toHaveAttribute('type', 'email');
    expect(screen.getByLabelText('Recipient email')).toHaveAttribute('autocomplete', 'email');
    expect(screen.getByLabelText('Recipient email')).toHaveAttribute('spellcheck', 'false');
    expect(screen.getByLabelText('Email subject')).toHaveAttribute('name', 'subject');
    expect(screen.getByLabelText('Email body')).toHaveAttribute('name', 'body');
  });

  it('uses named signature fields and a typed phone input', async () => {
    render(<MailPage />);

    await screen.findByText('Signature');

    expect(screen.getByLabelText('Sign-off')).toHaveAttribute('name', 'sign_off');
    expect(screen.getByLabelText('Signature name')).toHaveAttribute('name', 'name');
    expect(screen.getByLabelText('Phone')).toHaveAttribute('type', 'tel');
    expect(screen.getByLabelText('Phone')).toHaveAttribute('autocomplete', 'tel');
    expect(screen.getByLabelText('Brokerage label')).toHaveAttribute('name', 'brokerage_label');
  });

  it('shows sent mail as a first-class provider folder', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    sentMessagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'sent-1',
          from_: 'Demo Client <client@example.test>',
          subject: 'Test sent folder',
          preview: 'Following up with the sent mailbox.',
          received_at: '2026-03-31T18:10:25Z',
        },
      ],
    };

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: /Sent/i }));
    expect(await screen.findAllByText('Test sent folder')).toHaveLength(2);
    expect(screen.getAllByText('client@example.test')).toHaveLength(2);
  });

  it('renders provider attachments and saves them into Downloads', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    messagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'msg-attachment',
          from_: 'Jordan Avery <client@example.test>',
          subject: 'Testing download',
          preview: 'Please review the attached disclosure.',
          received_at: '2026-04-02T13:51:00Z',
          attachments: [
            {
              id: 'att-1',
              filename: 'disclosure.pdf',
              mime_type: 'application/pdf',
              size: 2048,
              is_inline: true,
            },
          ],
        },
      ],
    };
    sendJson.mockResolvedValueOnce({
      provider: 'gmail',
      account_email: 'ziza.mailer@gmail.com',
      message_id: 'msg-attachment',
      attachment_id: 'att-1',
      already_saved: false,
      download: {
        id: 'download-1',
        filename: 'disclosure.pdf',
        app_url: '/downloads?download=download-1',
      },
    });

    const user = userEvent.setup();
    render(<MailPage />);

    expect(await screen.findByText('disclosure.pdf')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Save to Downloads' }));

    await waitFor(() =>
      expect(sendJson).toHaveBeenCalledWith('/integrations/mail/messages/msg-attachment/attachments/att-1/save', {}),
    );
    expect(await screen.findByRole('link', { name: 'Open in Downloads' })).toBeInTheDocument();
  });

  it('builds proposal download links from the active backend origin instead of a fixed loopback host', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    draftsResponse = {
      drafts: [
        {
          id: 'draft-1',
          to_email: 'client@example.com',
          subject: 'Proposal',
          body: 'Attached.',
          status: 'draft',
          proposal_sheets: [
            {
              id: 'proposal-1',
              title: 'Buyer options',
              file_name: 'buyer-options.xlsx',
              summary: 'Three scenarios',
              download_path: '/integrations/mail/proposals/proposal-1/download',
            },
          ],
        },
      ],
    };

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByText('Proposal'));

    const workbookLink = await screen.findByRole('link', { name: 'Workbook' });
    const pdfLink = await screen.findByRole('link', { name: 'PDF' });

    expect(resolveApiUrl).toHaveBeenCalledWith('/api/integrations/mail/proposals/proposal-1/download');
    expect(resolveApiUrl).toHaveBeenCalledWith('/api/integrations/mail/proposals/proposal-1/download?format=pdf');
    expect(workbookLink).toHaveAttribute('href', 'resolved:/api/integrations/mail/proposals/proposal-1/download');
    expect(pdfLink).toHaveAttribute('href', 'resolved:/api/integrations/mail/proposals/proposal-1/download?format=pdf');
  });

  it('refreshes provider messages on demand', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    messagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'msg-refresh',
          from_: 'Refresh Sender <refresh@example.com>',
          subject: 'Before refresh',
          preview: 'Waiting for update',
          received_at: '2026-04-02T13:00:00Z',
        },
      ],
    };

    const user = userEvent.setup();
    render(<MailPage />);

    expect((await screen.findAllByText('Before refresh')).length).toBeGreaterThanOrEqual(1);
    const baselineCalls = fetchJson.mock.calls.filter(([path]) => path === '/integrations/mail/messages').length;

    await user.click(screen.getByRole('button', { name: 'Refresh' }));

    await waitFor(() =>
      expect(fetchJson.mock.calls.filter(([path]) => path === '/integrations/mail/messages').length).toBeGreaterThan(baselineCalls),
    );
  });

  it('shows drafts as a first-class folder and opens them in compose mode', async () => {
    draftsResponse = {
      drafts: [
        {
          id: 'draft-1',
          to_email: 'client@example.com',
          subject: 'Draft follow-up',
          body: 'Checking in.',
          status: 'draft',
        },
      ],
    };

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: /Drafts/i }));

    const listSection = screen.getByText('Viewing').closest('section');
    expect(within(listSection as HTMLElement).getByText('Draft follow-up')).toBeInTheDocument();
    expect(await screen.findByDisplayValue('client@example.com')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Draft follow-up')).toBeInTheDocument();
    expect(screen.getByText('Draft ready to send')).toBeInTheDocument();
  });

  it('opens an assistant-created draft and supports save and send actions', async () => {
    window.sessionStorage.setItem('assistant-workflow', JSON.stringify({ type: 'mail.draft', draft_id: 'draft-1' }));
    sendJson
      .mockResolvedValueOnce({ id: 'draft-1', to_email: 'client@example.com', subject: 'Draft follow-up', body: 'Checking in.', status: 'draft' })
      .mockResolvedValueOnce({ draft: { id: 'draft-1', to_email: 'client@example.com', subject: 'Draft follow-up', body: 'Checking in.', status: 'sent' }, provider: 'gmail' });

    const user = userEvent.setup();
    render(<MailPage />);

    expect(await screen.findByDisplayValue('client@example.com')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Draft follow-up')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Save Draft' }));
    await user.click(screen.getByRole('button', { name: 'Send Email' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/integrations/mail/drafts/draft-1/send', {}));
  });

  it('loads signature settings, saves updates, and keeps the composer body separate', async () => {
    signatureResponse = {
      sign_off: 'Best regards,',
      name: 'Demo Agent',
      title: 'Realtor',
      mls_id: 'CA DRE 01234567',
      phone: '555-111-2222',
      brokerage_label: 'Demo Realty',
      sender_email: 'agent@example.com',
      text_preview: 'Best regards,\nDemo Agent\nRealtor\nCA DRE 01234567\n555-111-2222\nDemo Realty\nagent@example.com',
      html_preview: '<p>Best regards,<br>Demo Agent</p>',
      logo: null,
    };
    updateJson.mockResolvedValueOnce({
      sign_off: 'Warmly,',
      name: 'Demo Agent',
      title: 'Realtor',
      mls_id: 'CA DRE 01234567',
      phone: '555-111-2222',
      brokerage_label: 'Demo Realty',
      sender_email: 'agent@example.com',
      text_preview: 'Warmly,\nDemo Agent',
      html_preview: '<p>Warmly,<br>Demo Agent</p>',
      logo: null,
    });

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: 'Compose' }));
    const bodyField = screen.getByLabelText('Email body');
    await user.type(bodyField, 'Original mail body');

    expect(await screen.findByDisplayValue('Best regards,')).toBeInTheDocument();
    const nameField = screen.getByLabelText('Signature name');
    await user.clear(nameField);
    await user.type(nameField, 'Demo Agent');
    const signOffField = screen.getByLabelText('Sign-off');
    await user.clear(signOffField);
    await user.type(signOffField, 'Warmly,');
    await user.click(screen.getByRole('button', { name: 'Save Signature' }));

    await waitFor(() => expect(updateJson).toHaveBeenCalledTimes(1));
    expect(updateJson.mock.calls[0]?.[0]).toBe('/integrations/mail/signature');
    expect(updateJson.mock.calls[0]?.[1]).toEqual({
      sign_off: 'Warmly,',
      name: 'Demo Agent',
      title: 'Realtor',
      mls_id: 'CA DRE 01234567',
      phone: '555-111-2222',
      brokerage_label: 'Demo Realty',
      clear_logo: false,
    });
    expect(bodyField).toHaveValue('Original mail body');
    expect(screen.getByText('Signature is auto-applied on send and stays out of the draft body.')).toBeInTheDocument();
  });

  it('rewrites signature logo preview URLs through the active API origin', async () => {
    signatureResponse = {
      sign_off: 'Best regards,',
      name: 'Demo Agent',
      title: 'Realtor',
      mls_id: 'CA DRE 01234567',
      phone: null,
      brokerage_label: null,
      sender_email: 'agent@example.com',
      text_preview: 'Best regards,\nDemo Agent',
      html_preview:
        '<div><p>Best regards,<br>Demo Agent</p><img src="http://localhost:8000/api/downloads/logo-1/file" alt="Signature logo" /></div>',
      logo: {
        id: 'logo-1',
        filename: 'logo.png',
        mime_type: 'image/png',
        file_url: '/api/downloads/logo-1/file',
        app_url: '/downloads?download=logo-1',
      },
    };

    render(<MailPage />);

    const image = await screen.findByAltText('Signature logo');
    expect(resolveApiUrl).toHaveBeenCalledWith('/api/downloads/logo-1/file');
    expect(image).toHaveAttribute('src', 'resolved:/api/downloads/logo-1/file');
  });

  it('blocks send for an invalid recipient, shows inline validation, and still allows save draft', async () => {
    sendJson.mockResolvedValue({
      id: 'draft-invalid',
      to_email: 'not-an-email',
      subject: 'Invalid recipient',
      body: 'Still draftable.',
      status: 'draft',
    });

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: 'Compose' }));
    const recipientInput = screen.getByPlaceholderText('recipient@example.com');
    await user.type(recipientInput, 'not-an-email');
    await user.type(screen.getByPlaceholderText('Subject'), 'Invalid recipient');
    await user.type(screen.getByLabelText('Email body'), 'Still draftable.');

    await user.click(screen.getByRole('button', { name: 'Save Draft' }));
    await waitFor(() =>
      expect(sendJson).toHaveBeenCalledWith('/integrations/mail/drafts', {
        draft_id: undefined,
        to_email: 'not-an-email',
        subject: 'Invalid recipient',
        body: 'Still draftable.',
        tone: 'professional and warm',
      }),
    );

    const callsAfterSave = sendJson.mock.calls.length;
    await user.click(screen.getByRole('button', { name: 'Send Email' }));

    expect(await screen.findByText('Enter a valid email address before sending.')).toBeInTheDocument();
    expect(recipientInput).toHaveFocus();
    expect(sendJson).toHaveBeenCalledTimes(callsAfterSave);
  });

  it('shows a delete draft pill in compose and removes a saved draft', async () => {
    window.sessionStorage.setItem('assistant-workflow', JSON.stringify({ type: 'mail.draft', draft_id: 'draft-1' }));

    const user = userEvent.setup();
    render(<MailPage />);

    expect(await screen.findByDisplayValue('client@example.com')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Delete Draft' }));

    await waitFor(() => expect(fetchJson).toHaveBeenCalledWith('/integrations/mail/drafts/draft-1', { method: 'DELETE' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Delete Draft' })).not.toBeInTheDocument());
  });

  it('shows delete draft for unsaved compose content and discards it locally', async () => {
    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: 'Compose' }));
    const subjectInput = screen.getByPlaceholderText('Subject');
    await user.type(subjectInput, 'Test subject');

    expect(screen.getByRole('button', { name: 'Delete Draft' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Delete Draft' }));

    await waitFor(() => expect(screen.queryByPlaceholderText('Subject')).not.toBeInTheDocument());
  });

  it('lets draft queue entries be deleted directly and updates the queue', async () => {
    draftsResponse = {
      drafts: [
        {
          id: 'draft-1',
          to_email: 'client@example.com',
          subject: 'Draft follow-up',
          body: 'Checking in.',
          status: 'draft',
        },
        {
          id: 'draft-2',
          to_email: 'other@example.com',
          subject: 'Another draft',
          body: 'Still drafting.',
          status: 'draft',
        },
      ],
    };

    const user = userEvent.setup();
    render(<MailPage />);

    expect(await screen.findByText('Draft follow-up')).toBeInTheDocument();
    await user.click(screen.getAllByRole('button', { name: 'Delete' })[0]);

    await waitFor(() => expect(fetchJson).toHaveBeenCalledWith('/integrations/mail/drafts/draft-1', { method: 'DELETE' }));
    await waitFor(() => expect(screen.queryByText('Draft follow-up')).not.toBeInTheDocument());
  });

  it('decodes provider text and strips quoted reply noise in inbox rendering', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    messagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'msg-1',
          from_: 'Jordan Avery &lt;client@example.test&gt;',
          subject: 'Re: test email',
          preview: 'Ok Got it On Mon, Mar 30, 2026 at 11:56 AM &lt;ziza.mailer@gmail.com&gt; wrote: hi Riz, im testing my email out',
          received_at: '2026-03-30T19:10:25Z',
        },
      ],
    };

    render(<MailPage />);

    expect((await screen.findAllByText('Jordan Avery')).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('client@example.test').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('Ok Got it')[0]).toBeInTheDocument();
    expect(screen.queryByText(/&lt;ziza\.mailer@gmail\.com&gt;/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/On Mon, Mar 30, 2026/i)).not.toBeInTheDocument();
  });

  it('shows the full provider body in the selected reader when a body field is available', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    messagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'msg-full-body',
          from_: 'Unbreen Farooqui <unbreen@gmail.com>',
          subject: 'Thanks for reaching out',
          preview: 'Hi Unbreen Farooqui, Thanks for reaching out.',
          body: 'Hi Unbreen Farooqui,\n\nThanks for reaching out. I wanted to introduce myself and make it easy to take the next step regarding the property. I can help you evaluate options, answer questions, and keep the process moving.\n\nBest,\nRiz',
          received_at: '2026-04-11T07:51:00Z',
        },
      ],
    };

    render(<MailPage />);

    expect(await screen.findByRole('heading', { name: 'Thanks for reaching out' })).toBeInTheDocument();
    expect(screen.getByText(/I wanted to introduce myself and make it easy to take the next step regarding the property\./i)).toBeInTheDocument();
    expect(screen.getByText(/I can help you evaluate options, answer questions, and keep the process moving\./i)).toBeInTheDocument();
  });

  it('renders provider html in the selected reader when html_body is available', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    messagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'msg-html-body',
          from_: 'Google Community Team <googlecommunityteam-noreply@google.com>',
          subject: 'Business Tip: Show up on Google Search and Maps',
          preview: 'Create a free Business Profile.',
          body: 'GARBLED PROVIDER BODY SHOULD NOT RENDER',
          html_body:
            '<div onclick="alert(1)"><p>Stand out on Google</p><img src="http://localhost:8000/api/downloads/logo-1/file" alt="Business profile preview" /><script>alert(1)</script></div>',
          received_at: '2026-04-07T22:42:00Z',
        },
      ],
    };

    render(<MailPage />);

    const frame = await screen.findByTitle('HTML email preview');
    const srcDoc = frame.getAttribute('srcdoc') || '';
    expect(resolveApiUrl).toHaveBeenCalledWith('/api/downloads/logo-1/file');
    expect(srcDoc).toContain('Stand out on Google');
    expect(srcDoc).toContain('Business profile preview');
    expect(srcDoc).toContain('resolved:/api/downloads/logo-1/file');
    expect(srcDoc).not.toContain('onclick=');
    expect(srcDoc).not.toContain('<script');
    expect(screen.queryByText('GARBLED PROVIDER BODY SHOULD NOT RENDER')).not.toBeInTheDocument();
  });

  it('creates a draft if needed and uploads manual attachments from the composer', async () => {
    sendJson.mockImplementation(async () => {
      const draft = {
        id: 'draft-new',
        to_email: '',
        subject: 'Attachment draft',
        body: 'Please see attached.',
        status: 'draft',
        download_attachments: [],
      };
      draftsResponse = { drafts: [draft] };
      return draft;
    });
    sendFormData.mockImplementation(async () => {
      const draft = {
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
      };
      draftsResponse = { drafts: [draft] };
      return draft;
    });

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: 'Compose' }));
    const fileInput = screen.getByLabelText('Attach draft files') as HTMLInputElement;

    const file = new File(['pdf-body'], 'contract.pdf', { type: 'application/pdf' });
    await user.upload(fileInput, file);

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/integrations/mail/drafts', expect.any(Object)));
    await waitFor(() => expect(sendFormData).toHaveBeenCalled());
    expect(await screen.findByText('Attached files')).toBeInTheDocument();
    expect(screen.getByText('contract.pdf')).toBeInTheDocument();
  });

  it('drafts an inline AI reply directly into the composer from the selected thread', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    messagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'msg-inline-ai',
          thread_id: 'thread-inline-ai',
          from_: 'Jamie Buyer <jamie@example.com>',
          subject: 'Need docs',
          preview: 'Can you send the documents today?',
          body: 'Hi Riz,\n\nCan you send the documents today?\n\nThanks,\nJamie',
          received_at: '2026-04-11T07:51:00Z',
        },
      ],
    };
    sendJson.mockResolvedValueOnce({
      subject: 'Re: Need docs',
      body: 'Hi Jamie,\n\nI can send those over today.\n\nBest,\nRiz',
      context_scope: ['email_thread', 'app_context'],
      fallback_used: false,
    });

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: 'Draft Reply' }));

    await waitFor(() =>
      expect(sendJson).toHaveBeenCalledWith('/integrations/mail/messages/msg-inline-ai/reply-draft', {
        thread_id: 'thread-inline-ai',
        instruction: '',
        existing_draft_body: '',
        include_app_context: true,
      }),
    );
    expect(await screen.findByDisplayValue('Re: Need docs')).toBeInTheDocument();
    expect(screen.getByLabelText('Email body')).toHaveValue('Hi Jamie,\n\nI can send those over today.\n\nBest,\nRiz');
    expect(await screen.findByText('Reply draft ready')).toBeInTheDocument();
    expect(screen.getByText('Thread context')).toBeInTheDocument();
    expect(screen.getByText('Lead context')).toBeInTheDocument();
    expect(screen.getByPlaceholderText('Tell AI how to refine this draft...')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Apply refinement' })).toBeInTheDocument();
  });

  it('keeps manual draft edits intact and offers a replace action for AI rewrites', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    messagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'msg-rewrite-ai',
          thread_id: 'thread-rewrite-ai',
          from_: 'Jamie Buyer <jamie@example.com>',
          subject: 'Need docs',
          preview: 'Can you send the documents today?',
          body: 'Hi Riz,\n\nCan you send the documents today?\n\nThanks,\nJamie',
          received_at: '2026-04-11T07:51:00Z',
        },
      ],
    };
    sendJson
      .mockResolvedValueOnce({
        subject: 'Re: Need docs',
        body: 'Hi Jamie,\n\nI can send those over today.\n\nBest,\nRiz',
        context_scope: ['email_thread', 'app_context'],
        fallback_used: false,
      })
      .mockResolvedValueOnce({
        subject: 'Re: Need docs',
        body: 'Hi Jamie,\n\nI can send those over this afternoon.\n\nBest,\nRiz',
        context_scope: ['email_thread', 'app_context'],
        fallback_used: false,
      });

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: 'Draft Reply' }));
    const bodyField = await screen.findByLabelText('Email body');
    await waitFor(() => expect(bodyField).toHaveValue('Hi Jamie,\n\nI can send those over today.\n\nBest,\nRiz'));
    await user.clear(bodyField);
    await user.type(bodyField, 'Manual edit that should stay.');
    await user.type(screen.getByPlaceholderText('Tell AI how to refine this draft...'), 'Make it shorter');
    await user.click(screen.getByRole('button', { name: 'Apply refinement' }));

    await waitFor(() =>
      expect(sendJson).toHaveBeenLastCalledWith('/integrations/mail/messages/msg-rewrite-ai/reply-draft', {
        thread_id: 'thread-rewrite-ai',
        instruction: 'Make it shorter',
        existing_draft_body: 'Manual edit that should stay.',
        include_app_context: true,
      }),
    );
    expect(screen.getByLabelText('Email body')).toHaveValue('Manual edit that should stay.');
    expect(await screen.findByText('Suggested revision')).toBeInTheDocument();
    expect(screen.getByText('Your current draft stays in place until you apply this version.')).toBeInTheDocument();
    expect(screen.getByText((content, node) => {
      return node?.textContent === 'Hi Jamie,\n\nI can send those over this afternoon.\n\nBest,\nRiz';
    })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Replace with AI revision' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Keep my draft' })).toBeInTheDocument();
  });

  it('surfaces fallback messaging when the AI draft is generated from the current message only', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    messagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'msg-fallback-ai',
          thread_id: 'thread-fallback-ai',
          from_: 'Jamie Buyer <jamie@example.com>',
          subject: 'Need docs',
          preview: 'Can you send the documents today?',
          body: 'Hi Riz,\n\nCan you send the documents today?\n\nThanks,\nJamie',
          received_at: '2026-04-11T07:51:00Z',
        },
      ],
    };
    sendJson.mockResolvedValueOnce({
      subject: 'Re: Need docs',
      body: 'Hi Jamie,\n\nI can send those over shortly.\n\nBest,\nRiz',
      context_scope: ['current_message'],
      fallback_used: true,
    });

    const user = userEvent.setup();
    render(<MailPage />);

    await user.click(await screen.findByRole('button', { name: 'Draft Reply' }));

    expect(await screen.findByText('Generated from this message only')).toBeInTheDocument();
    expect(screen.getByText('Message only')).toBeInTheDocument();
  });

  it('keeps AI drafting inline and removes the separate assistant draft action', async () => {
    integrationsResponse = {
      providers: [
        {
          provider: 'gmail',
          label: 'Gmail',
          connected: true,
          configured: true,
          authorize_path: '/integrations/mail/gmail/authorize',
          scopes: ['openid', 'email', 'profile', 'https://www.googleapis.com/auth/gmail.readonly'],
          account_email: 'ziza.mailer@gmail.com',
        },
      ],
      callback_ready: true,
      message: '',
    };
    messagesResponse = {
      account_email: 'ziza.mailer@gmail.com',
      messages: [
        {
          id: 'msg-assistant-ai',
          thread_id: 'thread-assistant-ai',
          from_: 'Jamie Buyer <jamie@example.com>',
          subject: 'Need docs',
          preview: 'Can you send the documents today?',
          body: 'Hi Riz,\n\nCan you send the documents today?\n\nThanks,\nJamie',
          received_at: '2026-04-11T07:51:00Z',
        },
      ],
    };

    render(<MailPage />);

    expect(await screen.findByText('Reply with AI')).toBeInTheDocument();
    expect(screen.getByText('Thread-aware')).toBeInTheDocument();
    expect(screen.getByText('App context when available')).toBeInTheDocument();
    expect(screen.getByText('Never auto-sends')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Ask Assistant to Draft' })).not.toBeInTheDocument();
  });
});
