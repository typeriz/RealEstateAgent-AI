import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';

import TeamPage from './page';

describe('TeamPage', () => {
  it('renders a broker-mode coming-soon placeholder in agent mode', async () => {
    render(<TeamPage />);

    expect(await screen.findByText('Broker and team features are on the way')).toBeInTheDocument();
    expect(screen.getByText(/Right now the product is focused on agent mode/i)).toBeInTheDocument();
    expect(screen.getByText('Multi-agent lead routing and ownership')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to Today' })).toHaveAttribute('href', '/dashboard');
  });
});
