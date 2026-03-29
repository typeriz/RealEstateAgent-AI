'use client';

import { useEffect, useState } from 'react';

import { useCommandCenter } from '@/hooks/useCommandCenter';
import { loadPinnedThreads, loadThreadLabels, togglePinnedThread } from '@/lib/commandCenterThreads';

import ChatComposer from './ChatComposer';
import ChatMessageList from './ChatMessageList';
import CommandCenterHeader from './CommandCenterHeader';
import ThreadList from './ThreadList';
import styles from './CommandCenter.module.css';
import ContextBar from './ContextBar';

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
  } = useCommandCenter();

  useEffect(() => {
    setPinnedIds(loadPinnedThreads());
    setThreadLabels(loadThreadLabels());
  }, []);

  function toggleCurrentPin() {
    if (!session?.id) return;
    setPinnedIds(togglePinnedThread(session.id));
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
