import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';

import LoginPage from './page';

const replaceMock = jest.fn();
const loginMock = jest.fn();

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

describe('LoginPage', () => {
  beforeEach(() => {
    replaceMock.mockReset();
    loginMock.mockReset();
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
});
