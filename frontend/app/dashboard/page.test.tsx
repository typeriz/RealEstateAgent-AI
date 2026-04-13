import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import DashboardPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const notifyError = jest.fn();
const notifySuccess = jest.fn();
const push = jest.fn();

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
    notifyError,
    notifySuccess,
  }),
}));

jest.mock('@/components/ui/ToastStack', () => function ToastStack() {
  return null;
});

function buildRecommendation(overrides: Record<string, unknown> = {}) {
  return {
    id: 'rec-1',
    title: 'Call the lender before noon',
    reason: 'Escrow needs a financing check-in.',
    priority: 'high',
    related_entity_type: 'deal',
    related_entity_id: 7,
    entity_label: 'Ocean View escrow',
    cta_label: 'Open',
    action_path: '/pipeline',
    source_signals: ['Deal at risk'],
    ...overrides,
  } as any;
}

function buildTask(overrides: Record<string, unknown> = {}) {
  return {
    id: 31,
    title: 'Confirm showing window',
    due_date: '2026-03-31T18:00:00.000Z',
    priority: 'high',
    status: 'open',
    review_state: 'new',
    recurring_rule: 'none',
    related_entity_type: 'lead',
    related_entity_id: 9,
    origin_type: 'assistant',
    origin_title: 'Reply queue',
    notes: 'Offer 2pm or 4pm.',
    created_at: '2026-03-31T09:00:00.000Z',
    ...overrides,
  } as any;
}

