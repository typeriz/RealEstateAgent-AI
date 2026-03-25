import React, { createContext, useContext, useMemo } from 'react';
import type { CSSProperties } from 'react';
import { designTokens, generateCSSVariables } from './ThemeConfig';

type ThemeContextValue = typeof designTokens & {
  themeId: string;
};

type ThemeProviderProps = {
  children: React.ReactNode;
  theme?: Partial<typeof designTokens>;
  initialThemeId?: string;
};

const ThemeContext = createContext<ThemeContextValue>({
  ...designTokens,
  themeId: 'default',
});

export function ThemeProvider({
  children,
  theme,
  initialThemeId = 'default',
}: ThemeProviderProps) {
  const value = useMemo<ThemeContextValue>(() => {
    const mergedTheme = {
      ...designTokens,
      ...(theme || {}),
    };
    return {
      ...mergedTheme,
      themeId: initialThemeId,
    };
  }, [theme, initialThemeId]);

  return (
    <ThemeContext.Provider value={value}>
      <style>{generateCSSVariables(value)}</style>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const theme = useContext(ThemeContext);
  return theme;
}

export function useCSSVariables(): CSSProperties {
  const theme = useTheme();
  return {
    cursor: theme.cursor.default,
    WebkitFontSmoothing: 'antialiased',
    MozOsxFontSmoothing: 'grayscale',
    background: 'var(--color-bg-primary, var(--color-bg-primary))',
  };
}

export function useTextStyles() {
  const theme = useTheme();
  return {
    cursor: theme.cursor.pointer,
    selection: {
      backgroundColor: 'rgba(59, 130, 246, 0.3)',
    },
  };
}

export function useBodyStyles(): CSSProperties {
  const theme = useTheme();
  return {
    margin: 0,
    fontFamily: theme.typography.fontFamily.primary,
    color: 'var(--color-text-primary, var(--color-text-primary))',
    letterSpacing: 0.003,
    WebkitFontSmoothing: 'antialiased',
    MozOsxFontSmoothing: 'grayscale',
    cursor: theme.cursor.default,
    boxShadow: 'inset 0 1px 0 rgba(255, 255, 255, 0.7)',
    background: 'var(--color-bg-primary, var(--color-bg-primary))',
  };
}
