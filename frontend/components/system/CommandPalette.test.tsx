import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import { axe } from 'jest-axe';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';

import CommandPalette from './CommandPalette';

const push = jest.fn();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push }),
}));

jest.mock('@/lib/assistantWorkflow', () => ({
  dispatchAssistantWorkflow: jest.fn(),
}));

jest.mock('./systemMemory', () => ({
  recordRecentAction: jest.fn(),
}));

const item = { label: 'Dashboard', description: 'Go to dashboard', route: '/dashboard' };
const axeOptions = {
  rules: {
    region: { enabled: false },
  },
};

function CommandPaletteHarness() {
  const [open, setOpen] = useState(false);

  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Launcher
      </button>
      <CommandPalette
        open={open}
        onClose={() => setOpen(false)}
        routes={[item]}
        recent={[]}
        pinned={[]}
        quickActions={[]}
      />
    </>
  );
}

describe('CommandPalette', () => {
  it('renders as a dialog, focuses the search input, and restores focus on close', async () => {
    const user = userEvent.setup();
    render(<CommandPaletteHarness />);
    const launcher = screen.getByRole('button', { name: 'Launcher' });
    launcher.focus();
    await user.click(launcher);

    expect(screen.getByRole('dialog', { name: 'Jump, create, and resume work' })).toBeInTheDocument();
    await waitFor(() =>
      expect(
        screen.getByPlaceholderText('Search routes, flows, pinned records, or recent actions'),
      ).toHaveFocus(),
    );

    await user.click(screen.getByRole('button', { name: 'Close search' }));
    expect(screen.getByRole('button', { name: 'Launcher' })).toHaveFocus();
  });

  it('has no obvious accessibility violations when open', async () => {
    const { container } = render(
      <CommandPalette
        open
        onClose={jest.fn()}
        routes={[item]}
        recent={[]}
        pinned={[]}
        quickActions={[]}
      />,
    );

    expect(await axe(container, axeOptions)).toHaveNoViolations();
  });
});