describe('DashboardPage', () => {
  const stats = {
    metrics: {
      active_listings: 2,
      new_leads: 3,
      pending_deals: 1,
      pipeline_value: 4200000,
      tasks_due_today: 1,
    },
    featured_listings: [
      {
        id: 4,
        image: '/listing.jpg',
        price: 1295000,
        address: '123 Ocean View Ave',
        beds: 4,
        baths: 3,
        sqft: 2450,
        status: 'available',
        city: 'Los Angeles',
        neighborhood: 'Westchester',
        views: 112,
        leads: 5,
        revenue: 0,
        description: 'Bright updated home with outdoor entertaining space.',
        property_type: 'Single-family home',
        tags: [],
        insights: [],
      },
    ],
    recent_leads: [],
    hot_leads: [
      {
        id: 9,
        name: 'Amber Farooqui',
        phone: '510-340-8663',
        email: 'amber@example.com',
        budget: 1700000,
        preferences: [],
        stage: 'qualified',
        heat_score: 'hot',
        notes: '',
        property_address: '123 Ocean View Ave',
        source: 'Website',
        last_contacted_at: null,
        next_follow_up_at: null,
        next_best_action: 'Offer two showing windows today.',
        created_at: '2026-03-30T09:00:00.000Z',
        latest_message_preview: 'Interested in touring this week.',
        unread_count: 1,
        reply_needed: true,
        ai_summary: 'Needs a fast showing follow-up.',
        tags: [],
        score_details: { category: 'hot', value: 93, reason: 'Recent inbound engagement.' },
      },
    ],
    due_today_tasks: [buildTask()],
    pipeline_items: [],
    at_risk_deals: [
      {
        id: 7,
        title: 'Ocean View escrow',
        stage: 'pending',
        deal_value: 1250000,
        confidence_label: 'watch',
        at_risk: true,
        lead_id: 9,
        listing_id: null,
        client_name: 'Amber Farooqui',
        next_action: 'Call the lender before noon.',
        days_in_stage: 6,
        stage_updated_at: '2026-03-29T09:00:00.000Z',
        created_at: '2026-03-01T09:00:00.000Z',
        recommendations: [],
      },
    ],
    recent_activity: [],
    recommendations: [buildRecommendation()],
    notifications: [
      {
        id: 'note-1',
        type: 'system',
        title: 'New buyer interest',
        message: 'A matched buyer opened the listing three times this morning.',
        priority: 'medium',
        created_at: '2026-03-31T16:30:00.000Z',
        read: false,
        action_path: '/leads/9',
      },
    ],
    mls_watch_summaries: [
      {
        id: 'watch-1',
        name: 'Westside buyers',
        route: '/mls',
        watch_status: 'active',
        cache_status: 'fresh',
        result_count: 12,
        high_fit_count: 3,
        top_matches: [],
        filters: {},
      },
    ],
    mls_buyer_matches: [],
    total_listings: 2,
    total_leads: 1,
    total_investments: 0,
    active_listings: 2,
    pending_listings: 0,
    sold_listings: 0,
    total_views: 112,
    estimated_revenue: 0,
    recent_entries: [],
    activity_by_day: [],
    investment_summary: {},
  } as any;

  const recommendationHistory = [
    {
      id: 'rec-history-1',
      title: 'Follow up on seller docs',
      reason: 'Completed from the dashboard queue.',
      updated_at: '2026-03-31T15:00:00.000Z',
    },
  ];

  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    notifyError.mockReset();
    notifySuccess.mockReset();
    push.mockReset();

    fetchJson.mockImplementation((path: string) => {
      if (path === '/dashboard/stats') return Promise.resolve(stats);
      if (path === '/recommendations/history') return Promise.resolve(recommendationHistory);
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });
  });

  it('defaults to Priorities with the compact triage header', async () => {
    render(<DashboardPage />);

    expect(await screen.findByRole('heading', { name: 'Daily triage' })).toBeInTheDocument();
    expect(screen.getByLabelText('Daily summary')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: /Priorities/i })).toHaveAttribute('aria-pressed', 'true'));
    expect(screen.queryByText('Start with what needs action now.')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: 'Call the lender before noon' })).toBeInTheDocument();
    expect(screen.queryByDisplayValue('Offer 2pm or 4pm.')).not.toBeInTheDocument();
  });

  it('switches to Due Today and shows task editing only in the detail rail', async () => {
    const user = userEvent.setup();
    render(<DashboardPage />);

    await screen.findByRole('heading', { name: 'Daily triage' });
    await user.click(screen.getByRole('button', { name: /Due Today/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 3, name: 'Confirm showing window' })).toBeInTheDocument();
    });
    expect(screen.getByDisplayValue('Offer 2pm or 4pm.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save changes' })).toBeInTheDocument();
  });

  it('switches to Hot Leads and updates the detail panel', async () => {
    const user = userEvent.setup();
    render(<DashboardPage />);

    await screen.findByRole('heading', { name: 'Daily triage' });
    await user.click(screen.getByRole('button', { name: /Hot Leads/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 3, name: 'Amber Farooqui' })).toBeInTheDocument();
    });
    expect(screen.getByRole('link', { name: 'Open inbox' })).toHaveAttribute('href', '/leads/9');
  });

  it('combines notifications and watch prompts in the Signals queue', async () => {
    const user = userEvent.setup();
    render(<DashboardPage />);

    await screen.findByRole('heading', { name: 'Daily triage' });
    await user.click(screen.getByRole('button', { name: /Signals/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 3, name: 'New buyer interest' })).toBeInTheDocument();
    });
    expect(screen.getByRole('heading', { level: 3, name: 'Westside buyers' })).toBeInTheDocument();
    expect(screen.getByText('Follow up on seller docs')).toBeInTheDocument();
  });

  it('shows a first-run setup flow when no dashboard data exists and can create a sample lead', async () => {
    const user = userEvent.setup();

    fetchJson.mockImplementation((path: string) => {
      if (path === '/dashboard/stats') {
        return Promise.resolve({
          ...stats,
          metrics: {
            ...stats.metrics,
            pipeline_value: 0,
          },
          featured_listings: [],
          hot_leads: [],
          due_today_tasks: [],
          at_risk_deals: [],
          recommendations: [],
          notifications: [],
          mls_watch_summaries: [],
          total_listings: 0,
          total_leads: 0,
          total_investments: 0,
        });
      }
      if (path === '/recommendations/history') return Promise.resolve([]);
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });

    sendJson.mockResolvedValue({ id: 101 });

    render(<DashboardPage />);

    expect(await screen.findByRole('heading', { name: 'Set up one live workflow before triage starts' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Create Sample Lead' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/leads/intake', expect.objectContaining({
      payload: expect.objectContaining({ name: 'Jordan Lee' }),
    })));
    expect(notifySuccess).toHaveBeenCalledWith('Sample lead created. Opening Leads so you can review the inbox.');
    expect(push).toHaveBeenCalledWith('/leads');
  });
});
