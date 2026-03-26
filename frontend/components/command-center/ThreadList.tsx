'use client';

import { useMemo, useState } from 'react';

import { setManyThreadLabels, setThreadLabel, type CommandCenterThreadLabel } from '@/lib/commandCenterThreads';
import type { AssistantSessionSummary } from '@/types/dashboard';

import styles from './CommandCenter.module.css';

type ThreadFolder = 'all' | 'pinned' | 'client' | 'listing' | 'transaction';

type Props = {
  open: boolean;
  sessions: AssistantSessionSummary[];
  pinnedIds: string[];
  threadLabels: Record<string, CommandCenterThreadLabel>;
  onLabelsChange: (next: Record<string, CommandCenterThreadLabel>) => void;
  onTogglePinned: (sessionId: string) => void;
  activeSessionId?: string | null;
  onOpen: (sessionId: string) => void;
  onNewChat: () => void;
  onRename: (sessionId: string, title: string) => Promise<void>;
  onDelete: (sessionId: string) => Promise<void>;
  onClose: () => void;
};

function formatSessionMeta(session: AssistantSessionSummary) {
  const value = session.updated_at || session.created_at;
  return new Date(value).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

function folderLabel(value: ThreadFolder) {
  if (value === 'all') return 'all';
  if (value === 'pinned') return 'pinned';
  if (value === 'client') return 'clients';
  if (value === 'listing') return 'listings';
  return 'transactions';
}

export default function ThreadList({
  open,
  sessions,
  pinnedIds,
  threadLabels,
  onLabelsChange,
  onTogglePinned,
  activeSessionId,
  onOpen,
  onNewChat,
  onRename,
  onDelete,
  onClose,
}: Props) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState('');
  const [query, setQuery] = useState('');
  const [folder, setFolder] = useState<ThreadFolder>('all');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  const filteredSessions = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    const searched = normalized
      ? sessions.filter((session) =>
          `${session.title || ''} ${session.summary || ''} ${session.route || ''}`.toLowerCase().includes(normalized),
        )
      : sessions;

    const visible = searched.filter((session) => {
      if (folder === 'all') return true;
      if (folder === 'pinned') return pinnedIds.includes(session.id);
      return threadLabels[session.id] === folder;
    });

    return [...visible].sort((left, right) => {
      const leftPinned = pinnedIds.includes(left.id) ? 1 : 0;
      const rightPinned = pinnedIds.includes(right.id) ? 1 : 0;
      if (leftPinned !== rightPinned) return rightPinned - leftPinned;
      return new Date(right.updated_at || right.created_at).getTime() - new Date(left.updated_at || left.created_at).getTime();
    });
  }, [folder, pinnedIds, query, sessions, threadLabels]);

  function toggleSelected(sessionId: string) {
    setSelectedIds((current) => current.includes(sessionId) ? current.filter((id) => id !== sessionId) : [...current, sessionId]);
  }

  function updateSingleLabel(sessionId: string, label: CommandCenterThreadLabel) {
    onLabelsChange(setThreadLabel(sessionId, label));
  }

  async function deleteSelected() {
    for (const sessionId of selectedIds) {
      await onDelete(sessionId);
    }
    setSelectedIds([]);
  }

  return (
    <aside className={`${styles.panel} ${styles.sidebar} ${open ? styles.sidebarOpen : ''}`}>
      <div className={styles.threadHeader}>
        <div className={styles.threadPanelTitle}>Conversations</div>
        <div className={styles.threadHeaderActions}>
          <button type="button" className={styles.iconButton} onClick={onNewChat}>New</button>
          <button type="button" className={`${styles.iconButton} ${styles.mobileOnlyButton}`} onClick={onClose}>Close</button>
        </div>
      </div>

      <div className={styles.threadSearchWrap}>
        <input
          className={styles.threadSearch}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search threads, summaries, or routes"
        />
        {pinnedIds.length ? <div className={styles.threadHint}>Pinned threads stay at the top.</div> : null}
        <div className={styles.threadFolderRow}>
          {(['all', 'pinned', 'client', 'listing', 'transaction'] as ThreadFolder[]).map((value) => (
            <button
              key={value}
              type="button"
              className={`${styles.threadFolderChip} ${folder === value ? styles.threadFolderChipActive : ''}`}
              onClick={() => setFolder(value)}
            >
              {folderLabel(value)}
            </button>
          ))}
        </div>
        {selectedIds.length ? (
          <div className={styles.bulkBar}>
            <span className={styles.bulkLabel}>{selectedIds.length} selected</span>
            <button type="button" className={styles.threadAction} onClick={() => onLabelsChange(setManyThreadLabels(selectedIds, 'client'))}>Set Client</button>
            <button type="button" className={styles.threadAction} onClick={() => onLabelsChange(setManyThreadLabels(selectedIds, 'listing'))}>Set Listing</button>
            <button type="button" className={styles.threadAction} onClick={() => onLabelsChange(setManyThreadLabels(selectedIds, 'transaction'))}>Set Transaction</button>
            <button type="button" className={styles.threadActionDanger} onClick={deleteSelected}>Delete</button>
          </div>
        ) : null}
      </div>

      <div className={styles.threadList}>
        {filteredSessions.length ? filteredSessions.map((session) => (
          <div
            key={session.id}
            className={`${styles.threadButton} ${activeSessionId === session.id ? styles.threadButtonActive : ''}`}
            onClick={() => onOpen(session.id)}
          >
            <div className={styles.threadContent}>
              <div className={styles.threadTopRow}>
                <span className={styles.threadTitle}>
                  {editingId === session.id ? (
                    <input
                      className={styles.threadInput}
                      value={draftTitle}
                      autoFocus
                      onChange={(event) => setDraftTitle(event.target.value)}
                      onClick={(event) => event.stopPropagation()}
                    />
                  ) : (
                    session.title || 'Untitled chat'
                  )}
                </span>
                <span className={styles.threadMeta}>{formatSessionMeta(session)}</span>
              </div>
              
              <div className={styles.threadSelectionRow} onClick={(e) => e.stopPropagation()}>
                <input 
                  type="checkbox" 
                  checked={selectedIds.includes(session.id)} 
                  onChange={() => toggleSelected(session.id)}
                  className={styles.threadCheckbox}
                />
                <select
                  className={styles.threadLabelSelect}
                  value={threadLabels[session.id] || 'general'}
                  onChange={(event) => updateSingleLabel(session.id, event.target.value as CommandCenterThreadLabel)}
                >
                  <option value="general">General</option>
                  <option value="client">Client</option>
                  <option value="listing">Listing</option>
                  <option value="transaction">Transaction</option>
                </select>
              </div>

              <div className={styles.threadBadgeRow}>
                {pinnedIds.includes(session.id) ? <span className={styles.threadPinnedBadge}>Pinned</span> : null}
                <span className={styles.threadLabelBadge}>{threadLabels[session.id] || 'general'}</span>
              </div>

              <div className={styles.threadSummary}>
                {session.summary || session.route || 'Command Center conversation'}
              </div>

              <div className={styles.threadActions} onClick={(e) => e.stopPropagation()}>
                {editingId === session.id ? (
                  <>
                    <button
                      type="button"
                      className={styles.threadAction}
                      onClick={async () => {
                        await onRename(session.id, draftTitle.trim() || 'Untitled chat');
                        setEditingId(null);
                      }}
                    >
                      Save
                    </button>
                    <button type="button" className={styles.threadAction} onClick={() => setEditingId(null)}>Cancel</button>
                  </>
                ) : (
                  <>
                    <button type="button" className={styles.threadAction} onClick={() => onTogglePinned(session.id)}>
                      {pinnedIds.includes(session.id) ? 'Unpin' : 'Pin'}
                    </button>
                    <button
                      type="button"
                      className={styles.threadAction}
                      onClick={() => {
                        setEditingId(session.id);
                        setDraftTitle(session.title || '');
                      }}
                    >
                      Rename
                    </button>
                    <button type="button" className={styles.threadActionDanger} onClick={() => onDelete(session.id)}>Delete</button>
                  </>
                )}
              </div>
            </div>
          </div>
        )) : (
          <div className={styles.statusCard}>
            <div className={styles.threadTitle}>{query ? 'No matching threads' : 'No saved threads yet'}</div>
            <div className={styles.helperText}>
              {query ? 'Try a different thread title, summary, route, or label filter.' : 'Start a new conversation and the Command Center will keep it here for fast resume.'}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
