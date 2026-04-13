import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import TransactionsPage from './page';

const fetchJson = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
}));

const summaryPayload = {
  type: 'transactions_summary',
  summary: {
    active_deals: 3,
    at_risk_deals: 1,
    missing_doc_alerts: 2,
    overdue_coordination_tasks: 1,
    deadlines_due_this_week: 4,
  },
  rows: [
    {
      lead_id: 1,
      lead_name: 'Timeline Buyer',
      stage: 'pending',
      health_status: 'red',
      health_label: 'Red / At Risk',
      top_risk: 'Purchase agreement is not found',
      missing_item_count: 3,
      next_deadline: '2026-04-15',
      deadline_status: 'due_soon',
      coverage_status: 'not_found',
      stale_activity: false,
      quick_actions: [
        { id: 'qa-1', label: 'Open Deal', kind: 'route', route: '/leads/1' },
        { id: 'qa-2', label: 'Create Task', kind: 'assistant_prompt', prompt: 'Create a transaction coordination task for Timeline Buyer.' },
      ],
    },
  ],
  missing_coverage_groups: [
    { concept: 'tds', label: 'TDS', count: 2, lead_ids: [1, 2], lead_names: ['Timeline Buyer', 'Ocean Seller'] },
  ],
  upcoming_obligations: [
    { id: 'obl-1', lead_id: 1, lead_name: 'Timeline Buyer', title: 'Inspection contingency deadline', due_date: '2026-04-15', status: 'due_soon', has_task_coverage: false },
  ],
  recent_updates: [
    { id: 'update-1', lead_id: 1, lead_name: 'Timeline Buyer', title: 'Document updated: seller_disclosures.pdf', description: 'Disclosure packet refreshed.', update_type: 'document', timestamp: '2026-04-13T08:30:00.000Z' },
  ],
  filters: [
    { id: 'at_risk', label: 'At Risk', count: 1 },
    { id: 'closing_soon', label: 'Closing Soon', count: 1 },
    { id: 'missing_disclosures', label: 'Missing Disclosures', count: 2 },
  ],
  generated_at: '2026-04-13T08:45:00.000Z',
} as any;

describe('TransactionsPage', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    fetchJson.mockImplementation((path: string) => {
      if (path === '/transactions/summary') return Promise.resolve(summaryPayload);
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });
  });

  it('renders the transaction coordinator monitoring dashboard', async () => {
    render(<TransactionsPage />);

    expect(await screen.findByRole('heading', { name: 'Transactions' })).toBeInTheDocument();
    expect(screen.getByText('Active deals')).toBeInTheDocument();
    expect(screen.getByText('Timeline Buyer')).toBeInTheDocument();
    expect(screen.getByText('Red / At Risk')).toBeInTheDocument();
    expect(screen.getByText('Inspection contingency deadline')).toBeInTheDocument();
    expect(screen.getByText('Document updated: seller_disclosures.pdf')).toBeInTheDocument();
  });

  it('filters the health table from the quick filters', async () => {
    const user = userEvent.setup();
    render(<TransactionsPage />);

    await screen.findByRole('heading', { name: 'Transactions' });
    await user.click(screen.getByRole('button', { name: 'At Risk' }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'At Risk' })).toHaveAttribute('aria-pressed', 'true');
    });
    expect(screen.getByText('Timeline Buyer')).toBeInTheDocument();
  });
});
