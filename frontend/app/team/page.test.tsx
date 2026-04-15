import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';

import TeamPage from './page';

jest.mock('@/lib/productMode', () => ({
  isAgentMode: () => true,
  isSingleUserMode: () => true,
}));

describe('TeamPage', () => {
  it('renders a single-user unavailable state instead of broker-mode messaging', async () => {
    render(<TeamPage />);

    expect(await screen.findByRole('heading', { name: 'Team workspace unavailable' })).toBeInTheDocument();
    expect(screen.getByText(/single-user mode/i)).toBeInTheDocument();
    expect(screen.queryByText('Multi-agent lead routing and ownership')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to Today' })).toHaveAttribute('href', '/dashboard');
  });
});
