'use client';

import { useEffect, useState } from 'react';

import type { AssistantPreferencePayload, AssistantProviderStatus, AssistantSession } from '@/types/dashboard';

import AssistantStatusBadge from './AssistantStatusBadge';
import ThemeToggle from '../ThemeToggle';
import styles from './CommandCenter.module.css';

const ALLOWED_PROVIDER_IDS = new Set(['ollama']);
const OLLAMA_DEFAULT_MODEL = 'qwen3.5:9b';
const OLLAMA_HEAVY_MODEL = 'qwen3-coder:30b-a3b-q4_K_M';

function buildVisibleProviders(status: AssistantProviderStatus | null, preferredProvider?: string | null) {
  if (!status) return [];
  return status.providers.filter((provider) => ALLOWED_PROVIDER_IDS.has(provider.id));
}

function autoModeLabel(mode?: string | null) {
  if (mode === 'manual') return 'Manual Mode';
  if (mode === 'auto') return 'Auto Mode';
  return 'Assist Mode';
}

type Props = {
  status: AssistantProviderStatus | null;
  preferences: AssistantPreferencePayload | null;
  session: AssistantSession | null;
  compact?: boolean;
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
  compact = false,
  onNewChat,
  onSavePreferences,
  onOpenThreads,
  threadCount,
  activePinned,
  onTogglePinCurrent,
}: Props) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<AssistantPreferencePayload | null>(preferences);
  const visibleProviders = buildVisibleProviders(status, draft?.preferred_provider ?? preferences?.preferred_provider);

  useEffect(() => {
    setDraft(preferences);
  }, [preferences]);

  async function save() {
    if (!draft) return;
    await onSavePreferences(draft);
    setEditing(false);
  }

  return (
    <header className={`${styles.header} ${compact ? styles.headerCompact : ''}`}>
      <div className={styles.headerCopy}>
        <div className={styles.eyebrow}>Agent Command Center</div>
        {compact ? (
          <p className={styles.headerCompactText}>
            Keep thread controls, provider settings, and automation mode close by without pushing chat below the fold.
          </p>
        ) : (
          <>
            <h1 className={styles.title}>Your primary workspace with Ziza.</h1>
            <p className={styles.subtitle}>
              Chat, upload listing packets, capture photos, and turn messy real-estate work into clean next actions from one premium AI surface.
            </p>
          </>
        )}
      </div>
      <div className={styles.headerActions}>
        <button type="button" className={styles.secondaryButton} onClick={onOpenThreads}>
          Threads ({threadCount})
        </button>
        <AssistantStatusBadge status={status} />
        <button type="button" className={`${styles.secondaryButton} ${styles.sessionBadge}`} onClick={() => setEditing((current) => !current)}>
          {autoModeLabel(draft?.assistant_auto_mode ?? preferences?.assistant_auto_mode)}
        </button>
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
              value="ollama"
              onChange={(event) =>
                setDraft((current) => {
                  if (!current) return current;
                  return { ...current, preferred_provider: 'ollama', preferred_model: current.preferred_model || OLLAMA_DEFAULT_MODEL };
                })
              }
            >
              {visibleProviders.map((provider) => (
                <option key={provider.id} value={provider.id}>
                  {provider.label}{provider.configured ? '' : ' (unconfigured)'}
                </option>
              ))}
            </select>
          </label>
          <label className={styles.settingsField}>
            <span>Model</span>
            <select
              value={(draft.preferred_model ?? status.selected_model) || OLLAMA_DEFAULT_MODEL}
              onChange={(event) => setDraft((current) => current ? { ...current, preferred_model: event.target.value } : current)}
            >
              <option value={OLLAMA_DEFAULT_MODEL}>qwen3.5:9b (Default)</option>
              <option value={OLLAMA_HEAVY_MODEL}>qwen3-coder:30b (Heavy)</option>
            </select>
          </label>
          <label className={styles.settingsField}>
            <span>Automation</span>
            <select
              value={draft.assistant_auto_mode}
              onChange={(event) => setDraft((current) => current ? { ...current, assistant_auto_mode: event.target.value as 'manual' | 'assist' | 'auto' } : current)}
            >
              <option value="manual">Manual Mode</option>
              <option value="assist">Assist Mode</option>
              <option value="auto">Auto Mode</option>
            </select>
          </label>
          <button type="button" className={styles.primaryButton} onClick={save}>
            Save
          </button>
        </div>
      ) : null}
    </header>
  );
}
