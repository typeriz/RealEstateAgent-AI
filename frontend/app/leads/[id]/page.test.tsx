import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import LeadDetailPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const push = jest.fn();
const replace = jest.fn();
const persistAssistantWorkflow = jest.fn();
let searchParams = new URLSearchParams();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push, replace }),
  usePathname: () => '/leads/1',
  useSearchParams: () => searchParams,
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

const transactionCoordinatorPayload = {
  type: 'transaction_coordinator',
  lead_id: 1,
  active: true,
  activation_reasons: ['stage_offer', 'transaction_documents_found'],
  health: {
    status: 'yellow',
    label: 'Yellow / Needs Attention',
    summary: 'The transaction needs attention because some coverage or follow-up work is still unclear.',
    reasons: ['Key coverage still needs review: TDS, SPQ.'],
    top_risks: ['Disclosure package is unclear'],
    next_deadline: '2026-04-12',
    missing_item_count: 2,
    stale_activity: false,
  },
  document_coverage: {
    summary: 'Found 3 document concepts clearly, 0 likely found, 2 unclear, and 1 not found in extracted text.',
    counts: { found: 3, likely_found: 0, unclear: 2, not_found: 1 },
    concepts: [
      { concept: 'purchase_agreement', label: 'Purchase agreement', status: 'found', source_document_ids: ['doc-1'], source_document_names: ['purchase_agreement.pdf'], evidence_snippets: ['Purchase agreement found.'], should_verify: false, recommendation: null },
      { concept: 'tds', label: 'TDS', status: 'unclear', source_document_ids: ['doc-2'], source_document_names: ['seller_disclosures.pdf'], evidence_snippets: ['TDS should verify.'], should_verify: true, recommendation: 'Verify whether the TDS appears in the packet.' },
    ],
    follow_up_recommendations: ['Verify whether the TDS appears in the packet.'],
  },
  obligations: [
    {
      id: 'obl-1',
      title: 'Inspection contingency deadline',
      due_date: '2026-04-12',
      status: 'due_soon',
      source: 'document',
      description: 'Inspection contingency deadline from the purchase agreement.',
      has_task_coverage: false,
      days_until_due: 1,
    },
  ],
  risks: [
    {
      id: 'risk-1',
      severity: 'medium',
      title: 'Disclosure package is unclear',
      description: 'Some disclosure concepts are still unclear in extracted text.',
      reason: 'TDS should be verified.',
      suggested_action: 'Verify the packet and request the missing pages if needed.',
      signal: 'tc_tds',
    },
  ],
  missing_items: [
    {
      id: 'missing-1',
      category: 'document_coverage',
      title: 'Verify TDS',
      description: 'TDS is unclear in extracted text.',
      reason: 'Verify whether the TDS appears in the packet.',
      severity: 'medium',
      status: 'should_verify',
      preferred_action_kind: 'task',
      suggested_prompt: 'Create a task to verify TDS for Timeline Buyer.',
    },
  ],
  next_actions: [
    {
      id: 'next-1',
      title: 'Track inspection contingency deadline',
      description: 'This deadline is approaching and does not appear to have open task coverage.',
      priority: 'high',
      action_kind: 'task',
      suggested_prompt: 'Create a task to track the inspection contingency deadline.',
      source: 'transaction_coordinator',
      auto_action_eligible: true,
      external_requires_approval: false,
    },
  ],
  communication_draft_needs: [],
  quick_actions: [
    { id: 'qa-1', label: 'Create Task', kind: 'assistant_prompt', prompt: 'Create a transaction coordination task for Timeline Buyer.' },
    { id: 'qa-2', label: 'View Full Timeline', kind: 'route', route: '/leads/1' },
  ],
  timeline: [],
  documents: [],
  generated_at: new Date().toISOString(),
} as any;

function tcFetchCount() {
  return fetchJson.mock.calls.filter(([path]) => path === '/leads/1/transaction-coordinator').length;
}

describe('LeadDetailPage workspace', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    push.mockReset();
    replace.mockReset();
    persistAssistantWorkflow.mockReset();
    searchParams = new URLSearchParams();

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
      if (path === '/leads/1/transaction-coordinator') return Promise.resolve(transactionCoordinatorPayload);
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

  it('renders the lead detail workspace with activity and the TC deal surface as defaults', async () => {
    render(<LeadDetailPage params={{ id: '1' }} />);

    expect(await screen.findByText('Timeline Buyer')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Activity' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: 'Deal' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('At a glance')).toBeInTheDocument();
    expect(screen.getByText('Transaction Coordinator')).toBeInTheDocument();
    expect(screen.getByText('Yellow / Needs Attention')).toBeInTheDocument();
    expect(screen.getByText('The transaction needs attention because some coverage or follow-up work is still unclear.')).toBeInTheDocument();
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

  it('uses labeled message and task composer fields', async () => {
    const user = userEvent.setup();
    render(<LeadDetailPage params={{ id: '1' }} />);

    expect(await screen.findByText('Timeline Buyer')).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'Message' }));
    const messageChannel = screen.getByLabelText('Message channel');
    expect(messageChannel).toHaveAttribute('name', 'message_channel');
    await user.selectOptions(messageChannel, 'email');
    expect(screen.getByLabelText('Email subject')).toHaveAttribute('name', 'message_subject');
    expect(screen.getByLabelText('Message body')).toHaveAttribute('name', 'message_body');

    await user.click(screen.getByRole('tab', { name: 'Task' }));
    expect(screen.getByLabelText('Task title')).toHaveAttribute('name', 'task_title');
    expect(screen.getByLabelText('Task notes')).toHaveAttribute('name', 'task_notes');
    expect(screen.getByLabelText('Task priority')).toHaveAttribute('name', 'task_priority');
  });

  it('refetches deal timeline after adding an intelligence note from the context rail', async () => {
    const user = userEvent.setup();
    render(<LeadDetailPage params={{ id: '1' }} />);

    expect(await screen.findByText('Timeline Buyer')).toBeInTheDocument();
    expect(tcFetchCount()).toBe(1);

    await user.click(screen.getByRole('tab', { name: /Intelligence/ }));
    await user.type(screen.getByPlaceholderText(/Store a personal detail/i), 'Client wants a faster close.');
    await user.click(screen.getByRole('button', { name: 'Add Intelligence Note' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/1/notes', { content: 'Client wants a faster close.' }));
    await waitFor(() => expect(tcFetchCount()).toBe(2));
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
    expect(tcFetchCount()).toBe(1);

    await user.click(screen.getByRole('tab', { name: 'Task' }));
    await user.click(screen.getByRole('button', { name: 'Add Task' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/tasks', expect.objectContaining({
      title: 'Follow up with Timeline Buyer',
      related_entity_type: 'lead',
      related_entity_id: 1,
    })));
    await waitFor(() => expect(tcFetchCount()).toBe(2));
  });

  it('hydrates workspace and context tabs from the URL and syncs tab changes back to the query string', async () => {
    const user = userEvent.setup();
    searchParams = new URLSearchParams('workspace=message&context=recommendations');

    render(<LeadDetailPage params={{ id: '1' }} />);

    expect(await screen.findByText('Timeline Buyer')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Message' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: /Recommendations/ })).toHaveAttribute('aria-selected', 'true');

    await user.click(screen.getByRole('tab', { name: 'Task' }));

    await waitFor(() => expect(replace).toHaveBeenCalledWith(
      '/leads/1?workspace=task&context=recommendations',
      { scroll: false },
    ));
  });
});
