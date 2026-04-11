import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import { axe } from 'jest-axe';

import CameraCaptureModal from './CameraCaptureModal';

const axeOptions = {
  rules: {
    region: { enabled: false },
  },
};

describe('CameraCaptureModal', () => {
  beforeEach(() => {
    Object.defineProperty(global.navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: jest.fn().mockResolvedValue({
          getTracks: () => [],
        }),
      },
    });
  });

  it('announces dialog semantics and focuses the cancel button when opened', async () => {
    render(<CameraCaptureModal open onClose={jest.fn()} onCapture={jest.fn()} />);

    expect(screen.getByRole('dialog', { name: 'Add a listing photo, packet snapshot, or field note' })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus());
  });

  it('has no obvious accessibility violations when open', async () => {
    const { container } = render(<CameraCaptureModal open onClose={jest.fn()} onCapture={jest.fn()} />);

    expect(await axe(container, axeOptions)).toHaveNoViolations();
  });
});
