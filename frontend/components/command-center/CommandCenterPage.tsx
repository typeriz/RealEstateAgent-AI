'use client';

import { useEffect, useState } from 'react';

import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { loadPinnedThreads, loadThreadLabels, togglePinnedThread } from '@/lib/commandCenterThreads';
import { formatDateValue } from '@/lib/dates';
import type { AssistantLearningInsights, AssistantPreferencePayload, Recommendation } from '@/types/dashboard';
import { useCommandCenter } from '@/hooks/useCommandCenter';

import ChatComposer from './ChatComposer';
import ChatMessageList from './ChatMessageList';
import CommandCenterHeader from './CommandCenterHeader';
import ContextBar from './ContextBar';
import IntelligenceDrawer from './IntelligenceDrawer';
import styles from './CommandCenter.module.css';
import ThreadList from './ThreadList';

type CommandCenterContextTab = 'brief' | 'lead' | 'session';

const OLLAMA_DEFAULT_MODEL = 'gemma4:e4b';

function formatModeLabel(mode?: string | null) {
  if (mode === 'manual') return 'Manual Mode';
  if (mode === 'auto') return 'Auto Mode';
  return 'Assist Mode';
}

function formatSessionTimestamp(value?: string | null) {
  if (!value) return 'No activity yet';
  return formatDateValue(value, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) || 'No activity yet';
}

function formatBudget(value?: number | null) {
  if (!value) return 'Not captured';
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value);
}

