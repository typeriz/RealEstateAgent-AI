import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import LeadDetailPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const push = jest.fn();
const persistAssistantWorkflow = jest.fn();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push }),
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

jest.mock('@/components/ui/GeneratedMessageCard', () => () => <div>generated message</div>);
jest.mock('@/components/ui/RecommendationCard', () => () => <div>recommendation</div>);
jest.mock('@/components/ui/ScoreBadge', () => ({ value }: { value: string }) => <div>{value}</div>);
jest.mock('@/components/ui/ToastStack', () => () => <div />);
jest.mock('@/components/system/systemMemory', () => ({ recordRecentAction: jest.fn() }));
jest.mock('@/lib/assistantWorkflow', () => ({
  persistAssistantWorkflow: (...args: unknown[]) => persistAssistantWorkflow(...args),
  dispatchAssistantWorkflow: jest.fn(),
}));

const leadPayload = {
  id: 1,
  name: 'Timeline Buyer',
  phone: '555-0100',
  email: 'buyer@example.com',
  budget: 925000,
  preferences: ['3 bed'],
  stage: 'offer',
  heat_score: 'warm',
  notes: '',
  property_address: '123 Elm Street',
  source: 'website',
  last_contacted_at: null,
  next_follow_up_at: null,
  next_best_action: 'Track contingency deadlines.',
  created_at: new Date().toISOString(),
  latest_message_preview: null,
  unread_count: 0,
  reply_needed: false,
  ai_summary: null,
  tags: [],
  score_details: {},
  qualification_summary: {},
  next_best_actions: [],
  follow_up_sequence: [],
  appointment_intent: {},
  conversation_messages: [],
  interactions: [],
  crm_notes: [],
  recommendations: [],
  followup_drafts: [],
} as any;

const timelinePayload = {
  type: 'deal_timeline',
  lead_id: 1,
  summary: {
    lead_id: 1,
    lead_name: 'Timeline Buyer',
    stage: 'offer',
    headline: 'Timeline Buyer is currently in Offer.',
    next_up_title: 'Inspection contingency deadline',
    next_up_date: '2026-04-12',
    upcoming_count: 1,
    overdue_count: 0,
    risk_count: 1,
    missing_action_count: 1,
    last_activity_at: new Date().toISOString(),
    document_count: 1,
  },
  timeline: [],
  milestones: [],
  risks: [],
  missing_actions: [],
  next_best_actions: [],
  documents: [],
  generated_at: new Date().toISOString(),
} as any;

function timelineFetchCount() {
  return fetchJson.mock.calls.filter(([path]) => path === '/leads/1/deal-timeline').length;
}

