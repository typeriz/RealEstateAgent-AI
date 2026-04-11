import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import LeadStudioPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const push = jest.fn();
const notifyError = jest.fn();
const notifySuccess = jest.fn();
const persistAssistantWorkflow = jest.fn();
const consumeAssistantWorkflow = jest.fn();
const persistPendingAssistantContext = jest.fn();
const preferredQueueWorkflow = { type: 'lead.message', preferred_queue: 'reply_needed', channel: 'email' };

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push }),
}));

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  updateJson: (...args: unknown[]) => updateJson(...args),
}));

jest.mock('@/lib/assistantWorkflow', () => ({
  consumeAssistantWorkflow: () => consumeAssistantWorkflow(),
  persistAssistantWorkflow: (...args: unknown[]) => persistAssistantWorkflow(...args),
}));

jest.mock('@/lib/assistantContext', () => ({
  persistPendingAssistantContext: (...args: unknown[]) => persistPendingAssistantContext(...args),
}));

jest.mock('@/hooks/useToastStack', () => ({
  useToastStack: () => ({
    toasts: [],
    dismissToast: jest.fn(),
    notifyError,
    notifySuccess,
  }),
}));

jest.mock('@/components/ui/ToastStack', () => function ToastStack() {
  return null;
});

const leadSummary = {
  id: 1,
  name: 'Rzwan Aziz',
  phone: '510-410-7863',
  email: 'rzwan@example.com',
  budget: 1700000,
  preferences: ['yard'],
  stage: 'new',
  heat_score: 'hot',
  notes: 'Tall guy with big dog',
  property_address: '123 Main St',
  source: 'manual',
  last_contacted_at: null,
  next_follow_up_at: '2026-03-31T17:00:00Z',
  next_best_action: 'Reply with tour options',
  created_at: '2026-03-29T17:00:00Z',
  latest_message_preview: 'Can we tour this weekend?',
  unread_count: 1,
  reply_needed: true,
  ai_summary: 'Ready for fast follow-up.',
  tags: ['Appointment ready', 'Hot'],
  score_details: { value: 10 },
} as any;

const leadDetail = {
  ...leadSummary,
  latest_reply: null,
  qualification_summary: {},
  next_best_actions: [],
  follow_up_sequence: {},
  appointment_intent: {},
  conversation_messages: [],
  interactions: [],
  crm_notes: [],
  recommendations: [],
  followup_drafts: [
    {
      id: 'draft-1',
      type: 'email',
      subject: 'Saved reply',
      body: 'Saved body',
      channel: 'email',
      template: 'lead_studio_simple_reply',
      status: 'draft',
      metadata: { origin: 'lead_studio', studio_draft_kind: 'simple_reply' },
    },
  ],
} as any;

