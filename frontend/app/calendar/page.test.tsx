import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import CalendarPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  updateJson: (...args: unknown[]) => updateJson(...args),
}));

describe('CalendarPage', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    window.sessionStorage.clear();
    window.history.replaceState({}, '', '/calendar');
    window.confirm = jest.fn(() => true);

    fetchJson.mockImplementation((path: string) => {
      if (path === '/tasks') {
        return Promise.resolve([
          {
            id: 12,
            title: 'Confirm disclosures',
            due_date: new Date().toISOString(),
            notes: 'Need seller confirmation',
            priority: 'high',
            related_entity_type: 'lead',
          },
        ]);
      }
      if (path === '/leads') {
        return Promise.resolve([
          {
            id: 99,
            name: 'Jordan Avery',
            stage: 'touring',
            next_follow_up_at: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
            last_contacted_at: null,
            next_best_action: 'Confirm touring time',
            property_address: '123 Main St',
          },
        ]);
      }
      if (path === '/integrations/calendar/events') {
        return Promise.resolve({
          provider: 'gmail',
          account_email: 'ziza.mailer@gmail.com',
          events: [
            {
              id: 'evt-1',
              title: 'Meeting with Jordan Avery',
              starts_at: new Date().toISOString(),
              ends_at: new Date(Date.now() + 60 * 60 * 1000).toISOString(),
              location: 'Conference Room',
              web_link: 'https://calendar.google.com/event?eid=evt-1',
            },
          ],
        });
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });
  });

  it('defaults to Today with All filters and connected provider status', async () => {
    render(<CalendarPage />);

    expect(await screen.findByText('Calendar workspace')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /Today/i }).find((button) => button.getAttribute('aria-pressed') === 'true')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true');
    expect(await screen.findByText('ziza.mailer@gmail.com')).toBeInTheDocument();
  });

  it('filters agenda when switching source filters and time windows', async () => {
    const user = userEvent.setup();
    render(<CalendarPage />);

    expect((await screen.findAllByText('Meeting with Jordan Avery')).length).toBeGreaterThan(0);
    await user.click(screen.getByRole('button', { name: 'Tasks' }));

    expect(screen.getByRole('button', { name: 'Tasks' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getAllByText('Confirm disclosures').length).toBeGreaterThan(0);
    expect(screen.queryAllByText('Meeting with Jordan Avery')).toHaveLength(0);

    await user.click(screen.getByRole('button', { name: /Upcoming/i }));
    expect(screen.getByRole('button', { name: /Upcoming/i })).toHaveAttribute('aria-pressed', 'true');
  });

  it('focuses a selected day from the month grid into the agenda', async () => {
    const user = userEvent.setup();
    render(<CalendarPage />);

    expect((await screen.findAllByText('Meeting with Jordan Avery')).length).toBeGreaterThan(0);
    await user.click(screen.getAllByRole('button', { name: /Open day/i })[0]);

    expect(screen.getByRole('button', { name: 'Clear day focus' })).toBeInTheDocument();
  });

  it('caps dense month cells with a more button while keeping month cells readable', async () => {
    const now = new Date();
    const baseStart = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 9, 0, 0, 0);
    const crowdedEvents = Array.from({ length: 5 }, (_, index) => ({
      id: `evt-${index + 1}`,
      title: `Long month-view strategy session title ${index + 1} for buyers and sellers`,
      starts_at: new Date(baseStart.getTime() + index * 60 * 60 * 1000).toISOString(),
      ends_at: new Date(baseStart.getTime() + (index + 1) * 60 * 60 * 1000).toISOString(),
      location: `Conference Room ${index + 1}`,
      web_link: `https://calendar.google.com/event?eid=evt-${index + 1}`,
    }));

    fetchJson.mockImplementation((path: string) => {
      if (path === '/tasks') return Promise.resolve([]);
      if (path === '/leads') return Promise.resolve([]);
      if (path === '/integrations/calendar/events') {
        return Promise.resolve({
          provider: 'gmail',
          account_email: 'ziza.mailer@gmail.com',
          events: crowdedEvents,
        });
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });

    const user = userEvent.setup();
    render(<CalendarPage />);

    expect(await screen.findByText('Calendar workspace')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Month Visible month/i }));

    expect(screen.getByTitle(/Long month-view strategy session title 1 .* •/i)).toBeInTheDocument();
    expect(screen.queryByTitle(/Long month-view strategy session title 4 .* •/i)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: '+2 more' })).toBeInTheDocument();
  });

  it('keeps dense month-cell overflow counts stable for same-day utc events', async () => {
    const now = new Date();
    const baseUtcStart = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 12, 0, 0, 0);
    const crowdedUtcEvents = Array.from({ length: 5 }, (_, index) => ({
      id: `utc-evt-${index + 1}`,
      title: `UTC month-view strategy session ${index + 1}`,
      starts_at: new Date(baseUtcStart.getTime() + index * 60 * 60 * 1000).toISOString(),
      ends_at: new Date(baseUtcStart.getTime() + (index + 1) * 60 * 60 * 1000).toISOString(),
      location: `UTC Room ${index + 1}`,
      web_link: `https://calendar.google.com/event?eid=utc-evt-${index + 1}`,
    }));

    fetchJson.mockImplementation((path: string) => {
      if (path === '/tasks') return Promise.resolve([]);
      if (path === '/leads') return Promise.resolve([]);
      if (path === '/integrations/calendar/events') {
        return Promise.resolve({
          provider: 'gmail',
          account_email: 'ziza.mailer@gmail.com',
          events: crowdedUtcEvents,
        });
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });

    const user = userEvent.setup();
    render(<CalendarPage />);

    expect(await screen.findByText('Calendar workspace')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Month Visible month/i }));

    expect(screen.getByRole('button', { name: '+2 more' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '+1 more' })).not.toBeInTheDocument();
  });

  it('opens assistant calendar compose workflow and creates an event', async () => {
    window.sessionStorage.setItem(
      'assistant-workflow',
      JSON.stringify({
        type: 'calendar.compose',
        title: 'Showing Appointment',
        starts_at: '2026-03-25T10:00:00.000Z',
        ends_at: '2026-03-25T11:00:00.000Z',
        location: '123 Main St',
        description: 'Meet buyers on site',
      }),
    );
    sendJson.mockResolvedValue({ provider: 'gmail', event: { id: 'evt-1', title: 'Showing Appointment' } });

    const user = userEvent.setup();
    render(<CalendarPage />);

    expect(await screen.findByDisplayValue('Showing Appointment')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Create Event' }));

    await waitFor(() => expect(sendJson).toHaveBeenCalledWith('/integrations/calendar/events', expect.objectContaining({ title: 'Showing Appointment' })));
  });

  it('deletes a scheduled calendar event from the agenda', async () => {
    let events = [
      {
        id: 'evt-1',
        title: 'Meeting with Jordan Avery',
        starts_at: new Date().toISOString(),
        ends_at: new Date(Date.now() + 60 * 60 * 1000).toISOString(),
        location: 'Conference Room',
        web_link: 'https://calendar.google.com/event?eid=evt-1',
      },
    ];

    fetchJson.mockImplementation((path: string, init?: RequestInit) => {
      if (path === '/tasks') {
        return Promise.resolve([]);
      }
      if (path === '/leads') {
        return Promise.resolve([]);
      }
      if (path === '/integrations/calendar/events/evt-1?provider=gmail' && init?.method === 'DELETE') {
        events = [];
        return Promise.resolve({ id: 'evt-1', deleted: true, provider: 'gmail' });
      }
      if (path === '/integrations/calendar/events') {
        return Promise.resolve({ provider: 'gmail', account_email: 'ziza.mailer@gmail.com', events });
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });

    const user = userEvent.setup();
    render(<CalendarPage />);

    expect(await screen.findByRole('button', { name: 'Delete Meeting with Jordan Avery' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Delete Meeting with Jordan Avery' }));

    await waitFor(() =>
      expect(fetchJson).toHaveBeenCalledWith('/integrations/calendar/events/evt-1?provider=gmail', { method: 'DELETE' }),
    );
  });

  it('disables new provider event creation when the calendar provider is offline', async () => {
    fetchJson.mockImplementation((path: string) => {
      if (path === '/tasks') return Promise.resolve([]);
      if (path === '/leads') return Promise.resolve([]);
      if (path === '/integrations/calendar/events') return Promise.resolve({ provider: null, account_email: null, events: [] });
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });

    render(<CalendarPage />);

    expect(await screen.findByText('Calendar workspace')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'New Event' })).toBeDisabled();
    expect(screen.getByText(/Calendar creation is offline until a provider is connected/i)).toBeInTheDocument();
  });

  it('reschedules a task directly from the agenda', async () => {
    const user = userEvent.setup();
    updateJson.mockResolvedValue({ id: 12 });

    render(<CalendarPage />);

    expect((await screen.findAllByText('Confirm disclosures')).length).toBeGreaterThan(0);
    await user.click(screen.getByRole('button', { name: 'Tasks' }));
    await user.click(screen.getByRole('button', { name: 'Move due time' }));
    fireEvent.change(screen.getByLabelText('Starts'), { target: { value: '2026-04-05T14:30' } });
    await user.click(screen.getByRole('button', { name: 'Save Task Time' }));

    await waitFor(() => expect(updateJson).toHaveBeenCalledWith('/tasks/12', { due_date: new Date('2026-04-05T14:30').toISOString() }));
  });
});
