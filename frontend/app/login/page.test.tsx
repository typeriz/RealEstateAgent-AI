import '@testing-library/jest-dom';
import userEvent from '@testing-library/user-event';
import { render, screen, waitFor } from '@testing-library/react';

import LoginPage from './page';

const replaceMock = jest.fn();
const loginMock = jest.fn();
const fetchJsonMock = jest.fn();
const sendJsonMock = jest.fn();

jest.mock('next/navigation', () => ({
  useRouter: () => ({
    replace: replaceMock,
  }),
}));

jest.mock('@/components/auth/AuthProvider', () => ({
  useAuth: () => ({
    login: loginMock,
  }),
}));

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJsonMock(...args),
  sendJson: (...args: unknown[]) => sendJsonMock(...args),
}));

async function waitForSignInReady() {
  await waitFor(() => expect(screen.getByRole('button', { name: 'Sign In' })).toBeEnabled());
}

describe('LoginPage', () => {
  beforeEach(() => {
    replaceMock.mockReset();
    loginMock.mockReset();
    fetchJsonMock.mockReset();
    sendJsonMock.mockReset();
    fetchJsonMock.mockResolvedValue({ needs_setup: false });
  });

  it('uses single-user workspace copy', async () => {
    render(<LoginPage />);
    await waitForSignInReady();

    expect(screen.getByRole('heading', { name: 'Sign in to your workspace' })).toBeInTheDocument();
    expect(screen.getByText('Secure access to your personal real estate operator workspace.')).toBeInTheDocument();
    expect(screen.queryByText(/team workspace/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/broker and agent access/i)).not.toBeInTheDocument();
  });

  it('does not prefill demo credentials', async () => {
    render(<LoginPage />);
    await waitForSignInReady();

    expect(screen.getByLabelText('Email')).toHaveValue('');
    expect(screen.getByLabelText('Password')).toHaveValue('');
  });

  it('submits from the keyboard so enter works as a first action', async () => {
    const user = userEvent.setup();
    sendJsonMock.mockResolvedValue({
      access_token: 'test-token',
      token_type: 'bearer',
      user: {
        id: 1,
        username: 'demo_agent',
        email: 'demo.owner@example.test',
        role: 'admin',
        is_active: true,
      },
    });

    render(<LoginPage />);

    await waitForSignInReady();
    await user.type(screen.getByLabelText('Email'), 'demo.owner@example.test');
    await user.type(screen.getByLabelText('Password'), 'OpenSourceDemoPass!42{Enter}');

    expect(sendJsonMock).toHaveBeenCalledWith('/auth/login', {
      email: 'demo.owner@example.test',
      password: 'OpenSourceDemoPass!42',
    });
    expect(loginMock).toHaveBeenCalledWith(
      'test-token',
      expect.objectContaining({ email: 'demo.owner@example.test' }),
    );
    expect(replaceMock).toHaveBeenCalledWith('/dashboard');
  });

  it('creates the first owner account when setup is required', async () => {
    const user = userEvent.setup();
    fetchJsonMock.mockResolvedValue({ needs_setup: true });
    sendJsonMock.mockResolvedValue({
      access_token: 'owner-token',
      token_type: 'bearer',
      user: {
        id: 1,
        username: 'local_owner',
        email: 'owner@example.com',
        role: 'admin',
        is_active: true,
      },
    });

    render(<LoginPage />);

    expect(await screen.findByRole('heading', { name: 'Create your owner account' })).toBeInTheDocument();
    await user.type(screen.getByLabelText('Full name'), 'Local Owner');
    await user.type(screen.getByLabelText('Workspace name'), 'Local Workspace');
    await user.type(screen.getByLabelText('Email'), 'owner@example.com');
    await user.type(screen.getByLabelText('Password'), 'LocalOwnerPass!42{Enter}');

    expect(sendJsonMock).toHaveBeenCalledWith('/auth/setup/owner', {
      username: 'owner',
      full_name: 'Local Owner',
      email: 'owner@example.com',
      password: 'LocalOwnerPass!42',
      team_name: 'Local Workspace',
    });
    expect(loginMock).toHaveBeenCalledWith(
      'owner-token',
      expect.objectContaining({ email: 'owner@example.com' }),
    );
    expect(replaceMock).toHaveBeenCalledWith('/dashboard');
  });
});
