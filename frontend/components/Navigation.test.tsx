import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';

import Navigation from './Navigation';

let mockPathname = '/dashboard';
let mockAgentMode = true;
let mockSingleUserMode = true;

jest.mock('next/navigation', () => ({
  usePathname: () => mockPathname,
}));

jest.mock('@/lib/productMode', () => ({
  isAgentMode: () => mockAgentMode,
  isSingleUserMode: () => mockSingleUserMode,
}));

describe('Navigation', () => {
  beforeEach(() => {
    mockPathname = '/dashboard';
    mockAgentMode = true;
    mockSingleUserMode = true;
  });

  it('hides brokerage surfaces in single-user mode even if broker mode is enabled', () => {
    mockAgentMode = false;
    mockSingleUserMode = true;

    render(<Navigation />);

    expect(screen.queryByRole('link', { name: 'Rules' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Team' })).not.toBeInTheDocument();
  });

  it('hides automation from the primary navigation in agent mode', () => {
    render(<Navigation />);

    expect(screen.queryByRole('link', { name: 'Rules' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Team' })).not.toBeInTheDocument();
  });

  it('keeps automation available outside agent mode', () => {
    mockAgentMode = false;
    mockSingleUserMode = false;

    render(<Navigation />);

    expect(screen.getByRole('link', { name: 'Rules' })).toHaveAttribute('href', '/automation');
  });

  it('shows the transactions dashboard entry in navigation', () => {
    render(<Navigation />);

    expect(screen.getByRole('link', { name: 'Transactions' })).toHaveAttribute('href', '/transactions');
  });
});
