import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import WorkspacePage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const notifyError = jest.fn();
const notifySuccess = jest.fn();
const consumeAssistantWorkflow = jest.fn();
const push = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  updateJson: (...args: unknown[]) => updateJson(...args),
}));

jest.mock('@/lib/assistantWorkflow', () => ({
  consumeAssistantWorkflow: () => consumeAssistantWorkflow(),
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

jest.mock('@/components/ui/GeneratedMessageCard', () => function GeneratedMessageCard({ message }: any) {
  return <div>{message.subject ?? message.id}</div>;
});

jest.mock('@/components/ui/RecommendationCard', () => function RecommendationCard({ recommendation }: any) {
  return <div>{recommendation.title}</div>;
});

jest.mock('@/components/ui/ScoreBadge', () => function ScoreBadge({ value }: any) {
  return <span>{String(value)}</span>;
});

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push }),
}));

function buildListing(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    image: '/listing.jpg',
    price: 1250000,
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
    tags: ['view'],
    insights: [],
    ...overrides,
  } as any;
}

function buildListingDetail(overrides: Record<string, unknown> = {}) {
  return {
    ...buildListing(),
    notes: 'Seller prefers weekday showings.',
    lot_size_sqft: 5800,
    features: ['Open floor plan'],
    upgrades: ['Kitchen renovation'],
    neighborhood_highlights: ['Near retail'],
    hoa_information: 'No HOA',
    tone: 'modern',
    mls_description: 'MLS copy',
    social_version: 'Social copy',
    luxury_version: 'Luxury copy',
    gallery_images: ['/gallery-1.jpg'],
    generated_assets: [],
    ...overrides,
  } as any;
}

