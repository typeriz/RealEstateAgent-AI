import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import CalendarPage from './page';

const fetchJson = jest.fn();
const sendJson = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
}));

describe('CalendarPage', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    window.sessionStorage.clear();
    window.history.replaceState({}, '', '/calendar');

    fetchJson.mockImplementation((path: string) => {
      if (path === '/tasks') {
        return Promise.resolve([]);
      }
      if (path === '/leads') {
        return Promise.resolve([]);
      }
      if (path === '/integrations/calendar/events') {
        return Promise.resolve({ events: [] });
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });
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
});
