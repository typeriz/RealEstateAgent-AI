import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import WorkspacePage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const notifyError = jest.fn();
const notifySuccess = jest.fn();
const push = jest.fn();
const replace = jest.fn();
let searchParams = new URLSearchParams();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push, replace }),
  usePathname: () => '/workspace',
  useSearchParams: () => searchParams,
}));

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  updateJson: (...args: unknown[]) => updateJson(...args),
}));

jest.mock('@/lib/assistantWorkflow', () => ({
  consumeAssistantWorkflow: jest.fn(() => null),
}));

jest.mock('@/lib/assistantPageContext', () => ({
  registerAssistantPageContext: jest.fn(),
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

function buildListingDetail(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    address: '123 Ocean View Ave',
    city: 'Los Angeles',
    neighborhood: 'Pacific Palisades',
    price: 1250000,
    status: 'active',
    property_type: 'single_family',
    hoa_information: 'No HOA',
    beds: 4,
    baths: 3,
    sqft: 2450,
    image_urls: [],
    generated_assets: [],
    ...overrides,
  } as any;
}

const listings = [
  {
    id: 1,
    address: '123 Ocean View Ave',
    city: 'Los Angeles',
    neighborhood: 'Pacific Palisades',
    price: 1250000,
    status: 'active',
    property_type: 'single_family',
    beds: 4,
    baths: 3,
    sqft: 2450,
    image_url: null,
    created_at: '2026-04-01T10:00:00Z',
  },
] as any;

const leads = [
  {
    id: 1,
    name: 'Jordan Avery',
    stage: 'active',
    heat_score: 'hot',
    reply_needed: true,
    next_best_action: 'Call today',
    property_address: '123 Ocean View Ave',
    latest_message_preview: 'Any updates?',
    ai_summary: 'High intent buyer',
    email: 'demo.owner@example.test',
    phone: '555-111-2222',
    source: 'Referral',
    created_at: '2026-04-01T10:00:00Z',
  },
] as any;

const history = [
  {
    kind: 'listing',
    created_at: '2026-04-01T10:00:00Z',
    input: { address: '123 Ocean View Ave' },
    output: { headline: 'Ocean View stunner' },
  },
] as any;

const opportunities = [
  {
    id: 'opp-1',
    listing_id: 1,
    title: 'Price drop follow-up',
    summary: 'Reach out to matched buyers.',
    description: 'Follow up on a fresh opportunity.',
    priority: 'high',
  },
] as any;

const notifications = [
  {
    id: 'notif-1',
    title: 'New lead reply',
    message: 'Rzwan replied to your last note.',
    created_at: '2026-04-01T11:00:00Z',
    type: 'lead',
    priority: 'high',
  },
] as any;

const stats = {
  active_listings: 1,
  hot_leads_count: 1,
  deals_at_risk_count: 1,
  recommendations: [],
  due_today_tasks: [],
  hot_leads: leads,
  at_risk_deals: [
    {
      id: 1,
      title: '123 Ocean View Ave escrow',
      client_name: 'Jordan Avery',
      stage: 'offer',
      deal_value: 1250000,
      at_risk: true,
      next_action: 'Reconfirm lender timeline',
    },
  ],
  featured_listings: listings,
  notifications,
  mls_watch_summaries: [],
} as any;

describe('WorkspacePage', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    notifyError.mockReset();
    notifySuccess.mockReset();
    push.mockReset();
    replace.mockReset();
    searchParams = new URLSearchParams();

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

  it('defaults to the operations workspace with Inventory active', async () => {
    render(<WorkspacePage />);

    expect(await screen.findByRole('heading', { name: 'Workspace' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Choose a queue' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Inventory/i })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getAllByText('123 Ocean View Ave').length).toBeGreaterThan(0);
    expect(screen.getByText('Studio runs separately')).toBeInTheDocument();
  });

  it('launches the assistant with a structured workspace page snapshot', async () => {
    const user = userEvent.setup();
    const handler = jest.fn();
    window.addEventListener('assistant:set-context', handler as EventListener);

    render(<WorkspacePage />);

    await screen.findByRole('heading', { name: 'Workspace' });
    const askAssistant = await screen.findByRole('button', { name: 'Ask Assistant' });
    await user.click(askAssistant);

    expect(handler).toHaveBeenCalled();
    const event = handler.mock.calls[0][0] as CustomEvent;
    expect(event.detail.context.route).toBe('/workspace');
    expect(event.detail.context.page_context.page_title).toBe('Workspace');
    expect(event.detail.context.page_context.selected_entities[0].label).toBe('123 Ocean View Ave');

    window.removeEventListener('assistant:set-context', handler as EventListener);
  });

  it('surfaces a dedicated studio landing link from workspace operations', async () => {
    render(<WorkspacePage />);

    await screen.findByRole('heading', { name: 'Workspace' });

    expect(screen.getByRole('link', { name: 'Open Studio' })).toHaveAttribute('href', '/workspace/studio');
    expect(screen.getByRole('link', { name: 'Open Studio' })).toHaveAttribute('href', '/workspace/studio');
    expect(screen.getByText('Studio runs separately')).toBeInTheDocument();
  });

  it('switches queue views from the left rail', async () => {
    const user = userEvent.setup();
    render(<WorkspacePage />);

    await screen.findByRole('heading', { name: 'Search live stock' });
    await user.click(screen.getByRole('button', { name: /Opportunities/i }));

    expect(await screen.findByRole('button', { name: /Opportunities/i })).toHaveAttribute('aria-pressed', 'true');
    expect((await screen.findAllByText('Price drop follow-up')).length).toBeGreaterThan(0);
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

    expect(await screen.findByRole('heading', { name: 'Workspace' })).toBeInTheDocument();
    expect(screen.getAllByText('123 Ocean View Ave').length).toBeGreaterThan(0);
    expect(await screen.findByText('No recommendations are tied to this listing right now.')).toBeInTheDocument();
    expect(notifyError).not.toHaveBeenCalledWith('Timed out loading opportunities');
  });

  it('hydrates inventory filters from the URL and syncs queue changes back to the query string', async () => {
    const user = userEvent.setup();
    searchParams = new URLSearchParams('search=Ocean&city=Los&beds=4');

    render(<WorkspacePage />);

    expect(await screen.findByRole('heading', { name: 'Search live stock' })).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Search inventory' })).toHaveValue('Ocean');
    expect(screen.getByRole('textbox', { name: 'City' })).toHaveValue('Los');
    expect(screen.getByRole('button', { name: 'More Filters' })).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByDisplayValue('4')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Opportunities/i }));

    await waitFor(() => expect(replace).toHaveBeenCalledWith(
      '/workspace?search=Ocean&city=Los&beds=4&queue=opportunities',
      { scroll: false },
    ));
  });
});
