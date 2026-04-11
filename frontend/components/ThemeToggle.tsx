'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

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

export default function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { theme, setTheme } = useThemeMode();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const [menuPosition, setMenuPosition] = useState<{ top: number; left: number } | null>(null);

  const activeTheme = useMemo(
    () => themeOptions.find((option) => option.value === theme) ?? themeOptions[0],
    [theme],
  );

  useEffect(() => {
    if (!compact || !menuOpen) return;

    function updateMenuPosition() {
      if (!buttonRef.current) return;
      const rect = buttonRef.current.getBoundingClientRect();
      const width = window.innerWidth <= 640 ? Math.min(240, window.innerWidth - 32) : 200;
      const left = Math.max(12, Math.min(rect.right - width, window.innerWidth - width - 12));
      setMenuPosition({
        top: rect.bottom + 8,
        left,
      });
    }

    function handlePointerDown(event: MouseEvent) {
      if (!menuRef.current?.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    }

    function handleEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setMenuOpen(false);
      }
    }

    updateMenuPosition();
    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleEscape);
    window.addEventListener('resize', updateMenuPosition);
    window.addEventListener('scroll', updateMenuPosition, true);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleEscape);
      window.removeEventListener('resize', updateMenuPosition);
      window.removeEventListener('scroll', updateMenuPosition, true);
    };
  }, [compact, menuOpen]);

  if (compact) {
    const menu =
      menuOpen && menuPosition && typeof document !== 'undefined'
        ? createPortal(
            <div
              ref={menuRef}
              className={styles.compactMenu}
              style={{ top: `${menuPosition.top}px`, left: `${menuPosition.left}px` }}
              role="menu"
              aria-label="Theme options"
            >
              {themeOptions.map((option) => {
                const active = option.value === theme;
                return (
                  <button
                    key={option.value}
                    type="button"
                    role="menuitemradio"
                    aria-checked={active}
                    className={`${styles.compactMenuItem} ${active ? styles.compactMenuItemActive : ''}`}
                    onClick={() => {
                      setTheme(option.value);
                      setMenuOpen(false);
                    }}
                  >
                    <span className={styles.modeDot} aria-hidden="true" />
                    <span>{option.label}</span>
                  </button>
                );
              })}
            </div>,
            document.body,
          )
        : null;

    return (
      <div className={styles.compactWrap}>
        <button
          ref={buttonRef}
          type="button"
          className={styles.compactButton}
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          aria-label={`Theme menu, current theme ${activeTheme.shortLabel}`}
          onClick={() => setMenuOpen((current) => !current)}
        >
          <span className={styles.compactMeta}>Theme</span>
          <span className={styles.compactValue}>{activeTheme.shortLabel}</span>
          <span className={styles.compactChevron} aria-hidden="true">
            <svg viewBox="0 0 12 12" className={styles.compactChevronIcon}>
              <path
                d="M2.25 4.5 6 8.25 9.75 4.5"
                fill="none"
                stroke="currentColor"
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="1.4"
              />
            </svg>
          </span>
        </button>

        {menu}
      </div>
    );
  }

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
