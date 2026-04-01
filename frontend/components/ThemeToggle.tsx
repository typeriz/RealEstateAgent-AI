'use client';

import { useThemeMode, type ThemeMode } from './ThemeProvider';
import styles from './ThemeToggle.module.css';

const themeOptions: Array<{
  value: ThemeMode;
  label: string;
  shortLabel: string;
}> = [
  { value: 'dark', label: 'Dark', shortLabel: 'Dark' },
  { value: 'graphite', label: 'Graphite', shortLabel: 'Graphite' },
  { value: 'slate', label: 'Slate', shortLabel: 'Slate' },
  { value: 'chrome', label: 'Black Chrome', shortLabel: 'Chrome' },
  { value: 'intero', label: 'Wine', shortLabel: 'Wine' },
  { value: 'light', label: 'Light', shortLabel: 'Light' },
];

export default function ThemeToggle() {
  const { theme, setTheme } = useThemeMode();

  return (
    <div className={styles.toggle} role="group" aria-label="Theme mode">
      {themeOptions.map((option) => {
        const active = option.value === theme;
        return (
          <button
            key={option.value}
            type="button"
            className={`${styles.modeButton} ${active ? styles.modeButtonActive : ''} ${active ? styles[`modeButton_${option.value}`] : ''}`}
            aria-pressed={active}
            onClick={() => setTheme(option.value)}
            title={`Switch to ${option.label} theme`}
          >
            <span className={styles.modeDot} aria-hidden="true" />
            <span className={styles.modeLabel}>{option.shortLabel}</span>
          </button>
        );
      })}
    </div>
  );
}