describe('WorkspacePage', () => {
  const listings = [
    buildListing(),
    buildListing({ id: 2, address: '55 Sunset Ridge', city: 'Beverly Hills', neighborhood: 'Trousdale', price: 3100000, status: 'pending' }),
  ];
  const leads = [
    {
      id: 9,
      name: 'Amber Farooqui',
      property_address: '123 Ocean View Ave',
      source: 'Website',
      heat_score: 'hot',
      next_best_action: 'Schedule showing follow-up',
      ai_summary: 'Buyer is asking about timing.',
    },
  ];
  const history = [
    {
      kind: 'listing',
      created_at: '2026-03-31T16:00:00.000Z',
      input: { address: '123 Ocean View Ave', neighborhood: 'Westchester', property_type: 'Single-family home' },
      output: { summary: 'Generated listing copy' },
    },
  ];
  const opportunities = [
    {
      id: 'opp-1',
      listing_id: 1,
      type: 'price-drop',
      title: 'Price drop follow-up',
      summary: 'Reach recent buyers after the listing price changed.',
      severity: 'opportunity',
      priority: 'high',
      cta_label: 'Open',
    },
  ];
  const notifications = [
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
  ];
  const stats = {
    metrics: { active_listings: 2, new_leads: 3, pending_deals: 1, pipeline_value: 4200000, tasks_due_today: 1 },
    featured_listings: [],
    recent_leads: [],
    hot_leads: leads,
    due_today_tasks: [
      {
        id: 31,
        title: 'Confirm showing window',
        due_date: '2026-03-31T18:00:00.000Z',
        priority: 'high',
        status: 'open',
        review_state: 'new',
        recurring_rule: 'none',
        related_entity_type: 'lead',
        related_entity_id: 9,
        notes: 'Offer 2pm or 4pm.',
        created_at: '2026-03-31T09:00:00.000Z',
      },
    ],
    pipeline_items: [],
    at_risk_deals: [
      {
        id: 71,
        title: 'Ocean View escrow',
        stage: 'pending',
        deal_value: 1250000,
        confidence_label: 'watch',
        at_risk: true,
        client_name: 'Amber Farooqui',
        next_action: 'Call lender for update.',
        days_in_stage: 6,
        stage_updated_at: '2026-03-29T09:00:00.000Z',
        created_at: '2026-03-01T09:00:00.000Z',
      },
    ],
    recent_activity: [],
    recommendations: [
      {
        id: 'rec-1',
        title: 'Refresh hero copy',
        reason: 'Traffic is up but inquiry conversion is flat.',
        priority: 'medium',
        related_entity_type: 'property',
        related_entity_id: 1,
        entity_label: '123 Ocean View Ave',
        cta_label: 'Open',
        action_path: '/listings/1',
      },
    ],
    notifications,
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
    recent_entries: history,
    activity_by_day: [],
    investment_summary: {},
  } as any;

  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    notifyError.mockReset();
    notifySuccess.mockReset();
    consumeAssistantWorkflow.mockReset();
    push.mockReset();
    consumeAssistantWorkflow.mockReturnValue(null);

    fetchJson.mockImplementation((path: string) => {
      if (path === '/listings') return Promise.resolve(listings);
      if (path === '/leads') return Promise.resolve(leads);
      if (path === '/history/recent?limit=24') return Promise.resolve(history);
      if (path === '/dashboard/stats') return Promise.resolve(stats);
      if (path === '/listings/feed/opportunities') return Promise.resolve(opportunities);
      if (path === '/notifications') return Promise.resolve(notifications);
      if (path === '/workspace/views') return Promise.resolve([]);
      if (path === '/listings/1') return Promise.resolve(buildListingDetail());
      if (path === '/listings/2') return Promise.resolve(buildListingDetail({ id: 2, address: '55 Sunset Ridge', city: 'Beverly Hills' }));
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });
  });

  it('defaults to Operations with Inventory active', async () => {
    render(<WorkspacePage />);

    expect(await screen.findByRole('heading', { name: 'Hybrid operations desk' })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Operations' })).toHaveAttribute('aria-pressed', 'true'));
    expect(screen.getByRole('button', { name: /Inventory/i })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getAllByText('123 Ocean View Ave').length).toBeGreaterThan(0);
    expect(screen.queryByText('Build listing copy without leaving the workspace')).not.toBeInTheDocument();
  });

  it('launches the assistant with a structured workspace page snapshot', async () => {
    const user = userEvent.setup();
    const handler = jest.fn();
    window.addEventListener('assistant:set-context', handler as EventListener);

    render(<WorkspacePage />);

    await screen.findByRole('heading', { name: 'Hybrid operations desk' });
    const askAssistant = await screen.findByRole('button', { name: 'Ask Assistant' });
    await user.click(askAssistant);

    expect(handler).toHaveBeenCalled();
    const event = handler.mock.calls[0][0] as CustomEvent;
    expect(event.detail.context.route).toBe('/workspace');
    expect(event.detail.context.page_context.page_title).toBe('Workspace');
    expect(event.detail.context.page_context.selected_entities[0].label).toBe('123 Ocean View Ave');

    window.removeEventListener('assistant:set-context', handler as EventListener);
  });

  it('switches into Studio mode and hides operations queue content', async () => {
    const user = userEvent.setup();
    render(<WorkspacePage />);

    await screen.findByRole('heading', { name: 'Hybrid operations desk' });
    await user.click(screen.getByRole('button', { name: 'Studio' }));

    expect(screen.getByRole('button', { name: 'Studio' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText('Build listing copy without leaving the workspace')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Inventory' })).not.toBeInTheDocument();
  });

  it('switches queue views from the left rail', async () => {
    const user = userEvent.setup();
    render(<WorkspacePage />);

    await screen.findByRole('heading', { name: 'Search live stock' });
    await user.click(screen.getByRole('button', { name: /Opportunities/i }));

    expect(screen.getByRole('button', { name: /Opportunities/i })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getAllByText('Price drop follow-up').length).toBeGreaterThan(0);
    expect(screen.queryByText('Search live stock')).not.toBeInTheDocument();
  });

  it('keeps inventory More Filters collapsed by default and expands them on demand', async () => {
    const user = userEvent.setup();
    render(<WorkspacePage />);

    await screen.findByText('Search live stock');
    expect(screen.queryByText('Min Price')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'More Filters' }));

    expect(screen.getByText('Min Price')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Available' })).toBeInTheDocument();
  });

  it('renders the workspace even when an optional bootstrap panel request fails', async () => {
    fetchJson.mockImplementation((path: string) => {
      if (path === '/listings') return Promise.resolve(listings);
      if (path === '/leads') return Promise.resolve(leads);
      if (path === '/history/recent?limit=24') return Promise.resolve(history);
      if (path === '/dashboard/stats') return Promise.resolve(stats);
      if (path === '/listings/feed/opportunities') return Promise.reject(new Error('Timed out loading opportunities'));
      if (path === '/notifications') return Promise.resolve(notifications);
      if (path === '/workspace/views') return Promise.resolve([]);
      if (path === '/listings/1') return Promise.resolve(buildListingDetail());
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });

    render(<WorkspacePage />);

    expect(await screen.findByRole('heading', { name: 'Hybrid operations desk' })).toBeInTheDocument();
    expect(screen.getAllByText('123 Ocean View Ave').length).toBeGreaterThan(0);
    expect(screen.getByText('0')).toBeInTheDocument();
    expect(notifyError).not.toHaveBeenCalledWith('Timed out loading opportunities');
  });
});
