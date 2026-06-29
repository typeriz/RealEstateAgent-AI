import '@testing-library/jest-dom';
import { act, render, screen, waitFor } from '@testing-library/react';

import AuthShell from './AuthShell';
import { AuthProvider } from './AuthProvider';

const replaceMock = jest.fn();
let pathname = '/dashboard';

jest.mock('next/navigation', () => ({
  usePathname: () => pathname,
  useRouter: () => ({
    replace: replaceMock,
  }),
}));

jest.mock('@/app/layout.module.css', () => ({ frame: 'frame' }));
jest.mock('../Navigation', () => () => <nav>Navigation</nav>);
jest.mock('../assistant/AssistantShell', () => () => <div>AssistantShell</div>);
jest.mock('../SystemChrome', () => () => <div>SystemChrome</div>);
jest.mock('../system/WorkflowOverlay', () => () => <div>WorkflowOverlay</div>);

describe('AuthShell', () => {
  beforeEach(() => {
    jest.useFakeTimers();
    replaceMock.mockReset();
    pathname = '/dashboard';
    window.localStorage.clear();
  });

  afterEach(() => {
    jest.useRealTimers();
    jest.restoreAllMocks();
  });

  it('recovers from a hanging auth bootstrap instead of getting stuck on loading session', async () => {
    window.localStorage.setItem('reauth-token', 'stale-token');
    window.localStorage.setItem('reauth-user', JSON.stringify({
      id: 7,
      username: 'demo-owner',
      full_name: 'Demo Owner',
      email: 'demo.owner@example.test',
      team_id: 1,
      team_name: 'Demo Realty',
      role: 'admin',
      is_active: true,
    }));
    const fetchMock = jest.fn((_input: RequestInfo | URL, init?: RequestInit) => new Promise((_, reject) => {
      init?.signal?.addEventListener('abort', () => {
        reject(new DOMException('Aborted', 'AbortError'));
      });
    }));
    Object.defineProperty(global, 'fetch', {
      writable: true,
      value: fetchMock,
    });

    render(
      <AuthProvider>
        <AuthShell>
          <div>App</div>
        </AuthShell>
      </AuthProvider>,
    );

    expect(screen.getByText('Loading session…')).toBeInTheDocument();

    await act(async () => {
      jest.advanceTimersByTime(8000);
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByText('App')).toBeInTheDocument();
    });

    expect(window.localStorage.getItem('reauth-token')).toBe('stale-token');
    expect(window.localStorage.getItem('reauth-user')).toContain('demo.owner@example.test');
    expect(replaceMock).not.toHaveBeenCalledWith('/login');
  });

  it('clears the cached session when auth bootstrap returns 401', async () => {
    window.localStorage.setItem('reauth-token', 'expired-token');
    window.localStorage.setItem('reauth-user', JSON.stringify({
      id: 7,
      username: 'demo-owner',
      full_name: 'Demo Owner',
      email: 'demo.owner@example.test',
      team_id: 1,
      team_name: 'Demo Realty',
      role: 'admin',
      is_active: true,
    }));
    Object.defineProperty(global, 'fetch', {
      writable: true,
      value: jest.fn().mockResolvedValue({
        ok: false,
        status: 401,
        text: async () => JSON.stringify({ detail: 'Unauthorized' }),
      }),
    });

    render(
      <AuthProvider>
        <AuthShell>
          <div>App</div>
        </AuthShell>
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('Redirecting to login…')).toBeInTheDocument();
    });

    expect(window.localStorage.getItem('reauth-token')).toBeNull();
    expect(window.localStorage.getItem('reauth-user')).toBeNull();
    expect(replaceMock).toHaveBeenCalledWith('/login');
  });

  it('keeps invite routes public when no session is present', async () => {
    pathname = '/invite/test-token';
    Object.defineProperty(global, 'fetch', {
      writable: true,
      value: jest.fn(),
    });

    render(
      <AuthProvider>
        <AuthShell>
          <div>Invite</div>
        </AuthShell>
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('Invite')).toBeInTheDocument();
    });

    expect(replaceMock).not.toHaveBeenCalledWith('/login');
  });
});
