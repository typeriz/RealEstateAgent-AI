'use client';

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
  const sessionTitle = session?.title || 'Untitled chat';
  const sessionTimestamp = formatSessionTimestamp(session?.updated_at || session?.created_at);

  return (
    <header className={`${styles.header} ${styles.commandHeader}`}>
      <div className={styles.commandHeaderMain}>
        <div className={styles.commandHeaderEyebrow}>Assistant</div>
        <div className={styles.commandHeaderTitle}>{sessionTitle}</div>
        <div className={styles.commandHeaderMetaRow}>
          <AssistantStatusBadge status={status} />
          <span className={styles.commandHeaderMetaPill}>{autoModeLabel(preferences?.assistant_auto_mode)}</span>
          {sessionTimestamp ? <span className={styles.commandHeaderMetaPill}>Updated {sessionTimestamp}</span> : null}
        </div>
      </div>
      <div className={styles.commandHeaderActions} aria-label="Thread actions">
        <button type="button" className={styles.secondaryButton} onClick={onOpenThreads}>
          Threads ({threadCount})
        </button>
        <button type="button" className={styles.secondaryButton} onClick={onOpenBrief}>
          Overview
        </button>
        <button type="button" className={styles.secondaryButton} onClick={onTogglePinCurrent}>
          {activePinned ? 'Pinned' : 'Pin'}
        </button>
        <button type="button" className={styles.primaryButton} onClick={onNewChat}>
          New Chat
        </button>
      </div>
    </header>
  );
}
