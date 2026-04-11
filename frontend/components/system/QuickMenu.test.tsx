import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import { axe } from 'jest-axe';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';

import QuickMenu from './QuickMenu';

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

const axeOptions = {
  rules: {
    region: { enabled: false },
  },
};

function QuickMenuHarness() {
  const [open, setOpen] = useState(false);

  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Launcher
      </button>
      <QuickMenu
        open={open}
        onClose={() => setOpen(false)}
        title="Pinned Records"
        items={[{ label: 'Dashboard', description: 'Go to dashboard', route: '/dashboard' }]}
      />
    </>
  );
}

describe('QuickMenu', () => {
  it('exposes dialog semantics and restores focus when closed', async () => {
    const user = userEvent.setup();
    render(<QuickMenuHarness />);
    const launcher = screen.getByRole('button', { name: 'Launcher' });
    launcher.focus();
    await user.click(launcher);

    const dialog = screen.getByRole('dialog', { name: 'Choose a destination' });
    await waitFor(() => expect(dialog).toHaveFocus());

    await user.click(screen.getByRole('button', { name: 'Close Pinned Records' }));
    expect(screen.getByRole('button', { name: 'Launcher' })).toHaveFocus();
  });

  it('has no obvious accessibility violations when open', async () => {
    const { container } = render(
      <QuickMenu
        open
        onClose={jest.fn()}
        title="Pinned Records"
        items={[{ label: 'Dashboard', description: 'Go to dashboard', route: '/dashboard' }]}
      />,
    );

    expect(await axe(container, axeOptions)).toHaveNoViolations();
  });
});
