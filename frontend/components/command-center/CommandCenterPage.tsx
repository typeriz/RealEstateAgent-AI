'use client';

import { useEffect, useState } from 'react';

import { useCommandCenter } from '@/hooks/useCommandCenter';
import { loadPinnedThreads, loadThreadLabels, togglePinnedThread } from '@/lib/commandCenterThreads';

import ChatComposer from './ChatComposer';
import ChatMessageList from './ChatMessageList';
import CommandCenterHeader from './CommandCenterHeader';
import ThreadList from './ThreadList';
import styles from './CommandCenter.module.css';
import { updateJson } from '@/lib/api';
import type { Recommendation } from '@/types/dashboard';

export default function CommandCenterPage() {
  const [threadsOpen, setThreadsOpen] = useState(false);
  const [pinnedIds, setPinnedIds] = useState<string[]>([]);
  const [threadLabels, setThreadLabels] = useState<Record<string, 'general' | 'client' | 'listing' | 'transaction'>>({});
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
    sendMessage,
    runAttachmentAction,
    promptTemplates,
    leadMemory,
    proactiveRecommendations,
    refreshProactiveRecommendations,
  } = useCommandCenter();

  useEffect(() => {
    setPinnedIds(loadPinnedThreads());
    setThreadLabels(loadThreadLabels());
  }, []);

  function toggleCurrentPin() {
    if (!session?.id) return;
    setPinnedIds(togglePinnedThread(session.id));
  }

  async function updateRecommendationState(recommendation: Recommendation, status: 'snoozed' | 'not_relevant' | 'done') {
    await updateJson(`/recommendations/${recommendation.id}/state`, {
      status,
      snooze_hours: status === 'snoozed' ? 6 : undefined,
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
  }

  return (
    <main className={styles.page}>
      <CommandCenterHeader
        status={providerStatus}
        preferences={preferences}
        session={session}
        onNewChat={startNewChat}
        onSavePreferences={savePreferences}
        onOpenThreads={() => setThreadsOpen(true)}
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

        <section className={`${styles.panel} ${styles.mainPanel}`}>
          {(leadMemory || proactiveRecommendations.length) ? (
            <details className={styles.contextDetails}>
              <summary className={styles.contextSummary}>
                <div>
                  <div className={styles.sectionLabel}>Context</div>
                  <strong>{leadMemory ? leadMemory.name : 'Assistant guidance'}</strong>
                </div>
                <span className={styles.inlineMetaChip}>
                  {leadMemory ? `${leadMemory.stage.replace(/_/g, ' ')} · ${leadMemory.heat_score}` : `${proactiveRecommendations.length} suggestions`}
                </span>
              </summary>
              <div className={styles.contextDetailsBody}>
                {leadMemory ? (
                  <section className={styles.contextMemoryCard}>
                    <div className={styles.contextMemoryGrid}>
                      <div><span>Timeline</span><strong>{leadMemory.qualification_summary.timeline || 'Unknown'}</strong></div>
                      <div><span>Financing</span><strong>{leadMemory.qualification_summary.financing_status || 'Unknown'}</strong></div>
                      <div><span>Next Move</span><strong>{leadMemory.next_best_action || 'Review context'}</strong></div>
                    </div>
                    <div className={styles.contextMemorySummary}>{leadMemory.ai_summary}</div>
                  </section>
                ) : null}
                {proactiveRecommendations.length ? (
                  <section className={styles.proactiveFeed}>
                    <div className={styles.proactiveFeedList}>
                      {proactiveRecommendations.slice(0, 2).map((recommendation) => (
                        <article key={recommendation.id} className={styles.proactiveFeedCard}>
                          <div className={styles.proactiveFeedText}>
                            <strong>{recommendation.title}</strong>
                            <p>{recommendation.reason}</p>
                          </div>
                          <div className={styles.actionButtons}>
                            {recommendation.suggested_prompt ? (
                              <button type="button" className={styles.secondaryButton} onClick={() => setComposerValue(recommendation.suggested_prompt || '')}>
                                Use Prompt
                              </button>
                            ) : null}
                            {recommendation.action_path ? (
                              <a className={styles.primaryButton} href={recommendation.action_path}>
                                {recommendation.cta_label || 'Open'}
                              </a>
                            ) : null}
                            <button type="button" className={styles.secondaryButton} onClick={() => updateRecommendationState(recommendation, 'snoozed')}>
                              Snooze
                            </button>
                          </div>
                        </article>
                      ))}
                    </div>
                  </section>
                ) : null}
              </div>
            </details>
          ) : null}
          <ChatMessageList
            messages={messages}
            messagesRef={messagesRef}
            onPromptSelect={setComposerValue}
            onConfirmAction={confirmAction}
            onAttachmentPrompt={runAttachmentAction}
          />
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
        </section>
      </section>
    </main>
  );
}
