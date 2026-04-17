import '@testing-library/jest-dom';
import userEvent from '@testing-library/user-event';
import { render, screen } from '@testing-library/react';

import LoginPage from './page';

const replaceMock = jest.fn();
const loginMock = jest.fn();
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
  sendJson: (...args: unknown[]) => sendJsonMock(...args),
}));

describe('LoginPage', () => {
  beforeEach(() => {
    replaceMock.mockReset();
    loginMock.mockReset();
    sendJsonMock.mockReset();
  });

  it('uses single-user workspace copy', () => {
    render(<LoginPage />);

    expect(screen.getByRole('heading', { name: 'Sign in to your workspace' })).toBeInTheDocument();
    expect(screen.getByText('Secure access to your personal real estate operator workspace.')).toBeInTheDocument();
    expect(screen.queryByText(/team workspace/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/broker and agent access/i)).not.toBeInTheDocument();
  });

  it('does not prefill demo credentials', () => {
    render(<LoginPage />);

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
        username: 'riz',
        email: 'riz@northstarrealty.ai',
        role: 'admin',
        is_active: true,
      },
    });

    render(<LoginPage />);

    await user.type(screen.getByLabelText('Email'), 'riz@northstarrealty.ai');
    await user.type(screen.getByLabelText('Password'), 'Password123!{Enter}');

    expect(sendJsonMock).toHaveBeenCalledWith('/auth/login', {
      email: 'riz@northstarrealty.ai',
      password: 'Password123!',
    });
    expect(loginMock).toHaveBeenCalledWith(
      'test-token',
      expect.objectContaining({ email: 'riz@northstarrealty.ai' }),
    );
    expect(replaceMock).toHaveBeenCalledWith('/dashboard');
  });
});