describe('LeadDetailPage workspace', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    push.mockReset();
    persistAssistantWorkflow.mockReset();

    fetchJson.mockImplementation((path: string, options?: RequestInit) => {
      if (options?.method === 'DELETE' && path === '/leads/1/notes/10') {
        return Promise.resolve({ status: 'ok' });
      }
      if (path === '/leads/1') return Promise.resolve(leadPayload);
      if (path === '/tasks?related_entity_type=lead&related_entity_id=1') return Promise.resolve([]);
      if (path === '/pipeline?lead_id=1') return Promise.resolve([]);
      if (path === '/listings') return Promise.resolve([]);
      if (path === '/mls/opportunities?lead_id=1') return Promise.resolve([]);
      if (path === '/mls/lead-matches/1') return Promise.resolve([]);
      if (path === '/mls/lead-activity/1') return Promise.resolve([]);
      if (path === '/recommendations/history?related_entity_type=lead&related_entity_id=1') return Promise.resolve([]);
      if (path === '/leads/1/deal-timeline') return Promise.resolve(timelinePayload);
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });

    sendJson.mockImplementation((path: string) => {
      if (path === '/leads/1/notes') {
        return Promise.resolve({
          id: 10,
          content: 'Client wants a faster close.',
          source: 'manual',
          created_at: new Date().toISOString(),
        });
      }
      if (path === '/tasks') {
        return Promise.resolve({ id: 22, title: 'Follow up with Timeline Buyer' });
      }
      return Promise.reject(new Error(`unexpected send ${path}`));
    });
  });

  it('renders the lead detail workspace with activity and deal as defaults', async () => {
    render(<LeadDetailPage params={{ id: '1' }} />);

    expect(await screen.findByText('Timeline Buyer')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Activity' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: 'Deal' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('Lead Context')).toBeInTheDocument();
    expect(screen.getByText('Where the deal stands')).toBeInTheDocument();
    expect(screen.getByText('Timeline Buyer is currently in Offer.')).toBeInTheDocument();
    expect(screen.queryByText('Speed Layer')).not.toBeInTheDocument();
    expect(screen.queryByText('Open Task Flow')).not.toBeInTheDocument();
  });

  it('shows the canonical lead stage options in the detail header selector', async () => {
    render(<LeadDetailPage params={{ id: '1' }} />);

    expect(await screen.findByText('Timeline Buyer')).toBeInTheDocument();
    const stageSelect = screen.getByLabelText('Stage');
    const optionLabels = Array.from(stageSelect.querySelectorAll('option')).map((option) => option.textContent);

    expect(optionLabels).toEqual([
      'New',
      'Contacted',
      'Qualified',
      'Nurturing',
      'Appointment Set',
      'Active Buyer',
      'Active Seller',
      'Touring',
      'Offer',
      'Closed',
      'Lost',
    ]);
  });

  it('switches workspace and context tabs', async () => {
    const user = userEvent.setup();
    render(<LeadDetailPage params={{ id: '1' }} />);

    expect(await screen.findByText('Timeline Buyer')).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'Message' }));
    expect(screen.getByRole('tab', { name: 'Message' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByPlaceholderText('Type a text message to this lead.')).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: /Recommendations/ }));
    expect(screen.getByRole('tab', { name: /Recommendations/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('No active recommendations are open for this lead right now.')).toBeInTheDocument();
  });

  it('refetches deal timeline after adding an intelligence note from the context rail', async () => {
    const user = userEvent.setup();
    render(<LeadDetailPage params={{ id: '1' }} />);

    expect(await screen.findByText('Timeline Buyer')).toBeInTheDocument();
    expect(timelineFetchCount()).toBe(1);

    await user.click(screen.getByRole('tab', { name: /Intelligence/ }));
    await user.type(screen.getByPlaceholderText(/Store a personal detail/i), 'Client wants a faster close.');
    await user.click(screen.getByRole('button', { name: 'Add Intelligence Note' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/1/notes', { content: 'Client wants a faster close.' }));
    await waitFor(() => expect(timelineFetchCount()).toBe(2));
  });

  it('opens the lead studio from the detail header with lead context', async () => {
    const user = userEvent.setup();
    render(<LeadDetailPage params={{ id: '1' }} />);

    expect(await screen.findByText('Timeline Buyer')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Open Lead Studio' }));

    expect(persistAssistantWorkflow).toHaveBeenCalledWith(expect.objectContaining({
      type: 'lead.message',
      lead_id: 1,
      channel: 'email',
    }));
    expect(push).toHaveBeenCalledWith('/leads/studio');
  });

  it('refetches deal timeline after creating a lead task from the task tab', async () => {
    const user = userEvent.setup();
    render(<LeadDetailPage params={{ id: '1' }} />);

    expect(await screen.findByText('Timeline Buyer')).toBeInTheDocument();
    expect(timelineFetchCount()).toBe(1);

    await user.click(screen.getByRole('tab', { name: 'Task' }));
    await user.click(screen.getByRole('button', { name: 'Add Task' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/tasks', expect.objectContaining({
      title: 'Follow up with Timeline Buyer',
      related_entity_type: 'lead',
      related_entity_id: 1,
    })));
    await waitFor(() => expect(timelineFetchCount()).toBe(2));
  });
});
