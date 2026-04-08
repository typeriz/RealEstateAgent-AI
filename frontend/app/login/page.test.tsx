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

  it('does not prefill demo credentials', () => {
    render(<LoginPage />);

    expect(screen.getByLabelText('Email')).toHaveValue('');
    expect(screen.getByLabelText('Password')).toHaveValue('');
  });
});
