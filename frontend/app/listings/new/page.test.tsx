import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import { axe } from 'jest-axe';
import userEvent from '@testing-library/user-event';
import type { PropsWithChildren } from 'react';

import NewListingPage from './page';

const push = jest.fn();
const notifyError = jest.fn();
const notifySuccess = jest.fn();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push }),
}));

jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ children, href, ...props }: PropsWithChildren<{ href: string }>) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

jest.mock('@/hooks/useToastStack', () => ({
  useToastStack: () => ({
    toasts: [],
    dismissToast: jest.fn(),
    notifyError,
    notifySuccess,
  }),
}));

jest.mock('@/components/ui/ToastStack', () => function ToastStack() {
  return null;
});

jest.mock('@/components/walkthrough/WalkthroughCreatorPanel', () => function WalkthroughCreatorPanel() {
  return <section aria-label="Walkthrough Creator" />;
});

jest.mock('@/lib/api', () => ({
  fetchJson: jest.fn(),
  sendJson: jest.fn(),
}));

const axeOptions = {
  rules: {
    region: { enabled: false },
  },
};

describe('NewListingPage', () => {
  afterEach(() => {
    push.mockReset();
    notifyError.mockReset();
    notifySuccess.mockReset();
    jest.restoreAllMocks();
  });

  it('uses a keyboard-focusable upload button to open the photo picker', async () => {
    const clickSpy = jest.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {});
    const user = userEvent.setup();

    render(<NewListingPage />);

    const uploadButton = screen.getByRole('button', { name: /click to upload property highlights/i });
    uploadButton.focus();
    await user.keyboard('{Enter}');

    expect(clickSpy).toHaveBeenCalled();
  });

  it('has no obvious accessibility violations', async () => {
    const { container } = render(<NewListingPage />);

    expect(await axe(container, axeOptions)).toHaveNoViolations();
  });
});
