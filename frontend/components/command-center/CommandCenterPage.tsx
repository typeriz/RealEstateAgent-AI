'use client';

import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';

import { fetchJson, sendJson, updateJson } from '@/lib/api';
import {
  ASSISTANT_DEFAULT_MODEL,
  ASSISTANT_DEFAULT_PROVIDER,
  ASSISTANT_OPENAI_COMPATIBLE_MODEL,
  ASSISTANT_ANTHROPIC_MODEL,
  ASSISTANT_NVIDIA_MODEL,
} from '@/lib/assistantProvider';
import { loadPinnedThreads, loadThreadLabels, togglePinnedThread } from '@/lib/commandCenterThreads';
import { formatDateValue } from '@/lib/dates';
import { formatCurrencyValue, useClientLocale } from '@/lib/locale';
import type {
  AssistantLearningInsights,
  AssistantPreferencePayload,
  AssistantProviderModels,
  AssistantProviderStatus,
  Recommendation,
} from '@/types/dashboard';
import { useCommandCenter } from '@/hooks/useCommandCenter';

import ChatComposer from './ChatComposer';
import ChatMessageList from './ChatMessageList';
import CommandCenterHeader from './CommandCenterHeader';
import ContextBar from './ContextBar';
import EmptyStatePrompts from './EmptyStatePrompts';
import IntelligenceDrawer from './IntelligenceDrawer';
import styles from './CommandCenter.module.css';
import ThreadList from './ThreadList';

type CommandCenterContextTab = 'brief' | 'lead' | 'session';

function formatModeLabel(mode?: string | null) {
  if (mode === 'manual') return 'Manual Mode';
  if (mode === 'auto') return 'Auto Mode';
  return 'Assist Mode';
}

function formatSessionTimestamp(value?: string | null) {
  if (!value) return 'No activity yet';
  return formatDateValue(value, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) || 'No activity yet';
}

function formatBudget(value: number | null | undefined, locale: string) {
  if (!value) return 'Not captured';
  return formatCurrencyValue(value, locale);
}

function defaultModelForProvider(provider?: string | null) {
  if (provider === 'openai_compatible') return ASSISTANT_OPENAI_COMPATIBLE_MODEL;
  if (provider === 'anthropic') return ASSISTANT_ANTHROPIC_MODEL;
  if (provider === 'nvidia') return ASSISTANT_NVIDIA_MODEL;
  if (provider === 'fallback') return 'deterministic-fallback';
  return ASSISTANT_DEFAULT_MODEL;
}

function providerLabel(providerStatus: AssistantProviderStatus | null, provider?: string | null) {
  const providerId = provider || ASSISTANT_DEFAULT_PROVIDER;
  const match = providerStatus?.providers.find((candidate) => candidate.id === providerId);
  if (match?.label) return match.label;
  if (providerId === 'openai_compatible') return 'OpenAI-compatible';
  if (providerId === 'anthropic') return 'Anthropic';
  if (providerId === 'nvidia') return 'NVIDIA NIM';
  if (providerId === 'fallback') return 'Deterministic Fallback';
  return 'Ziza';
}

function providerModel(providerStatus: AssistantProviderStatus | null, provider?: string | null) {
  const providerId = provider || ASSISTANT_DEFAULT_PROVIDER;
  return providerStatus?.providers.find((candidate) => candidate.id === providerId)?.model || defaultModelForProvider(providerId);
}

