'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';

import DownloadsPanel, { type DownloadPreviewKind, type DownloadPreviewState, type ManagedDownloadItem } from '@/components/downloads/DownloadsPanel';
import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { downloadBlobFile, fetchBlob, fetchJson, openBlobFile, sendJson } from '@/lib/api';

import styles from './page.module.css';

type DownloadsResponse = { items: ManagedDownloadItem[] };
type MailDraft = { id: string };
type PreviewState = DownloadPreviewState;

type DownloadUrlState = {
  downloadId: string | null;
  previewRequested: boolean;
};

function createEmptyPreview(): PreviewState {
  return {
    itemId: null,
    kind: null,
    status: 'idle',
    blobUrl: null,
    textContent: null,
    csvRows: null,
    error: null,
  };
}

const EMPTY_PREVIEW: PreviewState = createEmptyPreview();

function readDownloadUrlState(): DownloadUrlState {
  if (typeof window === 'undefined') {
    return { downloadId: null, previewRequested: false };
  }
  const params = new URLSearchParams(window.location.search);
  return {
    downloadId: params.get('download'),
    previewRequested: params.get('preview') === '1',
  };
}

function replaceDownloadUrlState(downloadId: string | null, previewRequested: boolean) {
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  if (downloadId) {
    url.searchParams.set('download', downloadId);
  } else {
    url.searchParams.delete('download');
  }
  if (previewRequested) {
    url.searchParams.set('preview', '1');
  } else {
    url.searchParams.delete('preview');
  }
  window.history.replaceState(window.history.state, '', `${url.pathname}${url.search}${url.hash}`);
}

function getExtension(filename: string) {
  const parts = filename.split('.');
  return parts.length > 1 ? parts[parts.length - 1].toLowerCase() : '';
}

function resolvePreviewKind(item: ManagedDownloadItem): DownloadPreviewKind {
  const mimeType = (item.mime_type || '').toLowerCase();
  const extension = getExtension(item.filename);

  if (mimeType === 'application/pdf' || item.category === 'pdf' || extension === 'pdf') return 'pdf';
  if (mimeType.startsWith('image/') || item.category === 'image') return 'image';
  if (mimeType.includes('csv') || item.category === 'csv' || extension === 'csv') return 'csv';
  if (
    mimeType.startsWith('text/') ||
    item.category === 'document' ||
    ['txt', 'md', 'markdown', 'rtf'].includes(extension)
  ) {
    return 'text';
  }
  return 'unsupported';
}

function normalizeTextContent(text: string) {
  return text.replace(/^\uFEFF/, '');
}

function parseCsvText(value: string): string[][] {
  const text = normalizeTextContent(value);
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = '';
  let inQuotes = false;

  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    const next = text[index + 1];

    if (char === '"') {
      if (inQuotes && next === '"') {
        cell += '"';
        index += 1;
      } else {
        inQuotes = !inQuotes;
      }
      continue;
    }

    if (char === ',' && !inQuotes) {
      row.push(cell);
      cell = '';
      continue;
    }

    if ((char === '\n' || char === '\r') && !inQuotes) {
      if (char === '\r' && next === '\n') index += 1;
      row.push(cell);
      if (row.some((entry) => entry.length > 0)) {
        rows.push(row);
      }
      row = [];
      cell = '';
      continue;
    }

    cell += char;
  }

  row.push(cell);
  if (row.some((entry) => entry.length > 0)) {
    rows.push(row);
  }

  return rows;
}

function openAssistantContext(prompt: string, context?: Record<string, unknown>) {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt, context: context || { route: '/downloads' } } }));
}

function buildReviewPrompt(item: ManagedDownloadItem) {
  return `Review managed download ${item.id}`;
}

function buildSimilarPrompt(item: ManagedDownloadItem) {
  return `Find downloads related to ${item.filename}`;
}

function relatedHrefForItem(item: ManagedDownloadItem | null) {
  if (!item?.related_entity_type || item.related_entity_id == null) return null;
  if (item.related_entity_type === 'lead') return `/leads/${item.related_entity_id}`;
  if (item.related_entity_type === 'listing') return `/listings/${item.related_entity_id}`;
  if (item.related_entity_type === 'pipeline') return '/pipeline';
  return null;
}

