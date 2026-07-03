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

const primaryLeadSummary = {
  id: 1,
  name: 'Jordan Avery',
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
} as const;

const secondaryLeadSummary = {
  id: 2,
  name: 'Jamie Buyer',
  phone: '415-555-0199',
  email: 'jamie@example.com',
  budget: 1250000,
  preferences: ['office'],
  stage: 'qualified',
  heat_score: 'warm',
  notes: 'Prefers a faster timeline and weekend tours.',
  property_address: '44 Park Lane',
  source: 'manual',
  last_contacted_at: null,
  next_follow_up_at: '2026-04-01T17:00:00Z',
  next_best_action: 'Send a polished introduction',
  created_at: '2026-03-28T17:00:00Z',
  latest_message_preview: 'Would love a quick intro before we tour.',
  unread_count: 0,
  reply_needed: false,
  ai_summary: 'Needs a clearer introduction and next-step framing.',
  tags: ['Qualified'],
  score_details: { value: 7 },
} as const;

const primaryLeadDetail = {
  ...primaryLeadSummary,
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
} as const;

const secondaryLeadDetail = {
  ...secondaryLeadSummary,
  latest_reply: null,
  qualification_summary: {},
  next_best_actions: [],
  follow_up_sequence: {},
  appointment_intent: {},
  conversation_messages: [],
  interactions: [],
  crm_notes: [],
  recommendations: [],
  followup_drafts: [],
} as const;

