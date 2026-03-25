import { CSSProperties } from 'react';

// Design tokens extracted from layout.tsx
export const designTokens = {
  // Colors - extracted from layout.tsx background gradient
  colors: {
    background: {
      primary: '#f8fafc',   // light slate gradient start
      secondary: '#eef2ff', // light indigo gradient end
    },
    text: {
      primary: '#1e293b',   // dark slate - extracted from layout.tsx
      secondary: '#64748b', // slate - extracted from nav.tsx
      muted: '#94a3b8',
    },
    surface: {
      base: '#ffffff',
      elevated: 'rgba(255, 255, 255, 0.75)', // extracted from nav.tsx
    },
    border: {
      default: 'rgba(236, 238, 241, 0.3)', // extracted from nav.tsx
      focus: 'rgba(59, 130, 246, 0.5)',
    },
  },

  // Typography
  typography: {
    fontFamily: {
      primary: '"Inter", -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Roboto, sans-serif', // extracted from layout.tsx
      mono: '"JetBrains Mono", "Fira Code", monospace',
    },
    fontWeight: {
      regular: 400,
      medium: 500,
      semibold: 600,
      bold: 700,
    },
  },

  // Spacing scale
  spacing: {
    xs: 4,   // 0.25rem
    sm: 8,   // 0.5rem
    md: 16,  // 1rem
    lg: 24,  // 1.5rem
    xl: 32,  // 2rem
    xxl: 48, // 3rem
  },

  // Border radius
  borderRadius: {
    none: 0,
    sm: 4,
    md: 8,   // extracted from nav.tsx
    lg: 12,  // extracted from nav.tsx
    xl: 16,
    full: 9999,
  },

  // Shadows
  shadows: {
    none: 'none',
    sm: '0 1px 2px rgba(0, 0, 0, 0.05)',
    md: '0 4px 6px rgba(0, 0, 0, 0.07)',  // extracted from nav.tsx
    lg: '0 10px 15px rgba(0, 0, 0, 0.1)',
    xl: '0 20px 25px rgba(0, 0, 0, 0.15)',
  },

  // Transitions
  transition: {
    base: 'all 0.2s ease',      // extracted from nav.tsx
    faster: 'all 0.1s ease-in',
    slow: 'all 0.3s ease-out',
  },

  // Backdrop filters
  backdrop: {
    blur: 'blur(24px) saturate(140%)', // extracted from nav.tsx
    blurLow: 'blur(8px)',
  },

  // Cursor
  cursor: {
    default: 'default',
    pointer: 'pointer',
    notAllowed: 'not-allowed',
  },
};

// Default theme (can be extended)
export const defaultTheme = {
  ...designTokens,
  themeId: 'default',
};

// Generate CSS custom properties
export function generateCSSVariables(theme: typeof designTokens = designTokens): string {
  return `
    :root {
      /* Colors */
      --color-bg-primary: ${theme.colors.background.primary};
      --color-bg-secondary: ${theme.colors.background.secondary};
      --color-text-primary: ${theme.colors.text.primary};
      --color-text-secondary: ${theme.colors.text.secondary};
      --color-text-muted: ${theme.colors.text.muted};
      --color-surface-base: ${theme.colors.surface.base};
      --color-surface-elevated: ${theme.colors.surface.elevated};
      --color-border-default: ${theme.colors.border.default};
      --color-border-focus: ${theme.colors.border.focus};

      /* Typography */
      --font-family-primary: ${theme.typography.fontFamily.primary};
      --font-family-mono: ${theme.typography.fontFamily.mono};
      --font-weight-regular: ${theme.typography.fontWeight.regular};
      --font-weight-medium: ${theme.typography.fontWeight.medium};
      --font-weight-semibold: ${theme.typography.fontWeight.semibold};
      --font-weight-bold: ${theme.typography.fontWeight.bold};

      /* Spacing */
      --space-xs: ${theme.spacing.xs}px;
      --space-sm: ${theme.spacing.sm}px;
      --space-md: ${theme.spacing.md}px;
      --space-lg: ${theme.spacing.lg}px;
      --space-xl: ${theme.spacing.xl}px;
      --space-xxl: ${theme.spacing.xxl}px;

      /* Border Radius */
      --radius-none: ${theme.borderRadius.none}px;
      --radius-sm: ${theme.borderRadius.sm}px;
      --radius-md: ${theme.borderRadius.md}px;
      --radius-lg: ${theme.borderRadius.lg}px;
      --radius-xl: ${theme.borderRadius.xl}px;
      --radius-full: ${theme.borderRadius.full}px;

      /* Shadows */
      --shadow-none: ${theme.shadows.none};
      --shadow-sm: ${theme.shadows.sm};
      --shadow-md: ${theme.shadows.md};
      --shadow-lg: ${theme.shadows.lg};
      --shadow-xl: ${theme.shadows.xl};

      /* Transitions */
      --transition-base: ${theme.transition.base};
      --transition-faster: ${theme.transition.faster};
      --transition-slow: ${theme.transition.slow};

      /* Backdrop */
      --backdrop-blur: ${theme.backdrop.blur};
      --backdrop-blur-low: ${theme.backdrop.blurLow};
    }
  `;
}