export default function DownloadsPage() {
  const router = useRouter();
  const [items, setItems] = useState<ManagedDownloadItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [sort, setSort] = useState<'newest' | 'oldest'>('newest');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [preview, setPreview] = useState<PreviewState>(createEmptyPreview);
  const [urlPreviewRequested, setUrlPreviewRequested] = useState(false);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const previewUrlRef = useRef<string | null>(null);
  const previewRequestRef = useRef(0);
  const assistantReadyCount = useMemo(() => items.filter((item) => item.assistant_accessible).length, [items]);

  function clearPreviewUrl(url?: string | null) {
    const targetUrl = url || previewUrlRef.current;
    if (targetUrl) {
      window.URL.revokeObjectURL(targetUrl);
    }
    if (!url || previewUrlRef.current === url) {
      previewUrlRef.current = null;
    }
  }

  function resetPreview() {
    previewRequestRef.current += 1;
    clearPreviewUrl();
    setPreview(createEmptyPreview());
  }

  async function loadDownloads(currentSearch: string, currentCategory: string, currentSort: 'newest' | 'oldest') {
    setLoading(true);
    try {
      const query = new URLSearchParams();
      if (currentSearch.trim()) query.set('q', currentSearch.trim());
      if (currentCategory !== 'all') query.set('category', currentCategory);
      query.set('sort', currentSort);
      const payload = await fetchJson<DownloadsResponse>(`/downloads?${query.toString()}`);
      setItems(payload.items);
      setError(null);
      setSelectedId((currentSelectedId) => currentSelectedId || payload.items[0]?.id || null);
    } catch (loadError) {
      const message = loadError instanceof Error ? loadError.message : 'Unable to load downloads.';
      setError(message);
      notifyError(message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    function syncFromUrl() {
      const next = readDownloadUrlState();
      setSelectedId(next.downloadId);
      setUrlPreviewRequested(next.previewRequested);
    }

    syncFromUrl();
    window.addEventListener('popstate', syncFromUrl);
    return () => window.removeEventListener('popstate', syncFromUrl);
  }, []);

  useEffect(() => {
    const handle = window.setTimeout(() => {
      loadDownloads(search, category, sort).catch(() => undefined);
    }, 150);
    return () => window.clearTimeout(handle);
  }, [search, category, sort]);

  useEffect(() => {
    if (!preview.itemId) return;
    const exists = items.some((item) => item.id === preview.itemId);
    if (!exists) {
      resetPreview();
    }
  }, [items, preview.itemId]);

  useEffect(() => () => clearPreviewUrl(), []);

  const selected = useMemo(() => items.find((item) => item.id === selectedId) || items[0] || null, [items, selectedId]);
  const relatedHref = relatedHrefForItem(selected);

  useEffect(() => {
    if (!urlPreviewRequested) return;
    if (!selected || !selectedId || selected.id !== selectedId) return;
    setUrlPreviewRequested(false);
    if (preview.itemId === selected.id && (preview.status === 'loading' || preview.status === 'ready' || preview.status === 'unsupported')) {
      return;
    }
    void previewItem(selected).catch(() => undefined);
  }, [urlPreviewRequested, selected, selectedId, preview.itemId, preview.status]);

  async function previewItem(item: ManagedDownloadItem) {
    const nextRequest = previewRequestRef.current + 1;
    previewRequestRef.current = nextRequest;
    clearPreviewUrl();

    const kind = resolvePreviewKind(item);
    if (kind === 'unsupported') {
      setPreview({
        itemId: item.id,
        kind,
        status: 'unsupported',
        blobUrl: null,
        textContent: null,
        csvRows: null,
        error: null,
      });
      return;
    }

    setPreview({
      itemId: item.id,
      kind,
      status: 'loading',
      blobUrl: null,
      textContent: null,
      csvRows: null,
      error: null,
    });

    try {
      const blob = await fetchBlob(`${item.file_url}?disposition=inline`);
      if (previewRequestRef.current !== nextRequest) return;

      if (kind === 'pdf' || kind === 'image') {
        const objectUrl = window.URL.createObjectURL(blob);
        if (previewRequestRef.current !== nextRequest) {
          clearPreviewUrl(objectUrl);
          return;
        }
        previewUrlRef.current = objectUrl;
        setPreview({
          itemId: item.id,
          kind,
          status: 'ready',
          blobUrl: objectUrl,
          textContent: null,
          csvRows: null,
          error: null,
        });
        return;
      }

      const text = normalizeTextContent(await blob.text());
      if (previewRequestRef.current !== nextRequest) return;

      if (kind === 'csv') {
        const rows = parseCsvText(text);
        setPreview({
          itemId: item.id,
          kind,
          status: 'ready',
          blobUrl: null,
          textContent: text,
          csvRows: rows.length ? rows : null,
          error: null,
        });
        return;
      }

      setPreview({
        itemId: item.id,
        kind,
        status: 'ready',
        blobUrl: null,
        textContent: text,
        csvRows: null,
        error: null,
      });
    } catch (previewError) {
      if (previewRequestRef.current !== nextRequest) return;
      const message = previewError instanceof Error ? previewError.message : 'Unable to load preview.';
      setPreview({
        itemId: item.id,
        kind,
        status: 'error',
        blobUrl: null,
        textContent: null,
        csvRows: null,
        error: message,
      });
      notifyError(message);
    }
  }

  async function attachToEmail(item: ManagedDownloadItem) {
    try {
      const draft = await sendJson<MailDraft>(`/downloads/${item.id}/attach`, {});
      notifySuccess(`${item.filename} attached to draft.`);
      router.push(`/mail?draft=${draft.id}`);
    } catch (attachError) {
      notifyError(attachError instanceof Error ? attachError.message : 'Unable to attach file.');
    }
  }

  async function deleteFile(item: ManagedDownloadItem) {
    try {
      await fetchJson(`/downloads/${item.id}`, { method: 'DELETE' });
      notifySuccess(`${item.filename} deleted.`);
      if (selectedId === item.id) {
        setSelectedId(null);
      }
      if (preview.itemId === item.id) {
        resetPreview();
      }
      await loadDownloads(search, category, sort);
    } catch (deleteError) {
      notifyError(deleteError instanceof Error ? deleteError.message : 'Unable to delete file.');
    }
  }

  async function copyLink(item: ManagedDownloadItem) {
    try {
      await navigator.clipboard.writeText(`${window.location.origin}${item.app_url}`);
      notifySuccess('Downloads link copied.');
    } catch {
      notifyError('Unable to copy link.');
    }
  }

  async function copyAssistantPrompt(item: ManagedDownloadItem) {
    try {
      await navigator.clipboard.writeText(buildReviewPrompt(item));
      notifySuccess('Review prompt copied.');
    } catch {
      notifyError('Unable to copy review prompt.');
    }
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.hero}>
        <div className={styles.heroCopy}>
          <div className={styles.eyebrow}>Downloads</div>
          <h1 className={styles.title}>A managed shelf for files the app generates.</h1>
          <p className={styles.subtitle}>
            Reusable files, previews, and attachments stay together here so you can open, review, and hand items back to the assistant without digging through raw storage.
          </p>
          <div className={styles.heroMeta}>
            <span className={styles.heroChip}>{items.length} visible</span>
            <span className={styles.heroChip}>{assistantReadyCount} assistant-ready</span>
            <span className={styles.heroChip}>{category === 'all' ? 'All categories' : category}</span>
          </div>
        </div>
        <div className={styles.heroActions}>
          <button type="button" className={styles.primaryButton} onClick={() => openAssistantContext('What files did I generate today?', { route: '/downloads' })}>
            Ask Assistant About Files
          </button>
          <button type="button" className={styles.secondaryButton} onClick={() => openAssistantContext('Attach the latest spreadsheet to an email draft.', { route: '/downloads' })}>
            Attach Latest Spreadsheet
          </button>
        </div>
      </section>

      <section className={styles.summaryStrip}>
        <article className={styles.summaryCard}>
          <span>Visible files</span>
          <strong>{items.length}</strong>
          <p>Files matching the current shelf filters.</p>
        </article>
        <article className={styles.summaryCard}>
          <span>Selected type</span>
          <strong>{category === 'all' ? 'All categories' : category}</strong>
          <p>Keep the shelf focused without reading the whole queue.</p>
        </article>
        <article className={styles.summaryCard}>
          <span>Assistant-ready artifacts</span>
          <strong>{assistantReadyCount}</strong>
          <p>Files the assistant can reuse directly in review, follow-up, or email handoff.</p>
        </article>
      </section>

      <DownloadsPanel
        items={items}
        selectedId={selected?.id || selectedId}
        loading={loading}
        error={error}
        search={search}
        category={category}
        sort={sort}
        preview={preview}
        onSearchChange={setSearch}
        onCategoryChange={setCategory}
        onSortChange={setSort}
        onSelect={(downloadId, item) => {
          setSelectedId(downloadId);
          replaceDownloadUrlState(downloadId, true);
          void previewItem(item).catch(() => undefined);
        }}
        onPreview={(item) => {
          replaceDownloadUrlState(item.id, true);
          void previewItem(item).catch(() => undefined);
        }}
        onOpenExternal={(item) => {
          void Promise.resolve(openBlobFile(`${item.file_url}?disposition=inline`, item.filename)).catch((openError) =>
            notifyError(openError instanceof Error ? openError.message : 'Unable to open file.'),
          );
        }}
        onDownload={(item) => {
          void Promise.resolve(downloadBlobFile(item.file_url, item.filename)).catch((downloadError) =>
            notifyError(downloadError instanceof Error ? downloadError.message : 'Unable to download file.'),
          );
        }}
        onAttach={attachToEmail}
        onCopyLink={copyLink}
        onAskAssistant={(item) => openAssistantContext(buildReviewPrompt(item), { route: '/downloads', downloadId: item.id, filename: item.filename })}
        onCopyAssistantPrompt={copyAssistantPrompt}
        onFindSimilar={(item) => openAssistantContext(buildSimilarPrompt(item), { route: '/downloads', downloadId: item.id, filename: item.filename, source_label: item.source_label })}
        onDelete={deleteFile}
        relatedHref={relatedHref}
        onOpenRelated={relatedHref ? () => router.push(relatedHref) : undefined}
      />
    </main>
  );
}
