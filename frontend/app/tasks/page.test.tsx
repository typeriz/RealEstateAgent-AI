import '@testing-library/jest-dom';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import TasksPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const notifyError = jest.fn();
const notifySuccess = jest.fn();
const consumeAssistantWorkflow = jest.fn();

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

function buildTask(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    title: 'Confirm showing time',
    due_date: new Date('2026-03-31T16:00:00.000Z').toISOString(),
    priority: 'high',
    status: 'open',
    review_state: 'new',
    recurring_rule: 'none',
    related_entity_type: 'lead',
    related_entity_id: 7,
    origin_type: 'assistant',
    origin_id: 'origin-1',
    origin_title: 'Reply queue',
    origin_action_path: '/command-center',
    notes: 'Offer two time slots.',
    created_at: new Date('2026-03-30T15:00:00.000Z').toISOString(),
    updated_at: new Date('2026-03-30T15:30:00.000Z').toISOString(),
    ...overrides,
  } as any;
}

async function waitForTasksLoaded() {
  await waitFor(() => {
    expect(screen.queryByText('Loading tasks...')).not.toBeInTheDocument();
  });
}

async function renderTasksPage() {
  await act(async () => {
    render(<TasksPage />);
    await Promise.resolve();
  });
  await waitForTasksLoaded();
}

describe('TasksPage', () => {
  const tasks = [
    buildTask(),
    buildTask({
      id: 2,
      title: 'Send overdue packet',
      due_date: new Date('2026-03-30T16:00:00.000Z').toISOString(),
      notes: 'Past due follow-up.',
    }),
    buildTask({
      id: 3,
      title: 'Coordinate photographer',
      status: 'in_progress',
      due_date: new Date('2026-04-01T17:00:00.000Z').toISOString(),
      related_entity_type: 'listing',
      related_entity_id: 21,
      review_state: 'reviewed',
    }),
    buildTask({
      id: 4,
      title: 'Waiting on HOA docs',
      due_date: new Date('2026-04-02T18:00:00.000Z').toISOString(),
      review_state: 'waiting',
      priority: 'medium',
    }),
    buildTask({
      id: 5,
      title: 'Completed disclosure review',
      due_date: new Date('2026-03-29T18:00:00.000Z').toISOString(),
      status: 'completed',
      review_state: 'reviewed',
      notes: 'Already resolved.',
    }),
  ];

  beforeAll(() => {
    jest.useFakeTimers();
    jest.setSystemTime(new Date('2026-03-31T10:00:00.000Z'));
  });

  afterAll(() => {
    jest.useRealTimers();
  });

  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    notifyError.mockReset();
    notifySuccess.mockReset();
    consumeAssistantWorkflow.mockReset();
    consumeAssistantWorkflow.mockReturnValue(null);

    fetchJson.mockImplementation((path: string, options?: RequestInit) => {
      if (path === '/tasks') {
        return Promise.resolve(tasks);
      }
      if (path.startsWith('/tasks/') && options?.method === 'DELETE') {
        return Promise.resolve({ ok: true });
      }
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });
  });

  it('renders the compact workspace header with Today as the default queue', async () => {
    await renderTasksPage();

    expect(screen.getByRole('heading', { name: 'Task queue' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Today$/ })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByText('0 selected')).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Create Task' })).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'Confirm showing time' })).toBeInTheDocument();
    expect(screen.queryByText('Send overdue packet')).not.toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'Open Origin' })[0]).toHaveAttribute('href', '/command-center');
  });

  it('filters the queue from the left rail', async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    await renderTasksPage();

    await user.click(screen.getByRole('button', { name: /^Overdue$/ }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 2, name: 'Send overdue packet' })).toBeInTheDocument();
    });
    expect(screen.queryByRole('heading', { level: 2, name: 'Confirm showing time' })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^Completed$/ }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 2, name: 'Completed disclosure review' })).toBeInTheDocument();
    });
    expect(screen.queryByRole('heading', { level: 2, name: 'Send overdue packet' })).not.toBeInTheDocument();
  });

  it('opens New Task on demand and shows batch actions only after selection', async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    await renderTasksPage();

    expect(screen.queryByText('Batch Complete')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'New Task' }));
    expect(await screen.findByRole('heading', { name: 'Create work without leaving the queue' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^Today$/ }));
    await user.click(screen.getByRole('checkbox', { name: 'Select Confirm showing time' }));
    expect(screen.getByText('Batch Complete')).toBeInTheDocument();
  });

  it('keeps more filters collapsed by default and applies secondary filters', async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    await renderTasksPage();

    expect(screen.queryByLabelText('Entity')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'More Filters' }));
    await user.selectOptions(screen.getByLabelText('Entity'), 'listing');
    await user.click(screen.getByRole('button', { name: /^All$/ }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 2, name: 'Coordinate photographer' })).toBeInTheDocument();
    });
    expect(screen.queryByRole('heading', { level: 2, name: 'Confirm showing time' })).not.toBeInTheDocument();
  });

  it('updates the detail panel when selecting a different task', async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    await renderTasksPage();

    await user.click(screen.getByRole('button', { name: /^All$/ }));
    await user.click(screen.getByRole('heading', { level: 3, name: 'Coordinate photographer' }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 2, name: 'Coordinate photographer' })).toBeInTheDocument();
    });
  });

  it('opens task details from the row keyboard interaction', async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    await renderTasksPage();

    await user.click(screen.getByRole('button', { name: /^All$/ }));
    const row = screen.getByRole('button', { name: 'Open details for Coordinate photographer' });
    row.focus();
    await user.keyboard('{Enter}');

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 2, name: 'Coordinate photographer' })).toBeInTheDocument();
    });
  });
});
