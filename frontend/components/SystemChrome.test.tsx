import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import { axe } from 'jest-axe';
import userEvent from '@testing-library/user-event';

import SystemChrome from './SystemChrome';

const push = jest.fn();
let mockPathname = '/command-center';
let mockTheme = 'chrome';

jest.mock('next/navigation', () => ({
  usePathname: () => mockPathname,
  useRouter: () => ({ push }),
}));

jest.mock('./ThemeProvider', () => ({
  useThemeMode: () => ({
    theme: mockTheme,
    setTheme: jest.fn(),
    toggleTheme: jest.fn(),
  }),
}));

jest.mock('./ThemeToggle', () => () => <div>Theme Toggle</div>);
jest.mock('./system/UserProfile', () => () => <div>User Profile</div>);
jest.mock('./system/CommandPalette', () => () => null);
jest.mock('./system/QuickMenu', () => () => null);
jest.mock('../public/logo-mark.png', () => ({ src: '/logo-mark.png' }));
jest.mock('../public/logo-mark-orange-amber.png', () => ({ src: '/logo-mark-orange-amber.png' }));
jest.mock('../public/logo-mark-chrome.png', () => ({ src: '/logo-mark-chrome.png' }));
jest.mock('../public/logo-mark-wine.png', () => ({ src: '/logo-mark-wine.png' }));

jest.mock('./system/systemRoutes', () => ({
  createRouteItems: [],
  systemRoutes: [],
}));

jest.mock('./system/systemMemory', () => ({
  loadPinnedRecords: () => [],
  loadRecentActions: () => [],
  recordRecentAction: jest.fn(),
  routeItemForPathname: () => ({ label: 'Command Center', description: 'Assistant home', route: '/command-center' }),
  shellMemoryFallbackRecent: () => [],
  togglePinnedRecord: () => true,
}));

jest.mock('@/lib/assistantWorkflow', () => ({
  dispatchAssistantWorkflow: jest.fn(),
}));

jest.mock('@/hooks/useDailyBrief', () => ({
  useDailyBrief: () => ({
    brief: {
      summary: '3 tasks overdue',
      hot_leads_count: 1,
      overdue_tasks_count: 3,
      upcoming_events_count: 0,
      deals_at_risk_count: 1,
      unread_messages_count: 0,
      pending_documents_count: 0,
      priority_items: [
        {
          id: 'priority-1',
          type: 'task',
          title: 'Task overdue',
          urgency: 'critical',
          description: 'Review overdue tasks',
          action_route: '/tasks',
        },
      ],
      generated_at: '2026-03-29T20:00:00Z',
    },
    loading: false,
    error: null,
    refresh: jest.fn(),
    preparePriorityAction: jest.fn(),
    prepareBulkActions: jest.fn(),
  }),
}));

const axeOptions = {
  rules: {
    region: { enabled: false },
  },
};

describe('SystemChrome', () => {
  beforeEach(() => {
    push.mockReset();
    mockPathname = '/command-center';
    mockTheme = 'chrome';
  });

  it('shows command-center status in the top bar and routes clicks to the related page', async () => {
    const user = userEvent.setup();
    render(<SystemChrome />);

    expect(screen.getByLabelText(/live status red/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /live status red/i }));

    expect(screen.getByText('3 tasks overdue')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /open assistant voice input/i }));

    expect(push).toHaveBeenCalledWith('/command-center');
  });

  it('shows the same live status bar on non-command-center pages', async () => {
    const user = userEvent.setup();
    mockPathname = '/dashboard';

    render(<SystemChrome />);

    await user.click(screen.getByRole('button', { name: /live status red/i }));

    await user.click(screen.getByRole('button', { name: /1 hot leads/i }));

    expect(push).toHaveBeenCalledWith('/leads');
  });

  it('routes back to the command center when the logo pill is clicked', async () => {
    const user = userEvent.setup();
    mockPathname = '/dashboard';

    render(<SystemChrome />);

    await user.click(screen.getAllByRole('button', { name: /^open assistant$/i })[0]);

    expect(push).toHaveBeenCalledWith('/command-center');
  });

  it('uses the chrome lockup when the chrome theme is active', () => {
    mockTheme = 'chrome';

    const { container } = render(<SystemChrome />);

    expect(screen.getByText('ziza')).toBeInTheDocument();
    expect(screen.getByText('REAL ESTATE AI')).toBeInTheDocument();
    expect(container.querySelector('img[src="/logo-mark-chrome.png"]')).not.toBeNull();
  });

  it('uses the wine lockup when the Intero theme is active', () => {
    mockTheme = 'intero';

    const { container } = render(<SystemChrome />);

    expect(screen.getByText('ziza')).toBeInTheDocument();
    expect(screen.getByText('REAL ESTATE AI')).toBeInTheDocument();
    expect(container.querySelector('img[src="/logo-mark-wine.png"]')).not.toBeNull();
  });

  it('uses the graphite lockup when the Graphite theme is active', () => {
    mockTheme = 'graphite';

    const { container } = render(<SystemChrome />);

    expect(screen.getByText('ziza')).toBeInTheDocument();
    expect(screen.getByText('REAL ESTATE AI')).toBeInTheDocument();
    expect(container.querySelector('img[src="/logo-mark-orange-amber.png"]')).not.toBeNull();
    expect(container.querySelector('.logoLockupGraphite')).not.toBeNull();
    expect(container.querySelector('.pillGraphite')).not.toBeNull();
  });

  it('uses the dark lockup when the Dark theme is active', () => {
    mockTheme = 'dark';

    const { container } = render(<SystemChrome />);

    expect(screen.getByText('ziza')).toBeInTheDocument();
    expect(screen.getByText('REAL ESTATE AI')).toBeInTheDocument();
    expect(container.querySelector('img[src="/logo-mark-orange-amber.png"]')).not.toBeNull();
    expect(container.querySelector('.logoLockupDark')).not.toBeNull();
    expect(container.querySelector('.pillDark')).not.toBeNull();
  });

  it('uses the slate lockup when the Slate theme is active', () => {
    mockTheme = 'slate';

    const { container } = render(<SystemChrome />);

    expect(screen.getByText('ziza')).toBeInTheDocument();
    expect(screen.getByText('REAL ESTATE AI')).toBeInTheDocument();
    expect(container.querySelector('img[src="/logo-mark-orange-amber.png"]')).not.toBeNull();
    expect(container.querySelector('.logoLockupSlate')).not.toBeNull();
    expect(container.querySelector('.pillSlate')).not.toBeNull();
  });

  it('uses the light lockup when the Black theme is active', () => {
    mockTheme = 'black';

    const { container } = render(<SystemChrome />);

    expect(screen.getByText('ziza')).toBeInTheDocument();
    expect(screen.getByText('REAL ESTATE AI')).toBeInTheDocument();
    expect(container.querySelector('img[src="/logo-mark.png"]')).not.toBeNull();
    expect(container.querySelector('.logoLockupLight')).not.toBeNull();
    expect(container.querySelector('.pillLight')).not.toBeNull();
  });

  it('has no obvious accessibility violations', async () => {
    const { container } = render(<SystemChrome />);

    expect(await axe(container, axeOptions)).toHaveNoViolations();
  });
});
