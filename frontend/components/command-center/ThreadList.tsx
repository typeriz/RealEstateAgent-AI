'use client';

import { useEffect, useMemo, useState } from 'react';

import VirtualList from '@/components/ui/VirtualList';
import { setManyThreadLabels, setThreadLabel, type CommandCenterThreadLabel } from '@/lib/commandCenterThreads';
import { dateSortValue, formatDateValue } from '@/lib/dates';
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

const FOLDERS: ThreadFolder[] = ['all', 'pinned', 'client', 'listing', 'transaction'];

function formatSessionMeta(session: AssistantSessionSummary) {
  const value = session.updated_at || session.created_at;
  if (!value) return 'Recent';
  return formatDateValue(value, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) || 'Recent';
}

function folderLabel(value: ThreadFolder) {
  if (value === 'all') return 'All';
  if (value === 'pinned') return 'Pinned';
  if (value === 'client') return 'Clients';
  if (value === 'listing') return 'Listings';
  return 'Transactions';
}

function labelOptions(): CommandCenterThreadLabel[] {
  return ['general', 'client', 'listing', 'transaction'];
}

function labelText(value: CommandCenterThreadLabel) {
  if (value === 'general') return 'General';
  if (value === 'client') return 'Client';
  if (value === 'listing') return 'Listing';
  return 'Transaction';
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
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null);
  const [selectionMode, setSelectionMode] = useState(false);

  const folderCounts = useMemo(() => {
    return {
      all: sessions.length,
      pinned: sessions.filter((session) => pinnedIds.includes(session.id)).length,
      client: sessions.filter((session) => threadLabels[session.id] === 'client').length,
      listing: sessions.filter((session) => threadLabels[session.id] === 'listing').length,
      transaction: sessions.filter((session) => threadLabels[session.id] === 'transaction').length,
    } satisfies Record<ThreadFolder, number>;
  }, [pinnedIds, sessions, threadLabels]);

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
      return dateSortValue(right.updated_at || right.created_at) - dateSortValue(left.updated_at || left.created_at);
    });
  }, [folder, pinnedIds, query, sessions, threadLabels]);

  useEffect(() => {
    if (!selectionMode) {
      setSelectedIds([]);
    }
  }, [selectionMode]);

  useEffect(() => {
    if (!menuOpenId) return;
    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target;
      if (target instanceof Element && target.closest(`[data-thread-root="${menuOpenId}"]`)) {
        return;
      }
      setMenuOpenId(null);
      setEditingId(null);
    };
    document.addEventListener('pointerdown', handlePointerDown);
    return () => document.removeEventListener('pointerdown', handlePointerDown);
  }, [menuOpenId]);

  function toggleSelected(sessionId: string) {
    setSelectedIds((current) => (current.includes(sessionId) ? current.filter((id) => id !== sessionId) : [...current, sessionId]));
  }

  function updateSingleLabel(sessionId: string, label: CommandCenterThreadLabel) {
    onLabelsChange(setThreadLabel(sessionId, label));
  }

  async function deleteSelected() {
    for (const sessionId of selectedIds) {
      await onDelete(sessionId);
    }
    setSelectedIds([]);
    setSelectionMode(false);
  }

  function openThread(sessionId: string) {
    setMenuOpenId(null);
    setEditingId(null);
    onOpen(sessionId);
  }

  return (
    <aside className={`${styles.panel} ${styles.sidebar} ${open ? styles.sidebarOpen : ''}`}>
      <div className={styles.threadHeader}>
        <div className={styles.threadHeaderIntro}>
          <div className={styles.threadPanelTitle}>Threads</div>
          <div className={styles.threadHeaderMetaRow}>
            <span className={styles.drawerStatPill}>{sessions.length} conversations</span>
            <span className={styles.drawerStatPill}>{filteredSessions.length} visible</span>
          </div>
        </div>
        <div className={styles.threadHeaderActions}>
          <button
            type="button"
            className={styles.iconButton}
            onClick={() => {
              setSelectionMode((current) => !current);
              setMenuOpenId(null);
              setEditingId(null);
            }}
          >
            {selectionMode ? 'Done' : 'Select'}
          </button>
          <button type="button" className={styles.iconButton} onClick={onNewChat}>
            New Chat
          </button>
          <button type="button" className={`${styles.iconButton} ${styles.mobileOnlyButton}`} onClick={onClose}>
            Close
          </button>
        </div>
      </div>

      <div className={styles.threadSearchWrap}>
        <input
          aria-label="Search threads"
          name="thread_search"
          className={styles.threadSearch}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search threads…"
        />
        <div className={styles.threadSearchMeta}>
          <span className={styles.threadHeaderMeta}>
            {query || folder !== 'all'
              ? `${filteredSessions.length} filtered from ${sessions.length}`
              : `${filteredSessions.length} visible`}
          </span>
          {(query || folder !== 'all') ? (
            <button
              type="button"
              className={styles.inlineButton}
              onClick={() => {
                setQuery('');
                setFolder('all');
              }}
            >
              Clear filters
            </button>
          ) : null}
        </div>
        <div className={styles.threadFolderRow}>
          {FOLDERS.map((value) => (
            <button
              key={value}
              type="button"
              className={`${styles.threadFolderChip} ${folder === value ? styles.threadFolderChipActive : ''}`}
              onClick={() => setFolder(value)}
            >
              <span>{folderLabel(value)}</span>
              <span className={styles.threadFolderCount}>{folderCounts[value]}</span>
            </button>
          ))}
        </div>

        {selectionMode && selectedIds.length ? (
          <div className={styles.bulkBar}>
            <span className={styles.bulkLabel}>{selectedIds.length} selected</span>
            <button type="button" className={styles.threadAction} onClick={() => onLabelsChange(setManyThreadLabels(selectedIds, 'client'))}>
              Set Client
            </button>
            <button type="button" className={styles.threadAction} onClick={() => onLabelsChange(setManyThreadLabels(selectedIds, 'listing'))}>
              Set Listing
            </button>
            <button
              type="button"
              className={styles.threadAction}
              onClick={() => onLabelsChange(setManyThreadLabels(selectedIds, 'transaction'))}
            >
              Set Transaction
            </button>
            <button type="button" className={styles.threadActionDanger} onClick={deleteSelected}>
              Delete
            </button>
          </div>
        ) : null}
      </div>

      <VirtualList
        items={filteredSessions}
        getKey={(session) => session.id}
        estimateItemHeight={136}
        gap={14}
        className={styles.threadList}
        emptyState={<div className={styles.threadEmptyState}>No conversations match this filter.</div>}
        renderItem={(session) => {
            const active = activeSessionId === session.id;
            const label = threadLabels[session.id] || 'general';
            const summary = session.summary || session.route || 'Assistant conversation';
            const sessionMeta = formatSessionMeta(session);
            const showMeta = sessionMeta !== 'Recent';

            return (
              <div
                key={session.id}
                className={`${styles.threadButton} ${active ? styles.threadButtonActive : ''}`}
                data-thread-root={session.id}
              >
                <div className={styles.threadTopRow}>
                  {selectionMode ? (
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(session.id)}
                      onChange={() => toggleSelected(session.id)}
                      className={styles.threadCheckbox}
                      aria-label={`Select ${session.title || 'Untitled chat'}`}
                    />
                  ) : null}

                  <button
                    type="button"
                    className={styles.threadRowOpen}
                    aria-label={session.title || 'Untitled chat'}
                    onClick={() => {
                      if (!selectionMode && active) {
                        setMenuOpenId((current) => (current === session.id ? null : session.id));
                        return;
                      }
                      openThread(session.id);
                    }}
                  >
                    <div className={styles.threadContent}>
                      <div className={styles.threadTitleRow}>
                        <span className={styles.threadTitle}>{session.title || 'Untitled chat'}</span>
                      </div>
                      <div className={styles.threadSummary}>{summary}</div>
                      <div className={styles.threadBadgeRow}>
                        {active ? (
                          <span className={styles.threadActiveBadge}>Active</span>
                        ) : null}
                        {pinnedIds.includes(session.id) ? (
                          <span className={styles.threadPinnedBadge}>Pinned</span>
                        ) : null}
                        {label !== 'general' ? (
                          <span className={styles.threadLabelBadge}>{labelText(label)}</span>
                        ) : null}
                        {showMeta ? <span className={styles.threadMetaBadge}>{sessionMeta}</span> : null}
                      </div>
                    </div>
                  </button>

                  {!selectionMode ? (
                    <button
                      type="button"
                      className={styles.threadUtilityButton}
                      aria-label={`Thread options for ${session.title || 'Untitled chat'}`}
                      onClick={(event) => {
                        event.stopPropagation();
                        setEditingId(null);
                        setMenuOpenId((current) => (current === session.id ? null : session.id));
                      }}
                    >
                      …
                    </button>
                  ) : null}
                </div>

                {menuOpenId === session.id ? (
                  <div className={styles.threadMenuBubble} onClick={(event) => event.stopPropagation()}>
                    {editingId === session.id ? (
                      <>
                        <input
                          aria-label="Thread title"
                          className={styles.threadMenuInput}
                          name="thread_title"
                          value={draftTitle}
                          autoFocus
                          onChange={(event) => setDraftTitle(event.target.value)}
                        />
                        <div className={styles.threadMenuActions}>
                          <button
                            type="button"
                            className={styles.threadAction}
                            onClick={async () => {
                              await onRename(session.id, draftTitle.trim() || 'Untitled chat');
                              setEditingId(null);
                              setMenuOpenId(null);
                            }}
                          >
                            Save
                          </button>
                          <button type="button" className={styles.threadAction} onClick={() => setEditingId(null)}>
                            Cancel
                          </button>
                        </div>
                      </>
                    ) : (
                      <>
                        <div className={styles.threadMenuMeta}>Thread details</div>
                        <div className={styles.threadMenuSubmeta}>Updated {sessionMeta}</div>
                        <div className={styles.threadMenuSectionLabel}>Type</div>
                        <div className={styles.threadMenuLabelRow}>
                          {labelOptions().map((value) => (
                            <button
                              key={value}
                              type="button"
                              className={`${styles.threadMenuLabelButton} ${label === value ? styles.threadMenuLabelButtonActive : ''}`}
                              onClick={() => updateSingleLabel(session.id, value)}
                            >
                              {labelText(value)}
                            </button>
                          ))}
                        </div>
                        <div className={styles.threadMenuActions}>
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
                          <button
                            type="button"
                            className={`${styles.threadActionDanger} ${styles.threadActionFull}`}
                            onClick={async () => {
                              await onDelete(session.id);
                              setMenuOpenId(null);
                              setEditingId(null);
                            }}
                          >
                            Delete
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                ) : null}
              </div>
            );
          }}
      />
    </aside>
  );
}
