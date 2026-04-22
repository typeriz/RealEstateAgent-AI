'use client';

import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { DotsThree, Plus } from '@phosphor-icons/react/dist/ssr';

import type { AssistantPreferencePayload, AssistantProviderStatus, AssistantSession } from '@/types/dashboard';
import { formatDateValue } from '@/lib/dates';

import AssistantStatusBadge from './AssistantStatusBadge';
import styles from './CommandCenter.module.css';

function autoModeLabel(mode?: string | null) {
  if (mode === 'manual') return 'Manual Mode';
  if (mode === 'auto') return 'Auto Mode';
  return 'Assist Mode';
}

function formatSessionTimestamp(value?: string | null) {
  if (!value) return null;
  return formatDateValue(value, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

type Props = {
  status: AssistantProviderStatus | null;
  preferences: AssistantPreferencePayload | null;
  session: AssistantSession | null;
  onNewChat: () => void;
  onOpenThreads: () => void;
  onOpenBrief: () => void;
  onOpenSession: () => void;
  threadCount: number;
  activePinned: boolean;
  onTogglePinCurrent: () => void;
};

export default function CommandCenterHeader({
  status,
  preferences,
  session,
  onNewChat,
  onOpenThreads,
  onOpenBrief,
  threadCount,
  activePinned,
  onTogglePinCurrent,
}: Props) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [menuPosition, setMenuPosition] = useState<{ top: number; left: number } | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const sessionTitle = session?.title || 'Untitled chat';
  const sessionTimestamp = formatSessionTimestamp(session?.updated_at || session?.created_at);

  useEffect(() => {
    setMenuOpen(false);
  }, [session?.id]);

  useEffect(() => {
    if (!menuOpen) return;

    function updateMenuPosition() {
      if (!buttonRef.current) return;
      const rect = buttonRef.current.getBoundingClientRect();
      const width = window.innerWidth <= 640 ? Math.min(280, window.innerWidth - 24) : 280;
      const left = Math.max(12, Math.min(rect.right - width, window.innerWidth - width - 12));
      setMenuPosition({
        top: rect.bottom + 10,
        left,
      });
    }

    function handlePointerDown(event: MouseEvent) {
      const target = event.target as Node;
      if (menuRef.current?.contains(target) || buttonRef.current?.contains(target)) return;
      setMenuOpen(false);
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
  }, [menuOpen]);

  const menu =
    menuOpen && menuPosition && typeof document !== 'undefined'
      ? createPortal(
          <AnimatePresence>
            <motion.div
              ref={menuRef}
              className={styles.commandHeaderMenu}
              style={{ top: `${menuPosition.top}px`, left: `${menuPosition.left}px` }}
              role="dialog"
              aria-label="Thread options"
              initial={{ opacity: 0, y: 12, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 8, scale: 0.98 }}
              transition={{ type: 'spring', stiffness: 320, damping: 28, mass: 0.82 }}
            >
              <div className={styles.commandHeaderMenuSection}>
                <div className={styles.commandHeaderMenuLabel}>Thread actions</div>
                <button
                  type="button"
                  className={`${styles.secondaryButton} ${styles.commandHeaderMenuAction}`}
                  onClick={() => {
                    setMenuOpen(false);
                    onOpenThreads();
                  }}
                >
                  <span>Threads</span>
                  <span className={styles.commandHeaderMenuValue}>{threadCount}</span>
                </button>
                <button
                  type="button"
                  className={`${styles.secondaryButton} ${styles.commandHeaderMenuAction}`}
                  onClick={() => {
                    setMenuOpen(false);
                    onOpenBrief();
                  }}
                >
                  <span>Overview</span>
                </button>
                <button
                  type="button"
                  className={`${styles.secondaryButton} ${styles.commandHeaderMenuAction}`}
                  onClick={() => {
                    setMenuOpen(false);
                    onTogglePinCurrent();
                  }}
                >
                  <span>{activePinned ? 'Pinned' : 'Pin'}</span>
                </button>
              </div>

              <div className={styles.commandHeaderMenuSection}>
                <div className={styles.commandHeaderMenuLabel}>Session</div>
                <div className={styles.commandHeaderMenuMeta}>
                  <AssistantStatusBadge status={status} />
                  <span className={styles.commandHeaderMetaPill}>{autoModeLabel(preferences?.assistant_auto_mode)}</span>
                  {sessionTimestamp ? (
                    <span className={styles.commandHeaderMetaPill}>Updated {sessionTimestamp}</span>
                  ) : null}
                </div>
              </div>
            </motion.div>
          </AnimatePresence>,
          document.body,
        )
      : null;

  return (
    <>
      <header className={`${styles.header} ${styles.commandHeader}`}>
        <div className={styles.commandHeaderMain}>
          <div className={styles.commandHeaderTitle}>{sessionTitle}</div>
        </div>
        <div className={styles.commandHeaderActions} aria-label="Thread actions">
          <motion.button type="button" className={styles.primaryButton} onClick={onNewChat} whileTap={{ scale: 0.985 }}>
            <Plus size={16} weight="bold" aria-hidden="true" />
            <span>New Chat</span>
          </motion.button>
          <button
            ref={buttonRef}
            type="button"
            className={`${styles.secondaryButton} ${styles.commandHeaderMenuButton}`}
            aria-haspopup="dialog"
            aria-expanded={menuOpen}
            aria-label="More thread options"
            onClick={() => setMenuOpen((current) => !current)}
          >
            <span>More</span>
            <span className={styles.commandHeaderMenuIcon} aria-hidden="true">
              <DotsThree size={16} weight="bold" className={styles.commandHeaderMenuIconSvg} />
            </span>
          </button>
        </div>
      </header>
      {menu}
    </>
  );
}
