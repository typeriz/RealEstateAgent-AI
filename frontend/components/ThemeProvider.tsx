'use client';

import { createContext, useContext, useEffect, useMemo, useState } from 'react';

export type ThemeMode = 'dark' | 'graphite' | 'slate' | 'chrome' | 'intero' | 'light' | 'black';

type ThemeContextValue = {
  theme: ThemeMode;
  setTheme: (theme: ThemeMode) => void;
  toggleTheme: () => void;
};

const STORAGE_KEY = 'realestateagent-theme';
const THEME_MODES: ThemeMode[] = ['dark', 'graphite', 'slate', 'chrome', 'intero', 'light', 'black'];

function isThemeMode(value: string | null): value is ThemeMode {
  return THEME_MODES.includes(value as ThemeMode);
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: 'chrome',
  setTheme: () => undefined,
  toggleTheme: () => undefined,
});

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setThemeState] = useState<ThemeMode>('chrome');
  const [bootstrapped, setBootstrapped] = useState(false);

  useEffect(() => {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    const initialTheme: ThemeMode =
      isThemeMode(stored)
        ? stored
        : window.matchMedia('(prefers-color-scheme: light)').matches
          ? 'light'
          : 'chrome';
    setThemeState(initialTheme);
    setBootstrapped(true);
  }, []);

  useEffect(() => {
    if (!bootstrapped) return;
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme === 'light' || theme === 'black' ? 'light' : 'dark';
    window.localStorage.setItem(STORAGE_KEY, theme);
  }, [bootstrapped, theme]);

  const value = useMemo<ThemeContextValue>(
    () => ({
      theme,
      setTheme: setThemeState,
      toggleTheme: () => setThemeState((current) => {
        if (current === 'chrome') return 'intero';
        if (current === 'intero') return 'dark';
        if (current === 'dark') return 'graphite';
        if (current === 'graphite') return 'slate';
        if (current === 'slate') return 'light';
        if (current === 'light') return 'black';
        return 'chrome';
      }),
    }),
    [theme],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useThemeMode() {
  return useContext(ThemeContext);
}
