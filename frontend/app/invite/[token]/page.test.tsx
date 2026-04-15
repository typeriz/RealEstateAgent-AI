import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';

import InvitePage from './page';

const replaceMock = jest.fn();
const loginMock = jest.fn();
const fetchJsonMock = jest.fn();
const sendJsonMock = jest.fn();

jest.mock('next/navigation', () => ({
  useParams: () => ({
    token: 'invite-token',
  }),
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

describe('InvitePage', () => {
  beforeEach(() => {
    replaceMock.mockReset();
    loginMock.mockReset();
    fetchJsonMock.mockReset();
    sendJsonMock.mockReset();
  });

  it('shows the single-user-mode unavailable state without loading invite data', () => {
    render(<InvitePage />);

    expect(screen.getByText('Invites unavailable')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Single-user mode' })).toBeInTheDocument();
    expect(fetchJsonMock).not.toHaveBeenCalled();
    expect(sendJsonMock).not.toHaveBeenCalled();
  });
});
