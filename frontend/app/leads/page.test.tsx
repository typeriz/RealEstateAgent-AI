import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import LeadsPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const notifyError = jest.fn();
const notifySuccess = jest.fn();
const push = jest.fn();
const replace = jest.fn();
const persistAssistantWorkflow = jest.fn();
const persistPendingAssistantContext = jest.fn();
let searchParams = new URLSearchParams();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push, replace }),
  usePathname: () => '/leads',
  useSearchParams: () => searchParams,
}));

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  updateJson: (...args: unknown[]) => updateJson(...args),
}));

jest.mock('@/lib/assistantWorkflow', () => ({
  dispatchAssistantWorkflow: jest.fn(),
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

jest.mock('@/components/ui/ScoreBadge', () => function ScoreBadge({ value }: { value: string }) {
  return <span>{value}</span>;
});

jest.mock('@/components/leads/ReplySuggestions', () => function ReplySuggestions() {
  return <div>Reply suggestions</div>;
});

function buildLeadSummary(overrides: Record<string, unknown> = {}) {
  return {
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
    ...overrides,
  } as any;
}

function buildLeadDetail(overrides: Record<string, unknown> = {}) {
  const summary = buildLeadSummary(overrides);
  return {
    ...summary,
    latest_reply: null,
    qualification_summary: {
      budget: summary.budget,
      timeline: '30 days',
      financing_status: 'Pre-approved',
      motivation: 'Move-up buyer',
    },
    next_best_actions: [
      { title: 'Confirm showing time', reason: 'They asked to tour soon.', priority: 'high', kind: 'appointment' },
    ],
    follow_up_sequence: {
      template: 'Speed to lead',
      template_id: 'template-1',
      mode: 'review_before_send',
      status: 'active',
      current_step: 'First response',
      current_step_index: 0,
      scheduled_for: '2026-03-31T17:00:00Z',
      touchpoints: ['Intro', 'Tour', 'Finance'],
      pause_on_reply: true,
      default_channel: 'email',
      default_tone: 'professional',
      execution_status: 'pending',
      last_executed_at: null,
      review_required: false,
      unanswered_outbound_count: 0,
    },
    appointment_intent: {
      ready: true,
      confidence: 'high',
      recommended_type: 'showing',
      suggested_message: 'Offer two touring windows.',
    },
    conversation_messages: [
      {
        id: 'msg-1',
        author_label: summary.name,
        channel: 'email',
        direction: 'inbound',
        created_at: '2026-03-30T17:00:00Z',
        content: 'Can we tour this weekend?',
        metadata: {},
      },
    ],
    interactions: [],
    crm_notes: [],
    recommendations: [],
    followup_drafts: [],
    ...overrides,
  } as any;
}

describe('LeadsPage', () => {
  const hotLead = buildLeadSummary();
  const warmLead = buildLeadSummary({
    id: 2,
    name: 'Amber Farooqui',
    email: 'amber@example.com',
    stage: 'qualified',
    heat_score: 'warm',
    reply_needed: false,
    unread_count: 0,
    latest_message_preview: 'Thanks, I will review the packet.',
    tags: ['Qualified'],
    created_at: '2026-03-20T17:00:00Z',
  });
  const coldLead = buildLeadSummary({
    id: 3,
    name: 'Quiet Lead',
    email: 'quiet@example.com',
    stage: 'nurturing',
    heat_score: 'cold',
    reply_needed: false,
    unread_count: 0,
    latest_message_preview: 'Circle back next month.',
    tags: ['Nurture'],
    created_at: '2026-03-20T17:00:00Z',
  });

  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    notifyError.mockReset();
    notifySuccess.mockReset();
    push.mockReset();
    replace.mockReset();
    persistAssistantWorkflow.mockReset();
    persistPendingAssistantContext.mockReset();
    searchParams = new URLSearchParams();

    fetchJson.mockImplementation((path: string) => {
      if (path === '/leads') {
        return Promise.resolve([hotLead, warmLead, coldLead]);
      }
      if (path === '/leads/1') {
        return Promise.resolve(buildLeadDetail());
      }
      if (path === '/leads/2') {
        return Promise.resolve(buildLeadDetail({
          id: 2,
          name: 'Amber Farooqui',
          email: 'amber@example.com',
          stage: 'qualified',
          heat_score: 'warm',
          reply_needed: false,
          unread_count: 0,
          latest_message_preview: 'Thanks, I will review the packet.',
          tags: ['Qualified'],
          next_best_action: 'Send pricing details',
          ai_summary: 'Warm lead, no reply needed.',
          qualification_summary: {
            budget: 1200000,
            timeline: '60 days',
            financing_status: 'Unknown',
            motivation: 'Needs discovery',
          },
        }));
      }
      if (path.startsWith('/proactive/recommendations?surface=leads&entity_type=lead&entity_id=1')) {
        return Promise.resolve([
          {
            id: 'rec-1',
            title: 'Offer two showing times',
            reason: 'Lead asked to see the property this weekend.',
            priority: 'high',
            recommendation_type: 'reply',
            related_entity_type: 'lead',
            related_entity_id: 1,
            entity_label: 'Jordan Avery',
            action_path: '/calendar',
            suggested_prompt: 'Draft a showing confirmation.',
            source_signals: ['Reply needed'],
          },
        ]);
      }
      if (path.startsWith('/proactive/recommendations?surface=leads&entity_type=lead&entity_id=2')) {
        return Promise.resolve([]);
      }
      if (path === '/leads/intake/sources') {
        return Promise.resolve([{ id: 'manual', label: 'Manual entry', description: '' }]);
      }
      if (path === '/leads/sequence-templates') {
        return Promise.resolve([
          {
            id: 'template-1',
            name: 'Speed to lead',
            description: 'Fast response cadence',
            default_channel: 'email',
            default_tone: 'professional',
            pause_on_reply: true,
            stages: [{ label: 'First response', delay_hours: 0 }],
          },
        ]);
      }
      if (path === '/integrations/sms') {
        return Promise.resolve({ selected_provider: 'twilio' });
      }
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });
  });

  it('renders the compact workspace header with All as the default queue', async () => {
    render(<LeadsPage />);

    expect(await screen.findByRole('heading', { name: 'Lead inbox' })).toBeInTheDocument();
    expect(screen.getByLabelText('Lead queue filters')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByText('Add a new inquiry without leaving the queue')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'More Filters' })).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Open Lead Studio' }).length).toBeGreaterThan(0);
  });

  it('uses labeled, typed controls in the new lead form', async () => {
    const user = userEvent.setup();
    render(<LeadsPage />);

    await screen.findByRole('heading', { name: 'Lead inbox' });
    await user.click(screen.getByRole('button', { name: 'New Lead' }));

    expect(screen.getByLabelText('Lead name')).toHaveAttribute('name', 'name');
    expect(screen.getByLabelText('Email')).toHaveAttribute('type', 'email');
    expect(screen.getByLabelText('Email')).toHaveAttribute('autocomplete', 'email');
    expect(screen.getByLabelText('Phone')).toHaveAttribute('type', 'tel');
    expect(screen.getByLabelText('Phone')).toHaveAttribute('autocomplete', 'tel');
    expect(screen.getByLabelText('Budget')).toHaveAttribute('type', 'number');
    expect(screen.getByLabelText('Lead source')).toHaveAttribute('name', 'source');
    expect(screen.getByLabelText('Inbound message or inquiry')).toHaveAttribute('name', 'lead_message');
    expect(screen.getByLabelText('Notes')).toHaveAttribute('name', 'notes');
  });

  it('shows first-run onboarding when no leads exist and can create a sample lead', async () => {
    const user = userEvent.setup();
    let leadsState: any[] = [];
    const sampleLead = buildLeadSummary({
      id: 101,
      name: 'Jordan Lee',
      email: 'jordan.lee@example.com',
      phone: '510-555-0199',
      latest_message_preview: 'I am relocating this summer and want to tour move-in ready homes in Fremont.',
      reply_needed: false,
      unread_count: 0,
      tags: ['Sample'],
    });

    fetchJson.mockImplementation((path: string) => {
      if (path === '/leads') {
        return Promise.resolve(leadsState);
      }
      if (path === '/leads/101') {
        return Promise.resolve(buildLeadDetail(sampleLead));
      }
      if (path.startsWith('/proactive/recommendations?surface=leads&entity_type=lead&entity_id=101')) {
        return Promise.resolve([]);
      }
      if (path === '/leads/intake/sources') {
        return Promise.resolve([{ id: 'manual', label: 'Manual entry', description: '' }]);
      }
      if (path === '/leads/sequence-templates') {
        return Promise.resolve([
          {
            id: 'template-1',
            name: 'Speed to lead',
            description: 'Fast response cadence',
            default_channel: 'email',
            default_tone: 'professional',
            pause_on_reply: true,
            stages: [{ label: 'First response', delay_hours: 0 }],
          },
        ]);
      }
      if (path === '/integrations/sms') {
        return Promise.resolve({ selected_provider: 'twilio' });
      }
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });

    sendJson.mockImplementation((path: string) => {
      if (path === '/leads/intake') {
        leadsState = [sampleLead];
        return Promise.resolve(buildLeadDetail(sampleLead));
      }
      return Promise.reject(new Error(`Unexpected send: ${path}`));
    });

    render(<LeadsPage />);

    expect(await screen.findByText('Set up the first lead so the inbox becomes useful')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Create Sample Lead' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/intake', expect.objectContaining({
      payload: expect.objectContaining({ name: 'Jordan Lee' }),
    })));
    expect(notifySuccess).toHaveBeenCalledWith('Sample lead created. You can explore the inbox and draft flow now.');
  });

  it('filters the lead list from the queue rail', async () => {
    const user = userEvent.setup();
    render(<LeadsPage />);

    await screen.findByText('Amber Farooqui');
    await user.click(screen.getByRole('button', { name: 'Reply Needed' }));
    expect(screen.getAllByText('Jordan Avery').length).toBeGreaterThan(0);
    expect(screen.queryByText('Amber Farooqui')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Hot' }));
    expect(screen.getAllByText('Jordan Avery').length).toBeGreaterThan(0);
    expect(screen.queryByText('Quiet Lead')).not.toBeInTheDocument();
  });

  it('opens the new lead panel on demand and shows bulk actions only after selection', async () => {
    const user = userEvent.setup();
    render(<LeadsPage />);

    expect(screen.queryByText('Create Follow-Up Tasks')).not.toBeInTheDocument();
    await user.click(screen.getAllByRole('button', { name: /New Lead|Add First Lead/ })[0]);
    expect(await screen.findByText('Add a new inquiry without leaving the queue')).toBeInTheDocument();

    await user.click(screen.getByRole('checkbox', { name: 'Select Jordan Avery' }));
    expect(screen.getByText('Create Follow-Up Tasks')).toBeInTheDocument();
  });

  it('opens the lead studio from the draft workspace with selected lead context', async () => {
    const user = userEvent.setup();
    render(<LeadsPage />);

    expect(await screen.findByRole('heading', { level: 2, name: 'Jordan Avery' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Draft' }));
    await user.click(screen.getAllByRole('button', { name: 'Open Lead Studio' })[0]);

    expect(persistAssistantWorkflow).toHaveBeenCalledWith(expect.objectContaining({
      type: 'lead.message',
      lead_id: 1,
      channel: 'email',
      preferred_queue: 'reply_needed',
    }));
    expect(push).toHaveBeenCalledWith('/leads/studio');
  });

  it('opens the lead studio without a selected lead by routing to the studio with a queue preference', async () => {
    const user = userEvent.setup();
    render(<LeadsPage />);

    expect(await screen.findByRole('heading', { name: 'Lead inbox' })).toBeInTheDocument();
    await user.click(screen.getAllByRole('button', { name: 'Open Lead Studio' })[0]);

    expect(persistAssistantWorkflow).toHaveBeenCalledWith(expect.objectContaining({
      type: 'lead.message',
      preferred_queue: 'reply_needed',
    }));
    expect(push).toHaveBeenCalledWith('/leads/studio');
  });

  it('switches the active conversation when selecting a different lead', async () => {
    const user = userEvent.setup();
    render(<LeadsPage />);

    expect(await screen.findByRole('heading', { level: 2, name: 'Jordan Avery' })).toBeInTheDocument();
    await user.click(screen.getByText('Amber Farooqui'));

    await waitFor(() => expect(screen.getByRole('heading', { level: 2, name: 'Amber Farooqui' })).toBeInTheDocument());
  });

  it('renders lead queue rows as button controls', async () => {
    const user = userEvent.setup();
    render(<LeadsPage />);

    const activeRow = await screen.findByRole('button', { name: 'Open lead Jordan Avery' });
    expect(activeRow).toHaveAttribute('aria-pressed', 'true');

    const amberRow = screen.getByRole('button', { name: 'Open lead Amber Farooqui' });
    expect(amberRow).toHaveAttribute('aria-pressed', 'false');

    await user.click(amberRow);

    await waitFor(() => expect(screen.getByRole('heading', { level: 2, name: 'Amber Farooqui' })).toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Open lead Amber Farooqui' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('hydrates lead queue state from the URL and syncs lead selection back to the query string', async () => {
    const user = userEvent.setup();
    searchParams = new URLSearchParams('sort=a_z&lead=2');

    render(<LeadsPage />);

    expect(await screen.findByRole('heading', { level: 2, name: 'Amber Farooqui' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Open lead Amber Farooqui' })).toHaveAttribute('aria-pressed', 'true');

    await user.click(screen.getByRole('button', { name: 'Open lead Jordan Avery' }));

    await waitFor(() => expect(replace).toHaveBeenCalledWith(
      '/leads?sort=a_z&lead=1',
      { scroll: false },
    ));
  });
});
