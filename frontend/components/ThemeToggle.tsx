'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, LayoutGroup, motion } from 'framer-motion';
import { CaretDown, Palette } from '@phosphor-icons/react/dist/ssr';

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
  { value: 'black', label: 'Black', shortLabel: 'Black' },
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
            <AnimatePresence>
              <motion.div
                ref={menuRef}
                className={styles.compactMenu}
                style={{ top: `${menuPosition.top}px`, left: `${menuPosition.left}px` }}
                role="menu"
                aria-label="Theme options"
                initial={{ opacity: 0, y: 10, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 8, scale: 0.98 }}
                transition={{ type: 'spring', stiffness: 320, damping: 28, mass: 0.82 }}
              >
                {themeOptions.map((option, index) => {
                  const active = option.value === theme;
                  return (
                    <motion.button
                      key={option.value}
                      type="button"
                      role="menuitemradio"
                      aria-checked={active}
                      className={`${styles.compactMenuItem} ${active ? styles.compactMenuItemActive : ''}`}
                      onClick={() => {
                        setTheme(option.value);
                        setMenuOpen(false);
                      }}
                      initial={{ opacity: 0, y: 8 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: 8 }}
                      transition={{ type: 'spring', stiffness: 320, damping: 28, delay: index * 0.018 }}
                    >
                      <span className={styles.modeDot} aria-hidden="true" />
                      <span>{option.label}</span>
                    </motion.button>
                  );
                })}
              </motion.div>
            </AnimatePresence>,
            document.body,
          )
        : null;

    return (
      <div className={styles.compactWrap}>
        <motion.button
          ref={buttonRef}
          type="button"
          className={styles.compactButton}
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          aria-label={`Theme menu, current theme ${activeTheme.shortLabel}`}
          onClick={() => setMenuOpen((current) => !current)}
          whileTap={{ scale: 0.985 }}
        >
          <span className={styles.compactButtonMeta}>
            <span className={styles.compactThemeIcon} aria-hidden="true">
              <Palette size={14} weight="duotone" />
            </span>
            <span className={styles.compactMeta}>Theme</span>
          </span>
          <span className={styles.compactValue}>{activeTheme.shortLabel}</span>
          <motion.span
            className={styles.compactChevron}
            aria-hidden="true"
            animate={{ rotate: menuOpen ? 180 : 0 }}
            transition={{ type: 'spring', stiffness: 320, damping: 26 }}
          >
            <CaretDown size={12} weight="bold" className={styles.compactChevronIcon} />
          </motion.span>
        </motion.button>

        {menu}
      </div>
    );
  }

  return (
    <LayoutGroup id="theme-toggle">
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
              {active ? (
                <motion.span
                  layoutId="theme-toggle-active"
                  className={styles.modeButtonChrome}
                  transition={{ type: 'spring', stiffness: 320, damping: 30, mass: 0.82 }}
                />
              ) : null}
              <span className={styles.modeButtonContent}>
                <span className={styles.modeDot} aria-hidden="true" />
                <span className={styles.modeLabel}>{option.shortLabel}</span>
              </span>
            </button>
          );
        })}
      </div>
    </LayoutGroup>
  );
}