export default function CommandCenterPage() {
  const [threadsOpen, setThreadsOpen] = useState(false);
  const [pinnedIds, setPinnedIds] = useState<string[]>([]);
  const [threadLabels, setThreadLabels] = useState<Record<string, 'general' | 'client' | 'listing' | 'transaction'>>({});
  const [activeContextTab, setActiveContextTab] = useState<CommandCenterContextTab>('brief');
  const [sessionDraft, setSessionDraft] = useState<AssistantPreferencePayload | null>(null);
  const [learningInsights, setLearningInsights] = useState<AssistantLearningInsights | null>(null);
  const [learningLoading, setLearningLoading] = useState(false);
  const [recommendationActionError, setRecommendationActionError] = useState<string | null>(null);
  const {
    session,
    sessions,
    messages,
    providerStatus,
    preferences,
    composerValue,
    setComposerValue,
    attachments,
    addDraftAttachments,
    removeDraftAttachment,
    loading,
    uploading,
    error,
    messagesRef,
    startNewChat,
    openSession,
    renameSession,
    removeSession,
    savePreferences,
    confirmAction,
    updateAction,
    cancelAction,
    decideAgentRun,
    sendMessage,
    runAttachmentAction,
    promptTemplates,
    leadMemory,
    proactiveRecommendations,
    proactiveRecommendationsError,
    refreshProactiveRecommendations,
    pushMessage,
    pushMessages,
  } = useCommandCenter();

  useEffect(() => {
    setPinnedIds(loadPinnedThreads());
    setThreadLabels(loadThreadLabels());
  }, []);

  useEffect(() => {
    setSessionDraft(preferences);
  }, [preferences]);

  useEffect(() => {
    void refreshLearningInsights();
  }, []);

  async function refreshLearningInsights() {
    try {
      setLearningLoading(true);
      const insights = await fetchJson<AssistantLearningInsights>('/assistant/learning/insights');
      setLearningInsights(insights);
    } finally {
      setLearningLoading(false);
    }
  }

  async function resetLearning() {
    const reset = await sendJson<AssistantLearningInsights>('/assistant/learning/reset', {});
    setLearningInsights(reset);
  }

  function toggleCurrentPin() {
    if (!session?.id) return;
    setPinnedIds(togglePinnedThread(session.id));
  }

  async function updateRecommendationState(recommendation: Recommendation, status: 'done' | 'snoozed' | 'not_relevant') {
    try {
      setRecommendationActionError(null);
      await updateJson(`/recommendations/${recommendation.id}/state`, {
        status,
        snooze_hours: status === 'snoozed' ? 4 : undefined,
        recommendation_type: recommendation.recommendation_type,
        title: recommendation.title,
        reason: recommendation.reason,
        related_entity_type: recommendation.related_entity_type,
        related_entity_id: recommendation.related_entity_id,
        entity_label: recommendation.entity_label,
        action_path: recommendation.action_path,
        suggested_prompt: recommendation.suggested_prompt,
        source_signals: recommendation.source_signals,
      });

      await refreshProactiveRecommendations(leadMemory ? 'lead' : undefined, leadMemory?.id);
    } catch (recommendationError) {
      setRecommendationActionError(recommendationError instanceof Error ? recommendationError.message : 'Unable to update this recommendation.');
    }
  }

  const contextPills = [
    ...(leadMemory ? [{ id: 'lead', label: 'Lead', value: leadMemory.name, type: 'lead' as const, active: true }] : []),
    { id: 'mode', label: 'Mode', value: 'Command Console', type: 'mode' as const, active: true },
    { id: 'ollama', label: 'AI Status', value: `Local Ready (${providerStatus?.selected_model || 'Ollama'})`, type: 'status' as const, active: true },
  ];

  return (
    <main className={styles.page}>
      <CommandCenterHeader
        status={providerStatus}
        preferences={preferences}
        session={session}
        onNewChat={startNewChat}
        onOpenThreads={() => setThreadsOpen(true)}
        onOpenSession={() => setActiveContextTab('session')}
        threadCount={sessions.length}
        activePinned={session ? pinnedIds.includes(session.id) : false}
        onTogglePinCurrent={toggleCurrentPin}
      />

      <section className={styles.shell}>
        <ThreadList
          open={threadsOpen}
          sessions={sessions}
          pinnedIds={pinnedIds}
          threadLabels={threadLabels}
          onLabelsChange={setThreadLabels}
          onTogglePinned={(sessionId) => setPinnedIds(togglePinnedThread(sessionId))}
          activeSessionId={session?.id}
          onOpen={async (sessionId) => {
            await openSession(sessionId);
            setThreadsOpen(false);
          }}
          onNewChat={async () => {
            await startNewChat();
            setThreadsOpen(false);
          }}
          onRename={renameSession}
          onDelete={removeSession}
          onClose={() => setThreadsOpen(false)}
        />

        <div className={styles.chatContainer}>
          <section className={`${styles.panel} ${styles.chatPanel}`}>
            <ContextBar pills={contextPills} />

            <div className={styles.promptShelf}>
              <div className={styles.promptShelfLabel}>Quick prompts</div>
              <div className={styles.templateRow}>
                {promptTemplates.map((template) => (
                  <button
                    key={template.id}
                    type="button"
                    className={styles.templateChip}
                    onClick={() => setComposerValue(template.prompt)}
                  >
                    {template.label}
                  </button>
                ))}
              </div>
            </div>

            <div className={styles.composerDock}>
              <ChatComposer
                value={composerValue}
                onChange={setComposerValue}
                onSend={sendMessage}
                attachments={attachments}
                onRemoveAttachment={removeDraftAttachment}
                onAddFiles={addDraftAttachments}
                loading={loading}
                uploading={uploading}
                error={error}
                templates={promptTemplates}
                onApplyTemplate={setComposerValue}
              />
            </div>

            <div className={styles.transcriptPanel}>
              <ChatMessageList
                messages={messages}
                messagesRef={messagesRef}
                onPromptSelect={setComposerValue}
                onConfirmAction={confirmAction}
                onUpdateAction={updateAction}
                onCancelAction={cancelAction}
                onRunDecision={decideAgentRun}
                onAttachmentPrompt={runAttachmentAction}
              />
            </div>
          </section>
        </div>

        <aside className={`${styles.panel} ${styles.contextRail}`}>
          <div className={styles.contextRailHeader}>
            <div className={styles.threadPanelTitle}>Workspace Context</div>
            <div className={styles.contextRailMeta}>{session?.title || 'No thread selected'}</div>
          </div>

          <div className={styles.contextTabRow}>
            {(['brief', 'lead', 'session'] as CommandCenterContextTab[]).map((tab) => (
              <button
                key={tab}
                type="button"
                aria-pressed={activeContextTab === tab}
                className={`${styles.contextTab} ${activeContextTab === tab ? styles.contextTabActive : ''}`}
                onClick={() => setActiveContextTab(tab)}
              >
                {tab === 'brief' ? 'Brief' : tab === 'lead' ? 'Lead' : 'Session'}
              </button>
            ))}
          </div>

          <div className={styles.contextRailBody}>
            {activeContextTab === 'brief' ? (
              <>
                {(proactiveRecommendationsError || recommendationActionError) ? (
                  <div className={styles.errorBanner} role="status">
                    <strong>Recommendation rail needs attention</strong>
                    <div>{recommendationActionError || proactiveRecommendationsError}</div>
                    <button
                      type="button"
                      className={styles.inlineButton}
                      onClick={() => {
                        setRecommendationActionError(null);
                        void refreshProactiveRecommendations(leadMemory ? 'lead' : undefined, leadMemory?.id);
                      }}
                    >
                      Retry recommendations
                    </button>
                  </div>
                ) : null}
                <IntelligenceDrawer
                  sessionId={session?.id}
                  lead={null}
                  recommendations={proactiveRecommendations}
                  learningInsights={learningInsights}
                  learningLoading={learningLoading}
                  onRefreshLearning={() => {
                    void refreshLearningInsights();
                  }}
                  onApplyPrompt={setComposerValue}
                  onUpdateRecommendation={(recommendation, status) => {
                    void updateRecommendationState(recommendation, status);
                  }}
                  onActionPrepared={(message) => pushMessage(message)}
                  onBulkActionsPrepared={(nextMessages) => pushMessages(nextMessages)}
                />
              </>
            ) : null}

            {activeContextTab === 'lead' ? (
              leadMemory ? (
                <div className={styles.contextStack}>
                  <section className={styles.contextMemoryCard}>
                    <div className={styles.contextMemoryHeader}>
                      <strong>{leadMemory.name}</strong>
                      <span>{leadMemory.stage.replace(/_/g, ' ')}</span>
                    </div>
                    <div className={styles.contextMemoryGrid}>
                      <span>Heat</span>
                      <strong>{leadMemory.heat_score}</strong>
                      <span>Budget</span>
                      <strong>{formatBudget(leadMemory.budget ?? leadMemory.qualification_summary.budget)}</strong>
                      <span>Timeline</span>
                      <strong>{leadMemory.qualification_summary.timeline || 'Unknown'}</strong>
                      <span>Financing</span>
                      <strong>{leadMemory.qualification_summary.financing_status || 'Unknown'}</strong>
                    </div>
                    <div className={styles.contextMemorySummary}>
                      {leadMemory.ai_summary || leadMemory.next_best_action || 'No active lead summary yet.'}
                    </div>
                  </section>

                  <section className={styles.contextMemoryCard}>
                    <div className={styles.contextMemoryHeader}>
                      <strong>Contact</strong>
                      <span>{leadMemory.source}</span>
                    </div>
                    <div className={styles.contextMemoryGrid}>
                      <span>Email</span>
                      <strong>{leadMemory.email || 'Not captured'}</strong>
                      <span>Phone</span>
                      <strong>{leadMemory.phone || 'Not captured'}</strong>
                      <span>Next step</span>
                      <strong>{leadMemory.next_best_action || 'Review latest thread'}</strong>
                      <span>Follow-up</span>
                      <strong>{leadMemory.next_follow_up_at ? formatSessionTimestamp(leadMemory.next_follow_up_at) : 'Not scheduled'}</strong>
                    </div>
                  </section>
                </div>
              ) : (
                <div className={styles.contextEmptyState}>
                  Open a lead-linked thread to surface qualification context and next-step guidance here.
                </div>
              )
            ) : null}

            {activeContextTab === 'session' ? (
              <div className={styles.contextStack}>
                <section className={styles.sidebarCard}>
                  <div className={styles.sidebarHeader}>
                    <div>
                      <div className={styles.threadPanelTitle}>Session Controls</div>
                      <div className={styles.contextRailMeta}>Keep provider and mode controls out of the chat flow.</div>
                    </div>
                  </div>

                  {sessionDraft ? (
                    <div className={styles.settingsTray}>
                      <label className={styles.settingsField}>
                        <span>Name</span>
                        <input
                          value={sessionDraft.assistant_name}
                          onChange={(event) =>
                            setSessionDraft((current) => (current ? { ...current, assistant_name: event.target.value } : current))
                          }
                        />
                      </label>
                      <label className={styles.settingsField}>
                        <span>Provider</span>
                        <select
                          value="ollama"
                          onChange={() =>
                            setSessionDraft((current) =>
                              current ? { ...current, preferred_provider: 'ollama', preferred_model: current.preferred_model || OLLAMA_DEFAULT_MODEL } : current,
                            )
                          }
                        >
                          <option value="ollama">Ollama</option>
                        </select>
                      </label>
                      <label className={styles.settingsField}>
                        <span>Model</span>
                        <select
                          value={(sessionDraft.preferred_model ?? providerStatus?.selected_model) || OLLAMA_DEFAULT_MODEL}
                          onChange={(event) =>
                            setSessionDraft((current) => (current ? { ...current, preferred_model: event.target.value } : current))
                          }
                        >
                          <option value={OLLAMA_DEFAULT_MODEL}>gemma4:e4b (Default)</option>
                        </select>
                      </label>
                      <label className={styles.settingsField}>
                        <span>Automation</span>
                        <select
                          value={sessionDraft.assistant_auto_mode}
                          onChange={(event) =>
                            setSessionDraft((current) =>
                              current
                                ? { ...current, assistant_auto_mode: event.target.value as AssistantPreferencePayload['assistant_auto_mode'] }
                                : current,
                            )
                          }
                        >
                          <option value="manual">Manual Mode</option>
                          <option value="assist">Assist Mode</option>
                          <option value="auto">Auto Mode</option>
                        </select>
                      </label>
                      <label className={styles.toggleRow}>
                        <input
                          type="checkbox"
                          checked={sessionDraft.learning_enabled}
                          onChange={(event) =>
                            setSessionDraft((current) =>
                              current ? { ...current, learning_enabled: event.target.checked } : current,
                            )
                          }
                        />
                        <span>Learning loop enabled</span>
                      </label>
                      <button
                        type="button"
                        className={styles.secondaryButton}
                        onClick={() => {
                          void resetLearning();
                        }}
                      >
                        Reset Learning
                      </button>
                      <button
                        type="button"
                        className={styles.primaryButton}
                        onClick={() => {
                          if (!sessionDraft) return;
                          void savePreferences(sessionDraft).then(() => refreshLearningInsights());
                        }}
                      >
                        Save
                      </button>
                    </div>
                  ) : null}
                </section>

                <section className={styles.sidebarCard}>
                  <div className={styles.sidebarHeader}>
                    <div>
                      <div className={styles.threadPanelTitle}>Session Snapshot</div>
                      <div className={styles.contextRailMeta}>Current thread, activity, and local context.</div>
                    </div>
                  </div>

                  <div className={styles.contextMemoryGrid}>
                    <span>Thread</span>
                    <strong>{session?.title || 'Untitled chat'}</strong>
                    <span>Last activity</span>
                    <strong>{formatSessionTimestamp(session?.updated_at || session?.created_at)}</strong>
                    <span>Mode</span>
                    <strong>{formatModeLabel(preferences?.assistant_auto_mode)}</strong>
                    <span>Attachments</span>
                    <strong>{attachments.length}</strong>
                  </div>
                </section>
              </div>
            ) : null}
          </div>
        </aside>
      </section>
    </main>
  );
}
