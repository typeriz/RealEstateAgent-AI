'use client';

import { useEffect, useState } from 'react';

import type { AssistantPreferencePayload, AssistantProviderStatus, AssistantSession } from '@/types/dashboard';

import AssistantStatusBadge from './AssistantStatusBadge';
import styles from './CommandCenter.module.css';

type Props = {
  status: AssistantProviderStatus | null;
  preferences: AssistantPreferencePayload | null;
  session: AssistantSession | null;
  onNewChat: () => void;
  onSavePreferences: (next: AssistantPreferencePayload) => Promise<void>;
  onOpenThreads: () => void;
  threadCount: number;
  activePinned: boolean;
  onTogglePinCurrent: () => void;
};

export default function CommandCenterHeader({
  status,
  preferences,
  session,
  onNewChat,
  onSavePreferences,
  onOpenThreads,
  threadCount,
  activePinned,
  onTogglePinCurrent,
}: Props) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<AssistantPreferencePayload | null>(preferences);

  useEffect(() => {
    setDraft(preferences);
  }, [preferences]);

  async function save() {
    if (!draft) return;
    await onSavePreferences(draft);
    setEditing(false);
  }

  return (
    <header className={styles.header}>
      <div>
        <div className={styles.eyebrow}>Agent Command Center</div>
        <h1 className={styles.title}>Your assistant’s primary workspace.</h1>
        <p className={styles.subtitle}>
          Chat, upload listing packets, capture photos, and turn messy real-estate work into clean next actions from one premium assistant surface.
        </p>
      </div>
      <div className={styles.headerActions}>
        <button type="button" className={styles.secondaryButton} onClick={onOpenThreads}>
          Threads ({threadCount})
        </button>
        <AssistantStatusBadge status={status} />
        <button type="button" className={`${styles.secondaryButton} ${styles.sessionBadge}`}>
          {session?.title || 'Active thread'}
        </button>
        <button type="button" className={styles.secondaryButton} onClick={onTogglePinCurrent}>
          {activePinned ? 'Unpin Thread' : 'Pin Thread'}
        </button>
        <button type="button" className={styles.secondaryButton} onClick={() => setEditing((current) => !current)}>
          {editing ? 'Close Settings' : 'Provider'}
        </button>
        <button type="button" className={styles.primaryButton} onClick={onNewChat}>
          New Chat
        </button>
      </div>

      {editing && draft && status ? (
        <div className={styles.settingsTray}>
          <label className={styles.settingsField}>
            <span>Name</span>
            <input
              value={draft.assistant_name}
              onChange={(event) => setDraft((current) => current ? { ...current, assistant_name: event.target.value } : current)}
            />
          </label>
          <label className={styles.settingsField}>
            <span>Provider</span>
            <select
              value={draft.preferred_provider ?? status.selected_provider}
              onChange={(event) => setDraft((current) => current ? { ...current, preferred_provider: event.target.value } : current)}
            >
              {status.providers.map((provider) => (
                <option key={provider.id} value={provider.id}>
                  {provider.label}{provider.configured ? '' : ' (unconfigured)'}
                </option>
              ))}
            </select>
          </label>
          <label className={styles.settingsField}>
            <span>Model</span>
            <input
              value={draft.preferred_model ?? status.selected_model}
              onChange={(event) => setDraft((current) => current ? { ...current, preferred_model: event.target.value } : current)}
            />
          </label>
          <button type="button" className={styles.primaryButton} onClick={save}>
            Save
          </button>
        </div>
      ) : null}
    </header>
  );
}
