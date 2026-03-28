import '@testing-library/jest-dom';
import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import ToastStack from '@/components/ui/ToastStack';

import { useToastStack } from './useToastStack';

function ToastHarness() {
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack(1000);

  return (
    <div>
      <button type="button" onClick={() => notifySuccess('Saved workspace view.')}>
        Add success
      </button>
      <button type="button" onClick={() => notifyError('Unable to refresh watch.')}>
        Add error
      </button>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}

describe('useToastStack', () => {
  beforeEach(() => {
    jest.useFakeTimers();
  });

  afterEach(() => {
    jest.clearAllTimers();
    jest.useRealTimers();
  });

  it('renders success and error toasts and auto-dismisses them after the timeout', async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    render(<ToastHarness />);

    await user.click(screen.getByRole('button', { name: 'Add success' }));
    await user.click(screen.getByRole('button', { name: 'Add error' }));

    expect(screen.getByText('Saved workspace view.')).toBeInTheDocument();
    expect(screen.getByText('Unable to refresh watch.')).toBeInTheDocument();
    expect(screen.getByText('Saved')).toBeInTheDocument();
    expect(screen.getByText('Action failed')).toBeInTheDocument();

    act(() => {
      jest.advanceTimersByTime(1000);
    });

    expect(screen.queryByText('Saved workspace view.')).not.toBeInTheDocument();
    expect(screen.queryByText('Unable to refresh watch.')).not.toBeInTheDocument();
  });

  it('allows manual dismissal before the timeout', async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    render(<ToastHarness />);

    await user.click(screen.getByRole('button', { name: 'Add success' }));
    expect(screen.getByText('Saved workspace view.')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Dismiss notification' }));

    expect(screen.queryByText('Saved workspace view.')).not.toBeInTheDocument();
  });
});
