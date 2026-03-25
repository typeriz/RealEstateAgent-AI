import { useMemo } from 'react';
import type { CSSProperties } from 'react';
import { useTheme } from './ThemeContext';

type ExtendedStyle = CSSProperties & Record<string, unknown>;

export function useThemeStyles() {
  const theme = useTheme();

  return useMemo<CSSProperties>(() => ({
    cursor: theme.cursor.default,
    WebkitFontSmoothing: 'antialiased',
    MozOsxFontSmoothing: 'grayscale',
    background: 'var(--color-bg-primary)',
    letterSpacing: 0.003,
  }), [theme.cursor.default]);
}

export function useContainerStyles(containerProps: ExtendedStyle = {}) {
  return useMemo<CSSProperties>(() => {
    const { maxWidth, margin, padding } = containerProps;

    if (maxWidth !== undefined) {
      return {
        ...containerProps,
        maxWidth,
        margin: margin ?? '0 auto',
        padding: padding ?? '24px',
      };
    }

    return {
      maxWidth: 1440,
      margin: '0 auto',
      padding: '24px',
      ...containerProps,
    };
  }, [containerProps]);
}

export function useLinkStyles(active = false, baseProps: ExtendedStyle = {}) {
  const theme = useTheme();

  return useMemo<CSSProperties>(() => ({
    textDecoration: (baseProps.textDecoration as CSSProperties['textDecoration']) ?? 'none',
    padding: baseProps.padding ?? '12px 16px',
    borderRadius: baseProps.borderRadius ?? '12px',
    transition: (baseProps.transition as CSSProperties['transition']) ?? theme.transition.base,
    fontSize: (baseProps.fontSize as CSSProperties['fontSize']) ?? 15,
    color: active ? 'var(--color-text-primary)' : 'var(--color-text-secondary)',
    fontWeight: active ? theme.typography.fontWeight.semibold : theme.typography.fontWeight.medium,
    ...baseProps,
  }), [active, baseProps, theme.transition.base, theme.typography.fontWeight.medium, theme.typography.fontWeight.semibold]);
}

export function useButtonStyles(
  variant: 'primary' | 'secondary' | 'ghost' = 'primary',
  props: ExtendedStyle = {},
) {
  const theme = useTheme();

  return useMemo<CSSProperties>(() => {
    const variants: Record<'primary' | 'secondary' | 'ghost', CSSProperties> = {
      primary: {
        backgroundColor: 'var(--color-text-primary)',
        color: 'var(--color-bg-primary)',
      },
      secondary: {
        backgroundColor: 'var(--color-bg-secondary)',
        color: 'var(--color-text-primary)',
      },
      ghost: {
        backgroundColor: 'transparent',
        color: 'var(--color-text-primary)',
      },
    };

    return {
      padding: props.padding ?? '12px 24px',
      fontWeight: (props.fontWeight as CSSProperties['fontWeight']) ?? theme.typography.fontWeight.medium,
      borderRadius: props.borderRadius ?? '12px',
      cursor: (props.cursor as CSSProperties['cursor']) ?? theme.cursor.pointer,
      transition: theme.transition.base,
      border: 'none',
      ...variants[variant],
      ...props,
    };
  }, [props, theme.cursor.pointer, theme.transition.base, theme.typography.fontWeight.medium, variant]);
}

export function useInputStyles() {
  const theme = useTheme();

  return useMemo<CSSProperties>(() => ({
    padding: '12px 16px',
    borderRadius: 'var(--radius-md)',
    border: '1px solid var(--color-border-default)',
    fontSize: 15,
    fontWeight: theme.typography.fontWeight.regular,
    transition: theme.transition.base,
  }), [theme.transition.base, theme.typography.fontWeight.regular]);
}

export function useCardStyles(props: ExtendedStyle = {}) {
  return useMemo<CSSProperties>(() => ({
    padding: props.padding ?? '24px',
    border: (props.border as CSSProperties['border']) ?? '1px solid var(--color-border-default)',
    borderRadius: props.borderRadius ?? 'var(--radius-lg)',
    background: (props.background as CSSProperties['background']) ?? 'var(--color-surface-base)',
    boxShadow: (props.boxShadow as CSSProperties['boxShadow']) ?? 'var(--shadow-sm)',
    ...props,
  }), [props]);
}
