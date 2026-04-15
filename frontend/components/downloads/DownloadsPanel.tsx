'use client';

import { formatDateTimeValue, getClientLocale } from '@/lib/locale';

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
  document_id?: string | null;
  tc_ingest_status?: 'not_requested' | 'ready' | 'unsupported' | 'failed' | null;
  tags?: string[];
  assistant_accessible: boolean;
  created_at?: string | null;
  updated_at?: string | null;
  metadata_url: string;
  file_url: string;
  app_url: string;
};

export type DownloadPreviewKind = 'pdf' | 'image' | 'text' | 'csv' | 'unsupported';

export type DownloadPreviewState = {
  itemId: string | null;
  kind: DownloadPreviewKind | null;
  status: 'idle' | 'loading' | 'ready' | 'error' | 'unsupported';
  blobUrl?: string | null;
  textContent?: string | null;
  csvRows?: string[][] | null;
  error?: string | null;
};

type DownloadsPanelProps = {
  items: ManagedDownloadItem[];
  selectedId: string | null;
  loading?: boolean;
  error?: string | null;
  search: string;
  category: string;
  sort: 'newest' | 'oldest';
  preview: DownloadPreviewState;
  onSearchChange: (value: string) => void;
  onCategoryChange: (value: string) => void;
  onSortChange: (value: 'newest' | 'oldest') => void;
  onSelect: (downloadId: string, item: ManagedDownloadItem) => void;
  onPreview: (item: ManagedDownloadItem) => void;
  onOpenExternal: (item: ManagedDownloadItem) => void;
  onDownload: (item: ManagedDownloadItem) => void;
  onAttach: (item: ManagedDownloadItem) => void;
  onCopyLink: (item: ManagedDownloadItem) => void;
  onAskAssistant: (item: ManagedDownloadItem) => void;
  onCopyAssistantPrompt: (item: ManagedDownloadItem) => void;
  onFindSimilar: (item: ManagedDownloadItem) => void;
  onLinkToLead: (item: ManagedDownloadItem) => void;
  onDelete: (item: ManagedDownloadItem) => void;
  relatedHref?: string | null;
  onOpenRelated?: () => void;
};

const CATEGORY_OPTIONS = ['all', 'document', 'pdf', 'csv', 'image', 'spreadsheet', 'report'];