function buildPresetSuggestions(name: string) {
  return [
    {
      id: 'fast-reply',
      draft_kind: 'simple_reply',
      tone: 'urgent',
      goal: 'Answer the lead naturally and move the conversation forward.',
      label: 'Fast reply',
      description: `Quick response draft for ${name} with momentum built in.`,
      badge: 'Recommended',
      preview_subject: `Reply to ${name}`,
      preview_body: `Hi ${name}, I wanted to reply quickly and keep the next step moving.`,
      reason: 'Lead activity suggests a timely response is the clearest next move.',
      ai_informed: false,
    },
    {
      id: 'new-intro',
      draft_kind: 'new_lead_intro',
      tone: 'friendly',
      goal: 'Make a strong first impression and invite a reply.',
      label: 'New intro',
      description: `Clean first-touch email for ${name}.`,
      badge: 'Fresh touch',
      preview_subject: `Introduction for ${name}`,
      preview_body: `Hi ${name}, thanks for reaching out — I wanted to introduce myself and help with the next step.`,
      reason: 'This works well when a lead needs a calm, trust-building introduction.',
      ai_informed: false,
    },
    {
      id: 'representation',
      draft_kind: 'right_to_represent',
      tone: 'professional',
      goal: 'Explain representation clearly and build confidence.',
      label: 'Representation pitch',
      description: 'Frame how you guide the client through search, negotiation, and close.',
      badge: 'Strategic',
      preview_subject: 'How I can represent you through the process',
      preview_body: 'I can help frame search strategy, negotiation support, and the decisions that protect the client through closing.',
      reason: 'Use this when you need a more consultative, higher-trust positioning email.',
      ai_informed: false,
    },
  ];
}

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
      if (path === '/leads') return Promise.resolve([primaryLeadSummary, secondaryLeadSummary]);
      if (path === '/leads/1') return Promise.resolve(primaryLeadDetail);
      if (path === '/leads/2') return Promise.resolve(secondaryLeadDetail);
      if (path === '/leads/1/studio-presets') return Promise.resolve(buildPresetSuggestions(primaryLeadSummary.name));
      if (path === '/leads/2/studio-presets') return Promise.resolve(buildPresetSuggestions(secondaryLeadSummary.name));
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });

    sendJson.mockImplementation((path: string) => {
      if (path === '/leads/intake') {
        return Promise.resolve(primaryLeadDetail);
      }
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
      if (path === '/leads/2/studio-drafts/generate') {
        return Promise.resolve({
          id: 'draft-3',
          type: 'email',
          subject: 'Jamie introduction',
          body: 'Jamie intro body',
          channel: 'email',
          template: 'lead_studio_new_lead_intro',
          status: 'draft',
          metadata: { origin: 'lead_studio', studio_draft_kind: 'new_lead_intro' },
        });
      }
      if (path === '/leads/1/studio-presets/refresh') {
        return Promise.resolve([
          {
            ...buildPresetSuggestions(primaryLeadSummary.name)[0],
            ai_informed: true,
            description: 'AI refreshed this suggestion.',
          },
        ]);
      }
      if (path === '/leads/1/studio-events' || path === '/leads/2/studio-events') {
        return Promise.resolve({ status: 'ok' });
      }
      return Promise.reject(new Error(`Unexpected send: ${path}`));
    });
  });

  it('shows a simplified setup flow when no leads exist and can create a sample lead', async () => {
    const user = userEvent.setup();
    let leadsState: ReadonlyArray<typeof primaryLeadSummary> = [];

    fetchJson.mockImplementation((path: string) => {
      if (path === '/leads') return Promise.resolve(leadsState);
      if (path === '/leads/1') return Promise.resolve(primaryLeadDetail);
      if (path === '/leads/1/studio-presets') return Promise.resolve(buildPresetSuggestions(primaryLeadSummary.name));
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });

    sendJson.mockImplementation((path: string) => {
      if (path === '/leads/intake') {
        leadsState = [primaryLeadSummary];
        return Promise.resolve(primaryLeadDetail);
      }
      return Promise.reject(new Error(`Unexpected send: ${path}`));
    });

    render(<LeadStudioPage />);

    expect(await screen.findByRole('heading', { name: 'Set up Lead Studio' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Add First Lead' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Create Sample Lead' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Create Sample Lead' }));

    await waitFor(() =>
      expect(sendJson).toHaveBeenCalledWith(
        '/leads/intake',
        expect.objectContaining({
          payload: expect.objectContaining({ name: 'Jordan Lee' }),
        }),
      ),
    );
    expect(notifySuccess).toHaveBeenCalledWith('Sample lead created and loaded into Lead Studio.');
  });

  it('uses a compact lead picker and does not fetch studio metrics for this page', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByRole('heading', { name: 'Lead Studio' })).toBeInTheDocument();
    expect(screen.getByText('Jordan Avery')).toBeInTheDocument();
    expect(fetchJson).not.toHaveBeenCalledWith('/leads/analytics/studio-metrics');
    expect(fetchJson).not.toHaveBeenCalledWith('/leads/1/studio-metrics');

    await user.click(screen.getByRole('button', { name: 'Choose lead' }));
    await user.type(screen.getByLabelText('Find a lead'), 'Jamie');
    await user.click(screen.getByRole('button', { name: /Jamie Buyer/ }));

    await waitFor(() => expect(fetchJson).toHaveBeenCalledWith('/leads/2'));
    expect(screen.getByDisplayValue('Introduction for Jamie Buyer')).toBeInTheDocument();
  });

  it('lets the preset cards drive the inline draft setup and stores only tone plus draft type', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByRole('button', { name: 'Representation pitch' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Representation pitch' }));
    await waitFor(() => expect(screen.getByDisplayValue('Representation options for Jordan Avery')).toBeInTheDocument());
    expect(screen.getByLabelText('Tone')).toHaveValue('professional');
    expect(screen.getByLabelText('Draft goal')).toHaveValue('Explain representation clearly and build confidence.');

    await user.selectOptions(screen.getByLabelText('Tone'), 'luxury');

    const stored = JSON.parse(window.localStorage.getItem('lead-studio-preferences') || '{}');
    expect(stored).toEqual({
      draftType: 'right_to_represent',
      tone: 'luxury',
    });
  });

  it('generates a draft inline and logs the generation event', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByText("Draft goal guides generation and won't be pasted into the email.")).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Generate draft' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Generate draft' }));

    await waitFor(() =>
      expect(sendJson).toHaveBeenCalledWith(
        '/leads/1/studio-drafts/generate',
        expect.objectContaining({
          draft_kind: 'new_lead_intro',
          tone: 'friendly',
        }),
      ),
    );
    expect(await screen.findByDisplayValue('Generated reply')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Generated body')).toBeInTheDocument();
    expect(sendJson).toHaveBeenCalledWith(
      '/leads/1/studio-events',
      expect.objectContaining({
        event_type: 'draft_generated',
      }),
    );
  });

  it('loads a saved draft into the same editor surface', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByRole('button', { name: 'Show saved drafts' })).toHaveAttribute('aria-expanded', 'false');
    await user.click(screen.getByRole('button', { name: 'Show saved drafts' }));
    await user.click(await screen.findByRole('button', { name: 'Load into editor' }));

    expect(screen.getByDisplayValue('Saved reply')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Saved body')).toBeInTheDocument();
  });

  it('saves edited draft content back to the lead', async () => {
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

    await user.click(await screen.findByRole('button', { name: 'Show saved drafts' }));
    await user.click(await screen.findByRole('button', { name: 'Load into editor' }));

    const subjectInput = screen.getByLabelText('Subject');
    await user.clear(subjectInput);
    await user.type(subjectInput, 'Saved reply updated');

    const bodyInput = screen.getByLabelText('Body');
    await user.clear(bodyInput);
    await user.type(bodyInput, 'Saved body updated');

    await user.click(screen.getByRole('button', { name: 'Save edits to lead' }));

    await waitFor(() =>
      expect(updateJson).toHaveBeenCalledWith(
        '/leads/1/followup-drafts/draft-1',
        expect.objectContaining({
          subject: 'Saved reply updated',
          body: 'Saved body updated',
        }),
      ),
    );
    expect(notifySuccess).toHaveBeenCalledWith('Draft edits saved back to the lead.');
  });

  it('opens the current draft in Mail from the inline studio', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByRole('button', { name: 'Open in Mail' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Open in Mail' }));

    expect(persistAssistantWorkflow).toHaveBeenCalledWith(
      expect.objectContaining({
        type: 'mail.compose',
        subject: 'Introduction for Jordan Avery',
      }),
    );
    expect(sendJson).toHaveBeenCalledWith(
      '/leads/1/studio-events',
      expect.objectContaining({
        event_type: 'mail_opened',
      }),
    );
    expect(push).toHaveBeenCalledWith('/mail');
  });

  it('keeps lead context and saved drafts hidden until expanded', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByRole('button', { name: 'Show lead context' })).toHaveAttribute('aria-expanded', 'false');
    expect(screen.getByRole('button', { name: 'Show saved drafts' })).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('Tall guy with big dog')).not.toBeInTheDocument();
    expect(screen.queryByText('Saved reply')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Show lead context' }));
    expect(await screen.findByText('Tall guy with big dog')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Show saved drafts' }));
    expect(await screen.findByText('Saved reply')).toBeInTheDocument();
  });

  it('keeps AI preset refresh available without showing leaderboard content', async () => {
    const user = userEvent.setup();
    render(<LeadStudioPage />);

    expect(await screen.findByRole('button', { name: 'Refresh with AI' })).toBeInTheDocument();
    expect(screen.queryByText('Best-performing presets')).not.toBeInTheDocument();
    expect(screen.queryByText('Sort by')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Refresh with AI' }));
    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/1/studio-presets/refresh', {}));
    expect(notifySuccess).toHaveBeenCalledWith('Preset suggestions refreshed with AI.');
  });
});
