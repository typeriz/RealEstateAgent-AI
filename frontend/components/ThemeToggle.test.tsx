import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import ThemeToggle from './ThemeToggle';
import { ThemeProvider } from './ThemeProvider';

describe('ThemeToggle', () => {
  beforeEach(() => {
    window.localStorage.clear();
    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: jest.fn().mockImplementation(() => ({
        matches: false,
        media: '(prefers-color-scheme: light)',
        onchange: null,
        addListener: jest.fn(),
        removeListener: jest.fn(),
        addEventListener: jest.fn(),
        removeEventListener: jest.fn(),
        dispatchEvent: jest.fn(),
      })),
    });
  });

  it('defaults to Black Chrome and lets the user switch modes', async () => {
    const user = userEvent.setup();

    render(
      <ThemeProvider>
        <ThemeToggle />
      </ThemeProvider>,
    );

    await waitFor(() => {
      expect(document.documentElement.dataset.theme).toBe('chrome');
    });

    await user.click(screen.getByRole('button', { name: /light/i }));
    expect(document.documentElement.dataset.theme).toBe('light');

    await user.click(screen.getByRole('button', { name: /^black$/i }));
    expect(document.documentElement.dataset.theme).toBe('black');

    await user.click(screen.getByRole('button', { name: /dark/i }));
    expect(document.documentElement.dataset.theme).toBe('dark');

    await user.click(screen.getByRole('button', { name: /graphite/i }));
    expect(document.documentElement.dataset.theme).toBe('graphite');

    await user.click(screen.getByRole('button', { name: /slate/i }));
    expect(document.documentElement.dataset.theme).toBe('slate');

    await user.click(screen.getByRole('button', { name: /wine/i }));
    expect(document.documentElement.dataset.theme).toBe('intero');

    await user.click(screen.getByRole('button', { name: /chrome/i }));
    expect(document.documentElement.dataset.theme).toBe('chrome');
  });

  it('accepts graphite from localStorage during bootstrap', async () => {
    window.localStorage.setItem('realestateagent-theme', 'graphite');

    render(
      <ThemeProvider>
        <ThemeToggle />
      </ThemeProvider>,
    );

    await waitFor(() => {
      expect(document.documentElement.dataset.theme).toBe('graphite');
    });
  });

  it('accepts dark from localStorage during bootstrap', async () => {
    window.localStorage.setItem('realestateagent-theme', 'dark');

    render(
      <ThemeProvider>
        <ThemeToggle />
      </ThemeProvider>,
    );

    await waitFor(() => {
      expect(document.documentElement.dataset.theme).toBe('dark');
    });
  });

  it('accepts slate from localStorage during bootstrap', async () => {
    window.localStorage.setItem('realestateagent-theme', 'slate');

    render(
      <ThemeProvider>
        <ThemeToggle />
      </ThemeProvider>,
    );

    await waitFor(() => {
      expect(document.documentElement.dataset.theme).toBe('slate');
    });
  });

  it('accepts black from localStorage during bootstrap', async () => {
    window.localStorage.setItem('realestateagent-theme', 'black');

    render(
      <ThemeProvider>
        <ThemeToggle />
      </ThemeProvider>,
    );

    await waitFor(() => {
      expect(document.documentElement.dataset.theme).toBe('black');
    });
  });

  it('renders the compact dropdown and switches theme from the menu', async () => {
    const user = userEvent.setup();

    render(
      <ThemeProvider>
        <ThemeToggle compact />
      </ThemeProvider>,
    );

    await waitFor(() => {
      expect(document.documentElement.dataset.theme).toBe('chrome');
    });

    await user.click(screen.getByRole('button', { name: /theme menu, current theme chrome/i }));
    await user.click(screen.getByRole('menuitemradio', { name: /^black$/i }));

    expect(document.documentElement.dataset.theme).toBe('black');
  });
});