describe('LeadStudioPage', () => {
  beforeEach(() => {
    window.localStorage.clear();
    fetchJson.mockReset();
    sendJson.mockReset();
    push.mockReset();
    updateJson.mockReset();
    notifyError.mockReset();
    notifySuccess.mockReset();
    persistAssistantWorkflow.mockReset();
    persistPendingAssistantContext.mockReset();
    consumeAssistantWorkflow.mockReset();

    consumeAssistantWorkflow.mockReturnValue(null);
    fetchJson.mockImplementation((path: string) => {
      if (path === '/leads') return Promise.resolve([leadSummary]);
      if (path === '/leads/1') return Promise.resolve(leadDetail);
      if (path === '/leads/1/studio-presets') {
        return Promise.resolve([
          {
            id: 'fast-reply',
            draft_kind: 'simple_reply',
            tone: 'urgent',
            goal: 'Answer the lead naturally and move the conversation forward.',
            label: 'Fast reply',
            description: 'Quick response draft for Rzwan Aziz with momentum built in.',
            badge: 'Recommended',
            preview_subject: 'Reply to Rzwan Aziz',
            preview_body: 'Hi Rzwan Aziz, I wanted to reply quickly and keep the next step moving.',
            reason: 'Lead activity suggests a timely response is the clearest next move.',
            ai_informed: false,
          },
        ]);
      }
      if (path === '/leads/analytics/studio-metrics') {
        return Promise.resolve([
          {
            preset_id: 'fast-reply',
            lead_count: 4,
            selected_count: 10,
            generated_count: 8,
            edited_saved_count: 3,
            mail_opened_count: 6,
            sent_ready_count: 2,
            sent_count: 5,
            mail_open_rate: 0.6,
            sent_rate: 0.5,
          },
          {
            preset_id: 'representation',
            lead_count: 3,
            selected_count: 6,
            generated_count: 4,
            edited_saved_count: 2,
            mail_opened_count: 3,
            sent_ready_count: 1,
            sent_count: 2,
            mail_open_rate: 0.5,
            sent_rate: 0.33,
          },
        ]);
      }
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });
    sendJson.mockImplementation((path: string) => {
      if (path === '/leads/1/studio-drafts/generate') {
        return Promise.resolve({
          id: 'draft-2',
          type: 'email',
          subject: 'Generated reply',
          body: 'Generated body',
          channel: 'email',
          template: 'lead_studio_simple_reply',
          status: 'draft',
          metadata: { origin: 'lead_studio', studio_draft_kind: 'simple_reply' },
        });
      }
      if (path === '/leads/1/studio-presets/refresh') {
        return Promise.resolve([
          {
            id: 'fast-reply',
            draft_kind: 'simple_reply',
            tone: 'urgent',
            goal: 'Answer the lead naturally and move the conversation forward.',
            label: 'Fast reply',
            description: 'AI refreshed this suggestion.',
            badge: 'Recommended',
            preview_subject: 'Reply to Rzwan Aziz',
            preview_body: 'Hi Rzwan Aziz, here is a sharper AI-refreshed preset.',
            reason: 'AI thinks quick response remains best.',
            ai_informed: true,
          },
        ]);
      }
      if (path === '/leads/1/studio-events') {
        return Promise.resolve({ status: 'ok' });
      }
      return Promise.reject(new Error(`Unexpected send: ${path}`));
    });
  });

  it('shows a setup flow when no leads exist and can create a sample lead', async () => {
    const user = userEvent.setup();
    let leadsState: any[] = [];

    fetchJson.mockImplementation((path: string) => {
      if (path === '/leads') return Promise.resolve(leadsState);
      if (path === '/leads/1') return Promise.resolve(leadDetail);
      if (path === '/leads/1/studio-presets') return Promise.resolve([]);
      if (path === '/leads/analytics/studio-metrics') return Promise.resolve([]);
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });
    sendJson.mockImplementation((path: string) => {
      if (path === '/leads/intake') {
        leadsState = [leadSummary];
        return Promise.resolve(leadDetail);
      }
      return Promise.reject(new Error(`Unexpected send: ${path}`));
    });

    render(<LeadStudioPage />);

    expect(await screen.findByText('Set up one lead before drafting')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Create Sample Lead' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/intake', expect.objectContaining({
      payload: expect.objectContaining({ name: 'Jordan Lee' }),
    })));
    expect(notifySuccess).toHaveBeenCalledWith('Sample lead created and loaded into Lead Studio.');
  });

  it('generates a canonical simple_reply draft from the studio', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByRole('heading', { name: 'Drafting studio' })).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'Simple reply' }));
    await user.selectOptions(screen.getByLabelText('Tone'), 'urgent');
    await user.click(screen.getByRole('button', { name: 'Generate draft' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/1/studio-drafts/generate', expect.objectContaining({
      draft_kind: 'simple_reply',
      tone: 'urgent',
    })));
    expect(notifySuccess).toHaveBeenCalledWith('Draft generated and saved to follow-up drafts.');
  });

  it('saves edited draft content back to the lead via the update route', async () => {
    const user = userEvent.setup();
    updateJson.mockResolvedValue({
      id: 'draft-1',
      type: 'email',
      subject: 'Saved reply updated',
      body: 'Saved body updated',
      channel: 'email',
      template: 'lead_studio_simple_reply',
      status: 'draft',
      metadata: { origin: 'lead_studio', studio_draft_kind: 'simple_reply' },
    });

    render(<LeadStudioPage />);

    expect(await screen.findByText('Saved reply')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Load into editor' }));

    const subjectInput = screen.getByLabelText('Subject');
    await user.clear(subjectInput);
    await user.type(subjectInput, 'Saved reply updated');

    const bodyInput = screen.getByLabelText('Body');
    await user.clear(bodyInput);
    await user.type(bodyInput, 'Saved body updated');

    await user.click(screen.getByRole('button', { name: 'Save edits to lead' }));

    await waitFor(() => expect(updateJson).toHaveBeenCalledWith('/leads/1/followup-drafts/draft-1', expect.objectContaining({
      subject: 'Saved reply updated',
      body: 'Saved body updated',
    })));
    expect(notifySuccess).toHaveBeenCalledWith('Draft edits saved back to the lead.');
  });

  it('loads saved studio draft history using metadata-aware kind detection', async () => {
    render(<LeadStudioPage />);

    expect(await screen.findByText('Saved reply')).toBeInTheDocument();
    expect(screen.getByText('Existing email history')).toBeInTheDocument();
    expect(screen.getByText('Tone profile')).toBeInTheDocument();
  });

  it('honors preferred queue workflow hints for reply-needed leads', async () => {
    consumeAssistantWorkflow.mockReturnValueOnce(preferredQueueWorkflow);
    render(<LeadStudioPage />);

    expect(await screen.findByRole('tab', { name: 'Reply needed' })).toHaveAttribute('aria-selected', 'true');
  });

  it('renders heuristic preset suggestions on page load without needing AI refresh', async () => {
    render(<LeadStudioPage />);

    expect(await screen.findByText('Quick response draft for Rzwan Aziz with momentum built in.')).toBeInTheDocument();
    expect(screen.queryByText('AI-informed')).not.toBeInTheDocument();
    expect(screen.getByText('Lead activity suggests a timely response is the clearest next move.')).toBeInTheDocument();
  });

  it('refreshes preset suggestions with AI only when explicitly requested', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByRole('button', { name: 'Refresh preset suggestions with AI' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Refresh preset suggestions with AI' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/1/studio-presets/refresh', {}));
    expect(notifySuccess).toHaveBeenCalledWith('Preset suggestions refreshed with AI.');
  });

  it('shows a small global leaderboard for best-performing presets', async () => {
    render(<LeadStudioPage />);

    expect(await screen.findByText('Best-performing presets')).toBeInTheDocument();
    expect(screen.getByText('Best closer: Fast reply · Best opener: Fast reply · Most used: Fast reply')).toBeInTheDocument();
    expect(screen.getByText('#1 · Fast reply')).toBeInTheDocument();
    expect(screen.getByText('4 leads · 10 selections')).toBeInTheDocument();
    expect(screen.getByText('50% sent')).toBeInTheDocument();
  });

  it('lets the leaderboard sort by sent rate, mail-open rate, or total sends', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByLabelText('Sort by')).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Sort by'), 'mail_open_rate');
    expect(screen.getByLabelText('Sort by')).toHaveValue('mail_open_rate');

    await user.selectOptions(screen.getByLabelText('Sort by'), 'sent_count');
    expect(screen.getByLabelText('Sort by')).toHaveValue('sent_count');

    const stored = JSON.parse(window.localStorage.getItem('lead-studio-preferences') || '{}');
    expect(stored.leaderboardSort).toBe('sent_count');
  });

  it('offers structured preset cards that can set the draft path visually', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByText('Preset cards')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Fast reply/i }));
    expect(screen.getByRole('tab', { name: 'Simple reply' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByLabelText('Draft goal')).toHaveValue('Answer the lead naturally and move the conversation forward.');
  });

  it('persists last used tone and draft type in local storage', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByRole('heading', { name: 'Drafting studio' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Fast reply/i }));
    await user.selectOptions(screen.getByLabelText('Tone'), 'luxury');

    const stored = JSON.parse(window.localStorage.getItem('lead-studio-preferences') || '{}');
    expect(stored.draftType).toBe('simple_reply');
    expect(stored.tone).toBe('luxury');
  });

  it('supports speed mode with generate and open mail in one click', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByRole('heading', { name: 'Drafting studio' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Generate + open mail' }));

    await waitFor(() => expect(persistAssistantWorkflow).toHaveBeenCalledWith(expect.objectContaining({
      type: 'mail.compose',
      subject: 'Generated reply',
      body: 'Generated body',
    })));
    expect(sendJson).toHaveBeenCalledWith('/leads/1/studio-events', expect.objectContaining({
      event_type: 'mail_opened',
    }));
    expect(push).toHaveBeenCalledWith('/mail');
  });

  it('logs preset selection events when a preset card is chosen', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByText('Quick response draft for Rzwan Aziz with momentum built in.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Fast reply/i }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/1/studio-events', expect.objectContaining({
      event_type: 'preset_selected',
      preset_id: 'fast-reply',
    })));
  });

  it('logs generated and edited-save acceptance events for draft usefulness tracking', async () => {
    const user = userEvent.setup();
    updateJson.mockResolvedValue({
      id: 'draft-1',
      type: 'email',
      subject: 'Saved reply updated',
      body: 'Saved body updated',
      channel: 'email',
      template: 'lead_studio_simple_reply',
      status: 'draft',
      metadata: { origin: 'lead_studio', studio_draft_kind: 'simple_reply' },
    });

    render(<LeadStudioPage />);

    expect(await screen.findByRole('heading', { name: 'Drafting studio' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Generate draft' }));
    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/1/studio-events', expect.objectContaining({
      event_type: 'draft_generated',
    })));

    await user.click(screen.getByRole('button', { name: 'Load into editor' }));
    await user.click(screen.getByRole('button', { name: 'Save edits to lead' }));
    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/1/studio-events', expect.objectContaining({
      event_type: 'draft_edited_saved',
    })));
  });
});
