import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';

import Navigation from './Navigation';

let mockPathname = '/dashboard';
let mockAgentMode = true;

jest.mock('next/navigation', () => ({
  usePathname: () => mockPathname,
}));

jest.mock('@/lib/productMode', () => ({
  isAgentMode: () => mockAgentMode,
}));

describe('Navigation', () => {
  beforeEach(() => {
    mockPathname = '/dashboard';
    mockAgentMode = true;
  });

  it('hides automation from the primary navigation in agent mode', () => {
    render(<Navigation />);

    expect(screen.queryByRole('link', { name: 'Rules' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Team' })).not.toBeInTheDocument();
  });

  it('keeps automation available outside agent mode', () => {
    mockAgentMode = false;

    render(<Navigation />);

    expect(screen.getByRole('link', { name: 'Rules' })).toHaveAttribute('href', '/automation');
  });

  it('shows the transactions dashboard entry in navigation', () => {
    render(<Navigation />);

    expect(screen.getByRole('link', { name: 'Transactions' })).toHaveAttribute('href', '/transactions');
  });
});
