'use client';

import styles from './DownloadsPanel.module.css';

export type ManagedDownloadItem = {
  id: string;
  filename: string;
  original_filename?: string | null;
  mime_type: string;
  file_size: number;
  category: string;
  source_label: string;
  created_by?: string | null;
  related_entity_type?: string | null;
  related_entity_id?: number | null;
  tags?: string[];
  assistant_accessible: boolean;
  created_at?: string | null;
  updated_at?: string | null;
  metadata_url: string;
  file_url: string;
  app_url: string;
};

type DownloadsPanelProps = {
  items: ManagedDownloadItem[];
  selectedId: string | null;
  loading?: boolean;
  error?: string | null;
  search: string;
  category: string;
  sort: 'newest' | 'oldest';
  onSearchChange: (value: string) => void;
  onCategoryChange: (value: string) => void;
  onSortChange: (value: 'newest' | 'oldest') => void;
  onSelect: (downloadId: string) => void;
  onOpen: (item: ManagedDownloadItem) => void;
  onDownload: (item: ManagedDownloadItem) => void;
  onAttach: (item: ManagedDownloadItem) => void;
  onCopyLink: (item: ManagedDownloadItem) => void;
  onDelete: (item: ManagedDownloadItem) => void;
  relatedHref?: string | null;
  onOpenRelated?: () => void;
};

const CATEGORY_OPTIONS = ['all', 'spreadsheet', 'pdf', 'csv', 'report', 'image'];

function formatFileSize(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(value?: string | null) {
  if (!value) return 'Unknown date';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Unknown date';
  return date.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

export default function DownloadsPanel({
  items,
  selectedId,
  loading,
  error,
  search,
  category,
  sort,
  onSearchChange,
  onCategoryChange,
  onSortChange,
  onSelect,
  onOpen,
  onDownload,
  onAttach,
  onCopyLink,
  onDelete,
  relatedHref,
  onOpenRelated,
}: DownloadsPanelProps) {
  const selected = items.find((item) => item.id === selectedId) || items[0] || null;

  return (
    <section className={styles.shell}>
      <div className={styles.column}>
        <div className={styles.controls}>
          <div className={styles.searchRow}>
            <input
              className={styles.search}
              value={search}
              onChange={(event) => onSearchChange(event.target.value)}
              placeholder="Search by filename"
              aria-label="Search downloads"
            />
            <select className={styles.select} value={sort} onChange={(event) => onSortChange(event.target.value as 'newest' | 'oldest')} aria-label="Sort downloads">
              <option value="newest">Newest</option>
              <option value="oldest">Oldest</option>
            </select>
          </div>
          <div className={styles.chips}>
            {CATEGORY_OPTIONS.map((option) => (
              <button
                key={option}
                type="button"
                className={`${styles.chip} ${category === option ? styles.chipActive : ''}`}
                onClick={() => onCategoryChange(option)}
              >
                {option === 'all' ? 'All files' : option}
              </button>
            ))}
          </div>
        </div>

        <div className={styles.list}>
          {loading ? <div className={styles.empty}>Loading downloads…</div> : null}
          {!loading && error ? <div className={styles.empty}>Downloads unavailable: {error}</div> : null}
          {!loading && !error && !items.length ? <div className={styles.empty}>No files match the current filters yet.</div> : null}
          {!loading && !error ? items.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`${styles.row} ${selected?.id === item.id ? styles.rowActive : ''}`}
              onClick={() => onSelect(item.id)}
            >
              <div className={styles.rowTop}>
                <div className={styles.name}>{item.filename}</div>
                <span className={styles.badge}>{item.category}</span>
              </div>
              <div className={styles.metaLine}>
                <span className={styles.meta}>{formatFileSize(item.file_size)}</span>
                <span className={styles.meta}>{formatDate(item.created_at)}</span>
              </div>
              <div className={styles.meta}>Source: {item.source_label.replace(/_/g, ' ')}</div>
            </button>
          )) : null}
        </div>
      </div>

      <div className={styles.column}>
        {selected ? (
          <>
            <div className={styles.detailHeader}>
              <div className={styles.eyebrow}>Managed Download</div>
              <h2 className={styles.title}>{selected.filename}</h2>
              <div className={styles.detailText}>
                {selected.assistant_accessible ? 'Assistant-ready artifact that can be reused in chat and email workflows.' : 'Stored artifact.'}
              </div>
            </div>

            <div className={styles.detailGrid}>
              <div className={styles.stat}>
                <span>Type</span>
                <strong>{selected.category}</strong>
              </div>
              <div className={styles.stat}>
                <span>Size</span>
                <strong>{formatFileSize(selected.file_size)}</strong>
              </div>
              <div className={styles.stat}>
                <span>Created</span>
                <strong>{formatDate(selected.created_at)}</strong>
              </div>
              <div className={styles.stat}>
                <span>Source</span>
                <strong>{selected.source_label.replace(/_/g, ' ')}</strong>
              </div>
            </div>

            <div className={styles.actionRow}>
              <button type="button" className={styles.primaryButton} onClick={() => onOpen(selected)}>Open</button>
              <button type="button" className={styles.secondaryButton} onClick={() => onDownload(selected)}>Download</button>
              <button type="button" className={styles.secondaryButton} onClick={() => onAttach(selected)}>Attach to Email</button>
              <button type="button" className={styles.secondaryButton} onClick={() => onCopyLink(selected)}>Copy Link</button>
              {relatedHref && onOpenRelated ? (
                <button type="button" className={styles.secondaryButton} onClick={onOpenRelated}>Open Related</button>
              ) : null}
              <button type="button" className={styles.dangerButton} onClick={() => onDelete(selected)}>Delete</button>
            </div>

            <div className={styles.helperCard}>
              <strong>Operational use</strong>
              <div className={styles.detailMeta}>
                Ask the assistant to reference this file, attach it to a draft, or find similar exports from the same workflow.
              </div>
            </div>
          </>
        ) : (
          <div className={styles.empty}>Select a file to inspect and reuse it.</div>
        )}
      </div>
    </section>
  );
}