export default function CommandCenterPage() {
  const router = useRouter();
  const locale = useClientLocale();
  const [threadsOpen, setThreadsOpen] = useState(false);
  const [contextDrawerOpen, setContextDrawerOpen] = useState(false);
  const [pinnedIds, setPinnedIds] = useState<string[]>([]);
  const [threadLabels, setThreadLabels] = useState<Record<string, 'general' | 'client' | 'listing' | 'transaction'>>({});
  const [activeContextTab, setActiveContextTab] = useState<CommandCenterContextTab>('brief');
  const [sessionDraft, setSessionDraft] = useState<AssistantPreferencePayload | null>(null);
  const [availableModels, setAvailableModels] = useState<string[]>([]);
  const [modelsLoading, setModelsLoading] = useState(false);
  const [modelsError, setModelsError] = useState<string | null>(null);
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
    streamingMessageId,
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
    stopMessage,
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

  async function refreshAvailableModels(provider?: string | null) {
    const providerId = provider?.trim() || sessionDraft?.preferred_provider?.trim() || providerStatus?.selected_provider || ASSISTANT_DEFAULT_PROVIDER;
    try {
      setModelsLoading(true);
      const payload = await fetchJson<AssistantProviderModels>(`/assistant/providers/models?provider=${encodeURIComponent(providerId)}`);
      const nextModels = Array.from(new Set((payload.models || []).map((model) => model.trim()).filter(Boolean)));
      setAvailableModels(nextModels);
      setModelsError(null);
    } catch (modelError) {
      setModelsError(modelError instanceof Error ? modelError.message : `Unable to load ${providerLabel(providerStatus, providerId)} models.`);
    } finally {
      setModelsLoading(false);
    }
  }

  function toggleCurrentPin() {
    if (!session?.id) return;
    setPinnedIds(togglePinnedThread(session.id));
  }

  function openContextTab(tab: CommandCenterContextTab) {
    setActiveContextTab(tab);
    setContextDrawerOpen(true);

    if (tab === 'brief' && !learningLoading && !learningInsights) {
      void refreshLearningInsights();
    }
    if (tab === 'session' && !modelsLoading && availableModels.length === 0) {
      void refreshAvailableModels();
    }
  }

  useEffect(() => {
    if (contextDrawerOpen && activeContextTab === 'session' && !modelsLoading && availableModels.length === 0) {
      void refreshAvailableModels();
    }
  }, [activeContextTab, availableModels.length, contextDrawerOpen, modelsLoading]);

  useEffect(() => {
    setAvailableModels([]);
    setModelsError(null);
  }, [sessionDraft?.preferred_provider]);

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

  const draftProvider = sessionDraft?.preferred_provider?.trim() || providerStatus?.selected_provider || ASSISTANT_DEFAULT_PROVIDER;
  const activeProvider = providerStatus?.selected_provider || preferences?.preferred_provider || ASSISTANT_DEFAULT_PROVIDER;
  const activeProviderLabel = providerLabel(providerStatus, activeProvider);
  const draftProviderLabel = providerLabel(providerStatus, draftProvider);
  const activeBackendModel = providerStatus?.selected_model?.trim() || preferences?.preferred_model?.trim() || null;
  const activeModel = activeBackendModel || defaultModelForProvider(activeProvider);
  const draftModel = sessionDraft?.preferred_model?.trim() || activeBackendModel || '';
  const selectableModels = Array.from(new Set([draftModel, activeBackendModel || '', ...availableModels].filter(Boolean)));
  const providerOptions = providerStatus?.providers || [];
  const contextPills = [
    ...(leadMemory ? [{ id: 'lead', label: 'Lead', value: leadMemory.name, type: 'lead' as const, active: true }] : []),
    { id: 'mode', label: 'Mode', value: 'Command Console', type: 'mode' as const, active: true },
    { id: 'ai-status', label: 'AI Status', value: `${activeProviderLabel} (${activeModel})`, type: 'status' as const, active: true },
  ];
  const contextSummaryCards = [
    { label: 'Thread', value: session?.title || 'Untitled chat' },
    { label: 'Mode', value: formatModeLabel(preferences?.assistant_auto_mode) },
    ...(leadMemory ? [{ label: 'Lead', value: leadMemory.name }] : []),
  ];
  const availableContextTabs: CommandCenterContextTab[] = leadMemory ? ['brief', 'lead', 'session'] : ['brief', 'session'];
  const sessionDraftChanged = Boolean(sessionDraft && preferences && JSON.stringify(sessionDraft) !== JSON.stringify(preferences));
  const emptyState = sessions.length === 0 ? (
    <EmptyStatePrompts
      eyebrow="First Message"
      title="Start with one lead or send a direct request."
      body="Add one lead to unlock context, or drop a direct request into the composer and keep moving."
      helperTitle="Recommended setup"
      helperBody="Use the composer for a direct request, or add your first lead to bring context into the thread."
      actions={[
        {
          label: 'Add first lead',
          variant: 'primary',
          onClick: () => router.push('/leads'),
        },
      ]}
    />
  ) : undefined;

  return (
    <main className={styles.page}>
      {threadsOpen ? (
        <>
          <button
            type="button"
            aria-label="Close thread drawer"
            className={styles.drawerBackdrop}
            onClick={() => setThreadsOpen(false)}
          />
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
        </>
      ) : null}

      <section className={styles.shell}>
        <div className={styles.chatContainer}>
          <section className={`${styles.panel} ${styles.chatPanel}`}>
            <div className={styles.chatSurfaceHeader}>
              <CommandCenterHeader
                status={providerStatus}
                preferences={preferences}
                session={session}
                onNewChat={startNewChat}
                onOpenThreads={() => setThreadsOpen(true)}
                onOpenBrief={() => openContextTab('brief')}
                onOpenSession={() => openContextTab('session')}
                threadCount={sessions.length}
                activePinned={session ? pinnedIds.includes(session.id) : false}
                onTogglePinCurrent={toggleCurrentPin}
              />
              <ContextBar
                pills={contextPills}
                onPillClick={(pillId) => {
                  if (pillId === 'lead' && leadMemory) {
                    openContextTab('lead');
                    return;
                  }
                  openContextTab('brief');
                }}
              />
            </div>

            <div className={styles.transcriptPanel} role="region" aria-label="Transcript panel">
              <ChatMessageList
                messages={messages}
                messagesRef={messagesRef}
                emptyState={emptyState}
                onConfirmAction={confirmAction}
                onUpdateAction={updateAction}
                onCancelAction={cancelAction}
                onRunDecision={decideAgentRun}
                onAttachmentPrompt={runAttachmentAction}
              />
            </div>

            <div className={styles.composerDock} role="region" aria-label="Composer dock">
              <ChatComposer
                value={composerValue}
                onChange={setComposerValue}
                onSend={sendMessage}
                attachments={attachments}
                onRemoveAttachment={removeDraftAttachment}
                onAddFiles={addDraftAttachments}
                loading={loading}
                uploading={uploading}
                canStop={Boolean(streamingMessageId)}
                onStop={stopMessage}
                error={error}
                templates={promptTemplates}
                onApplyTemplate={setComposerValue}
              />
            </div>
          </section>
        </div>
      </section>

      {contextDrawerOpen ? (
        <>
          <button
            type="button"
            aria-label="Close workspace context"
            className={styles.drawerBackdrop}
            onClick={() => setContextDrawerOpen(false)}
          />
          <aside className={`${styles.panel} ${styles.contextRail} ${styles.contextDrawerOpen}`} role="dialog" aria-label="Workspace context">
            <div className={styles.contextRailHeader}>
              <div className={styles.contextRailHeaderTop}>
                <div>
                  <div className={styles.threadPanelTitle}>Context</div>
                  <div className={styles.contextRailMeta}>{session?.title || 'No thread selected'}</div>
                </div>
                <button
                  type="button"
                  className={styles.secondaryButton}
                  onClick={() => setContextDrawerOpen(false)}
                >
                  Close
                </button>
              </div>
              <div className={styles.drawerSummaryRow}>
                {contextSummaryCards.map((item) => (
                  <div key={item.label} className={styles.drawerSummaryCard}>
                    <span className={styles.drawerSummaryLabel}>{item.label}</span>
                    <strong className={styles.drawerSummaryValue}>{item.value}</strong>
                  </div>
                ))}
              </div>
            </div>

            <div className={styles.contextTabRow}>
              {availableContextTabs.map((tab) => (
                <button
                  key={tab}
                  type="button"
                  aria-pressed={activeContextTab === tab}
                  className={`${styles.contextTab} ${activeContextTab === tab ? styles.contextTabActive : ''}`}
                  onClick={() => setActiveContextTab(tab)}
                >
                  {tab === 'brief' ? 'Overview' : tab === 'lead' ? 'Lead' : 'Settings'}
                </button>
              ))}
            </div>

            <div className={styles.contextRailBody}>
              {activeContextTab === 'brief' ? (
                <>
                  {(proactiveRecommendationsError || recommendationActionError) ? (
                    <div className={styles.errorBanner} role="status">
                      <strong>Recommendations need attention</strong>
                      <div>{recommendationActionError || proactiveRecommendationsError}</div>
                      <button
                        type="button"
                        className={styles.inlineButton}
                        onClick={() => {
                          setRecommendationActionError(null);
                          void refreshProactiveRecommendations(leadMemory ? 'lead' : undefined, leadMemory?.id);
                        }}
                      >
                        Retry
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
                    <section className={styles.sidebarCard}>
                      <div className={styles.sidebarHeader}>
                        <div>
                          <div className={styles.threadPanelTitle}>{leadMemory.name}</div>
                          <div className={styles.contextRailMeta}>Lead snapshot</div>
                        </div>
                      </div>
                      <div className={styles.leadChipRow}>
                        <span className={styles.leadInlineChip}>{leadMemory.stage.replace(/_/g, ' ')}</span>
                        <span className={styles.leadInlineChip}>Heat {leadMemory.heat_score}</span>
                        <span className={styles.leadInlineChip}>{leadMemory.source}</span>
                      </div>
                      <div className={styles.settingsInfoGrid}>
                        <div className={styles.settingsInfoCard}>
                          <span>Budget</span>
              <strong>{formatBudget(leadMemory.budget ?? leadMemory.qualification_summary.budget, locale)}</strong>
                        </div>
                        <div className={styles.settingsInfoCard}>
                          <span>Timeline</span>
                          <strong>{leadMemory.qualification_summary.timeline || 'Unknown'}</strong>
                        </div>
                        <div className={styles.settingsInfoCard}>
                          <span>Financing</span>
                          <strong>{leadMemory.qualification_summary.financing_status || 'Unknown'}</strong>
                        </div>
                        <div className={styles.settingsInfoCard}>
                          <span>Next step</span>
                          <strong>{leadMemory.next_best_action || 'Review latest thread'}</strong>
                        </div>
                      </div>
                      <div className={styles.contextLeadSummary}>
                        {leadMemory.ai_summary || leadMemory.next_best_action || 'No active lead summary yet.'}
                      </div>
                    </section>

                    <section className={styles.sidebarCard}>
                      <div className={styles.sidebarHeader}>
                        <div>
                          <div className={styles.threadPanelTitle}>Contact and cadence</div>
                          <div className={styles.contextRailMeta}>Reachability and follow-up state.</div>
                        </div>
                      </div>
                      <div className={styles.settingsInfoGrid}>
                        <div className={styles.settingsInfoCard}>
                          <span>Email</span>
                          <strong>{leadMemory.email || 'Not captured'}</strong>
                        </div>
                        <div className={styles.settingsInfoCard}>
                          <span>Phone</span>
                          <strong>{leadMemory.phone || 'Not captured'}</strong>
                        </div>
                        <div className={styles.settingsInfoCard}>
                          <span>Follow-up</span>
                          <strong>{leadMemory.next_follow_up_at ? formatSessionTimestamp(leadMemory.next_follow_up_at) : 'Not scheduled'}</strong>
                        </div>
                        <div className={styles.settingsInfoCard}>
                          <span>Source</span>
                          <strong>{leadMemory.source}</strong>
                        </div>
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
                        <div className={styles.threadPanelTitle}>Assistant Settings</div>
                        <div className={styles.contextRailMeta}>Keep the helper tuned without adding noise to the chat lane.</div>
                      </div>
                    </div>

                    {sessionDraft ? (
                      <div className={styles.settingsStackCompact}>
                        <label className={styles.settingsField}>
                          <span>Assistant name</span>
                          <input
                            value={sessionDraft.assistant_name}
                            onChange={(event) =>
                              setSessionDraft((current) => (current ? { ...current, assistant_name: event.target.value } : current))
                            }
                          />
                        </label>

                        <div className={styles.settingsInfoGrid}>
                          <div className={styles.settingsInfoCard}>
                            <span>Active provider</span>
                            <strong>{activeProviderLabel}</strong>
                          </div>
                          <div className={styles.settingsInfoCard}>
                            <span>Active model</span>
                            <strong>{activeModel}</strong>
                          </div>
                        </div>

                        <label className={styles.settingsField}>
                          <span>Provider</span>
                          <select
                            aria-label="Provider"
                            value={draftProvider}
                            onChange={(event) => {
                              const provider = event.target.value;
                              setSessionDraft((current) =>
                                current
                                  ? {
                                      ...current,
                                      preferred_provider: provider,
                                      preferred_model: providerModel(providerStatus, provider),
                                    }
                                  : current,
                              );
                              setAvailableModels([]);
                              void refreshAvailableModels(provider);
                            }}
                          >
                            {providerOptions.map((provider) => (
                              <option key={provider.id} value={provider.id}>
                                {provider.label}{provider.configured ? '' : ' (unconfigured)'}
                              </option>
                            ))}
                          </select>
                          <div className={styles.settingsHelperText}>
                            Choose the backend provider for new assistant replies.
                          </div>
                        </label>

                        <label className={styles.settingsField}>
                          <span>Model</span>
                          <select
                            aria-label="Model"
                            value={draftModel}
                            onChange={(event) =>
                              setSessionDraft((current) =>
                                current ? { ...current, preferred_model: event.target.value } : current,
                              )
                            }
                            disabled={modelsLoading || selectableModels.length === 0}
                          >
                            {selectableModels.map((modelName) => (
                              <option key={modelName} value={modelName}>
                                {modelName}
                              </option>
                            ))}
                          </select>
                          <div className={styles.settingsHelperText}>
                            {modelsLoading
                              ? `Loading ${draftProviderLabel} models...`
                              : modelsError
                                ? modelsError
                                : `Choose an available ${draftProviderLabel} model. Changes apply when you save settings.`}
                          </div>
                        </label>

                        <label className={styles.settingsField}>
                          <span>Automation mode</span>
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

                        <div className={styles.settingsToggleCard}>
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
                          <div className={styles.settingsHelperText}>
                            Keep outcome-based tuning on for better timing and message ranking.
                          </div>
                        </div>

                        <div className={styles.settingsActionRow}>
                          <button
                            type="button"
                            className={styles.secondaryButton}
                            onClick={() => setSessionDraft(preferences)}
                            disabled={!sessionDraftChanged}
                          >
                            Reset draft
                          </button>
                          <button
                            type="button"
                            className={styles.secondaryButton}
                            onClick={() => {
                              void resetLearning();
                            }}
                          >
                            Reset learning
                          </button>
                          <button
                            type="button"
                            className={styles.primaryButton}
                            disabled={!sessionDraftChanged}
                            onClick={() => {
                              if (!sessionDraft) return;
                              void savePreferences(sessionDraft).then(() => {
                                setLearningInsights(null);
                              });
                            }}
                          >
                            Save settings
                          </button>
                        </div>
                      </div>
                    ) : null}
                  </section>

                  <section className={styles.sidebarCard}>
                    <div className={styles.sidebarHeader}>
                      <div>
                        <div className={styles.threadPanelTitle}>Session snapshot</div>
                        <div className={styles.contextRailMeta}>The active thread and local working state.</div>
                      </div>
                    </div>

                    <div className={styles.settingsInfoGrid}>
                      <div className={styles.settingsInfoCard}>
                        <span>Thread</span>
                        <strong>{session?.title || 'Untitled chat'}</strong>
                      </div>
                      <div className={styles.settingsInfoCard}>
                        <span>Last activity</span>
                        <strong>{formatSessionTimestamp(session?.updated_at || session?.created_at)}</strong>
                      </div>
                      <div className={styles.settingsInfoCard}>
                        <span>Mode</span>
                        <strong>{formatModeLabel(preferences?.assistant_auto_mode)}</strong>
                      </div>
                      <div className={styles.settingsInfoCard}>
                        <span>Attachments</span>
                        <strong>{attachments.length}</strong>
                      </div>
                    </div>
                  </section>
                </div>
              ) : null}
            </div>
          </aside>
        </>
      ) : null}
    </main>
  );
}