function formatFileSize(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(value?: string | null) {
  if (!value) return 'Unknown date';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Unknown date';
  return formatDateTimeValue(date, getClientLocale(), {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }) || 'Unknown date';
}

function tcStatusLabel(item: ManagedDownloadItem) {
  const status = item.tc_ingest_status || 'not_requested';
  if (status === 'ready') return 'TC ready';
  if (status === 'unsupported') return 'TC shelf-only';
  if (status === 'failed') return 'TC retry needed';
  return 'TC not linked';
}

function tcStatusSummary(item: ManagedDownloadItem) {
  const status = item.tc_ingest_status || 'not_requested';
  if (status === 'ready' && item.related_entity_type === 'lead') {
    return 'TC-ready document linked to lead.';
  }
  if (status === 'unsupported' && item.related_entity_type === 'lead') {
    return 'Stored in Downloads and linked to lead, but TC cannot analyze this file type yet.';
  }
  if (status === 'failed' && item.related_entity_type === 'lead') {
    return 'Stored in Downloads and linked to lead, but TC ingestion failed.';
  }
  if (item.assistant_accessible) {
    return 'Assistant-ready artifact that can be reused in chat and email workflows.';
  }
  return 'Stored artifact.';
}

export default function DownloadsPanel({
  items,
  selectedId,
  loading,
  error,
  search,
  category,
  sort,
  preview,
  onSearchChange,
  onCategoryChange,
  onSortChange,
  onSelect,
  onPreview,
  onOpenExternal,
  onDownload,
  onAttach,
  onCopyLink,
  onAskAssistant,
  onCopyAssistantPrompt,
  onFindSimilar,
  onLinkToLead,
  onDelete,
  relatedHref,
  onOpenRelated,
}: DownloadsPanelProps) {
  const selected = items.find((item) => item.id === selectedId) || items[0] || null;
  const isPreviewingSelected = selected ? preview.itemId === selected.id : false;

  function renderPreview() {
    if (!selected) return null;

    if (!isPreviewingSelected || preview.status === 'idle') {
      return (
        <div className={styles.previewEmpty}>
          Click <strong>Preview</strong> to inspect this file without leaving the downloads shelf.
        </div>
      );
    }

    if (preview.status === 'loading') {
      return <div className={styles.previewLoading}>Loading file preview...</div>;
    }

    if (preview.status === 'error') {
      return <div className={styles.previewError}>Preview unavailable: {preview.error || 'Unable to load this file.'}</div>;
    }

    if (preview.status === 'unsupported' || preview.kind === 'unsupported') {
      return (
        <div className={styles.previewEmpty}>
          Preview not available for this file type. Use <strong>Open in New Tab</strong> or <strong>Download</strong> instead.
        </div>
      );
    }

    if (preview.kind === 'pdf' && preview.blobUrl) {
      return <iframe title={`${selected.filename} preview`} className={styles.previewFrame} src={preview.blobUrl} />;
    }

    if (preview.kind === 'image' && preview.blobUrl) {
      return (
        <div className={styles.imagePreviewViewport}>
          <img className={styles.imagePreview} src={preview.blobUrl} alt={`${selected.filename} preview`} />
        </div>
      );
    }

    if (preview.kind === 'csv') {
      if (preview.csvRows?.length) {
        const [header, ...rows] = preview.csvRows;
        return (
          <div className={styles.tableWrap}>
            <table className={styles.previewTable}>
              <thead>
                <tr>
                  {header.map((cell, index) => <th key={`${selected.id}-head-${index}`}>{cell}</th>)}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, rowIndex) => (
                  <tr key={`${selected.id}-row-${rowIndex}`}>
                    {header.map((_, cellIndex) => <td key={`${selected.id}-cell-${rowIndex}-${cellIndex}`}>{row[cellIndex] || ''}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      }
      return <pre className={styles.textPreview}>{preview.textContent || 'No previewable content found.'}</pre>;
    }

    if (preview.kind === 'text') {
      return <pre className={styles.textPreview}>{preview.textContent || 'No previewable content found.'}</pre>;
    }

    return (
      <div className={styles.previewEmpty}>
        Preview not available for this file. Use <strong>Open in New Tab</strong> or <strong>Download</strong>.
      </div>
    );
  }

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
              onClick={() => onSelect(item.id, item)}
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
            <div className={styles.detailTop}>
              <div className={styles.detailHeader}>
                <div className={styles.eyebrow}>Managed Download</div>
                <h2 className={styles.title}>{selected.filename}</h2>
                <div className={styles.detailText}>
                  {tcStatusSummary(selected)}
                </div>
              </div>

              <div className={styles.visibilityRow}>
                <span className={styles.badge}>{selected.assistant_accessible ? 'assistant ready' : 'stored only'}</span>
                <span className={styles.metaPill}>{tcStatusLabel(selected)}</span>
                {selected.original_filename ? <span className={styles.metaPill}>Original: {selected.original_filename}</span> : null}
                {selected.related_entity_type && selected.related_entity_id != null ? (
                  <span className={styles.metaPill}>{selected.related_entity_type} #{selected.related_entity_id}</span>
                ) : null}
                {selected.tags?.length ? selected.tags.map((tag) => <span key={tag} className={styles.metaPill}>{tag}</span>) : null}
              </div>

              <div className={styles.detailFactsRow}>
                <div className={styles.factPill}>
                  <span>Type</span>
                  <strong>{selected.category}</strong>
                </div>
                <div className={styles.factPill}>
                  <span>Size</span>
                  <strong>{formatFileSize(selected.file_size)}</strong>
                </div>
                <div className={styles.factPill}>
                  <span>Created</span>
                  <strong>{formatDate(selected.created_at)}</strong>
                </div>
                <div className={styles.factPill}>
                  <span>Source</span>
                  <strong>{selected.source_label.replace(/_/g, ' ')}</strong>
                </div>
              </div>
            </div>

            <div className={styles.actionCluster}>
              <div className={styles.actionPrimaryRow}>
                <button type="button" className={styles.primaryButton} onClick={() => onPreview(selected)}>Preview</button>
                <button type="button" className={styles.secondaryButton} onClick={() => onDownload(selected)}>Download</button>
                <button type="button" className={styles.secondaryButton} onClick={() => onOpenExternal(selected)}>Open in New Tab</button>
              </div>

              <div className={styles.actionSecondaryRow}>
                <button type="button" className={styles.tertiaryButton} onClick={() => onAttach(selected)}>Attach to Email</button>
                <button type="button" className={styles.tertiaryButton} onClick={() => onCopyLink(selected)}>Copy Link</button>
                <button type="button" className={styles.tertiaryButton} onClick={() => onLinkToLead(selected)}>Link to Lead / TC</button>
                {relatedHref && onOpenRelated ? (
                  <button type="button" className={styles.tertiaryButton} onClick={onOpenRelated}>Open Related</button>
                ) : null}
                <button type="button" className={styles.tertiaryDangerButton} onClick={() => onDelete(selected)}>Delete</button>
              </div>
            </div>

            <div className={styles.previewCard}>
              <div className={styles.previewHeader}>
                <strong>File Preview</strong>
                <span className={styles.previewMeta}>
                  {isPreviewingSelected && preview.kind && preview.kind !== 'unsupported' ? `${preview.kind} preview` : 'In-app viewer'}
                </span>
              </div>
              {renderPreview()}
            </div>

            <div className={styles.helperCard}>
              <strong>Reuse this artifact</strong>
              <div className={styles.detailMeta}>
                Keep this file in circulation without hunting through storage or re-uploading it.
              </div>
              <div className={styles.actionRow}>
                <button type="button" className={styles.secondaryButton} onClick={() => onAskAssistant(selected)}>Ask Assistant to Review</button>
                <button type="button" className={styles.secondaryButton} onClick={() => onFindSimilar(selected)}>Find Similar Files</button>
                <button type="button" className={styles.secondaryButton} onClick={() => onCopyAssistantPrompt(selected)}>Copy Review Prompt</button>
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
