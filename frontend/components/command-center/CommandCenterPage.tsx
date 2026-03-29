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
import ContextBar from './ContextBar';
import IntelligenceDrawer from './IntelligenceDrawer';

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
    pushMessage,
    pushMessages,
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
          <div className={styles.chatLayoutBody}>
            <section className={`${styles.panel} ${styles.chatPanel}`}>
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
              <ChatMessageList
                messages={messages}
                messagesRef={messagesRef}
                onPromptSelect={setComposerValue}
                onConfirmAction={confirmAction}
                onAttachmentPrompt={runAttachmentAction}
              />
            </section>
            <aside className={styles.intelligenceAside}>
              <IntelligenceDrawer 
                sessionId={session?.id}
                lead={leadMemory}
                recommendations={proactiveRecommendations}
                onApplyPrompt={setComposerValue}
                onUpdateRecommendation={updateRecommendationState}
                onActionPrepared={pushMessage}
                onBulkActionsPrepared={pushMessages}
              />
            </aside>
          </div>
          <ContextBar
            pills={[
              ...(leadMemory ? [{ id: 'lead', label: 'Lead', value: leadMemory.name, type: 'lead' as const, active: true }] : []),
              { id: 'mode', label: 'Mode', value: 'Command Console', type: 'mode' as const, active: true },
              { id: 'ollama', label: 'AI Status', value: `Local Ready (${providerStatus?.selected_model || 'Ollama'})`, type: 'status' as const, active: true },
            ]}
          />
        </div>
      </section>
      <CommandCenterHeader
        compact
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
    </main>
  );
}
