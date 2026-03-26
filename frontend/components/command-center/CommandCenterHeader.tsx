'use client';

import { useEffect, useState } from 'react';

import type { AssistantPreferencePayload, AssistantProviderStatus, AssistantSession } from '@/types/dashboard';

import AssistantStatusBadge from './AssistantStatusBadge';
import styles from './CommandCenter.module.css';

const ALLOWED_PROVIDER_IDS = new Set(['openrouter', 'ollama', 'fallback']);
const OPENROUTER_DEFAULT_MODEL = 'qwen/qwen3-next-80b-a3b-instruct:free';
const FALLBACK_DEFAULT_MODEL = 'deterministic-fallback';
const OPENROUTER_FREE_MODELS = [
  { value: 'qwen/qwen3-next-80b-a3b-instruct:free', label: 'Qwen 3 Next 80B (free)' },
  { value: 'openrouter/free', label: 'OpenRouter Free Router' },
  { value: 'openai/gpt-oss-20b:free', label: 'OpenAI GPT-OSS 20B (free)' },
  { value: 'openai/gpt-oss-120b:free', label: 'OpenAI GPT-OSS 120B (free)' },
] as const;

function buildVisibleProviders(status: AssistantProviderStatus | null, preferredProvider?: string | null) {
  if (!status) return [];
  const filtered = status.providers.filter((provider) => ALLOWED_PROVIDER_IDS.has(provider.id));
  if (!filtered.some((provider) => provider.id === 'openrouter')) {
    return [
      {
        id: 'openrouter',
        label: 'OpenRouter',
        configured: true,
        healthy: true,
        selected: (preferredProvider ?? status.selected_provider) === 'openrouter',
        model: status.selected_model || OPENROUTER_DEFAULT_MODEL,
        capabilities: {
          supports_streaming: true,
          supports_json_mode: true,
          supports_native_tool_calling: true,
        },
      },
      ...filtered,
    ];
  }
  return filtered;
}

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
              value={
                ALLOWED_PROVIDER_IDS.has(draft.preferred_provider ?? '')
                  ? (draft.preferred_provider ?? status.selected_provider)
                  : (visibleProviders[0]?.id ?? 'openrouter')
              }
              onChange={(event) =>
                setDraft((current) => {
                  if (!current) return current;
                  const nextProvider = event.target.value;
                  const nextModel =
                    nextProvider === 'openrouter'
                      ? OPENROUTER_DEFAULT_MODEL
                      : nextProvider === 'fallback'
                        ? FALLBACK_DEFAULT_MODEL
                        : current.preferred_model;
                  return { ...current, preferred_provider: nextProvider, preferred_model: nextModel };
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
            {(draft.preferred_provider ?? status.selected_provider) === 'openrouter' ? (
              <select
                value={draft.preferred_model ?? status.selected_model}
                onChange={(event) => setDraft((current) => current ? { ...current, preferred_model: event.target.value } : current)}
              >
                {OPENROUTER_FREE_MODELS.map((model) => (
                  <option key={model.value} value={model.value}>
                    {model.label}
                  </option>
                ))}
              </select>
            ) : (
              <input
                value={draft.preferred_model ?? status.selected_model}
                onChange={(event) => setDraft((current) => current ? { ...current, preferred_model: event.target.value } : current)}
              />
            )}
          </label>
          <button type="button" className={styles.primaryButton} onClick={save}>
            Save
          </button>
        </div>
      ) : null}
    </header>
  );
}
