'use client';

import { useEffect, useMemo, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';

import DownloadsPanel, { type ManagedDownloadItem } from '@/components/downloads/DownloadsPanel';
import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { downloadBlobFile, fetchJson, openBlobFile, sendJson } from '@/lib/api';

import styles from './page.module.css';

type DownloadsResponse = { items: ManagedDownloadItem[] };
type MailDraft = { id: string };

function openAssistantContext(prompt: string, context?: Record<string, unknown>) {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt, context: context || { route: '/downloads' } } }));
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
  const searchParams = useSearchParams();
  const [items, setItems] = useState<ManagedDownloadItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [sort, setSort] = useState<'newest' | 'oldest'>('newest');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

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
      if (!selectedId && payload.items[0]) {
        setSelectedId(payload.items[0].id);
      }
    } catch (loadError) {
      const message = loadError instanceof Error ? loadError.message : 'Unable to load downloads.';
      setError(message);
      notifyError(message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const requestedId = searchParams.get('download');
    if (requestedId) {
      setSelectedId(requestedId);
    }
  }, [searchParams]);

  useEffect(() => {
    const handle = window.setTimeout(() => {
      loadDownloads(search, category, sort).catch(() => undefined);
    }, 150);
    return () => window.clearTimeout(handle);
  }, [search, category, sort]);

  const selected = useMemo(() => items.find((item) => item.id === selectedId) || items[0] || null, [items, selectedId]);
  const relatedHref = relatedHrefForItem(selected);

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

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>Downloads</div>
          <h1 className={styles.title}>A managed shelf for everything the app generates.</h1>
          <p className={styles.subtitle}>
            Spreadsheets, PDFs, exports, and workflow artifacts land here as first-class assets you can open, reuse, and hand back to the assistant without hunting through raw storage.
          </p>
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
          <p>Managed artifacts matching your current filters.</p>
        </article>
        <article className={styles.summaryCard}>
          <span>Selected type</span>
          <strong>{category === 'all' ? 'All categories' : category}</strong>
          <p>Keep the shelf focused without falling back to a raw file manager.</p>
        </article>
        <article className={styles.summaryCard}>
          <span>Assistant access</span>
          <strong>{selected?.assistant_accessible ? 'Enabled' : 'Available'}</strong>
          <p>The assistant can reference these records for chat, workflows, and email attachments.</p>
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
        onSearchChange={setSearch}
        onCategoryChange={setCategory}
        onSortChange={setSort}
        onSelect={(downloadId) => {
          setSelectedId(downloadId);
          router.replace(`/downloads?download=${downloadId}`);
        }}
        onOpen={(item) => openBlobFile(`${item.file_url}?disposition=inline`, item.filename).catch((openError) => notifyError(openError instanceof Error ? openError.message : 'Unable to open file.'))}
        onDownload={(item) => downloadBlobFile(item.file_url, item.filename).catch((downloadError) => notifyError(downloadError instanceof Error ? downloadError.message : 'Unable to download file.'))}
        onAttach={attachToEmail}
        onCopyLink={copyLink}
        onDelete={deleteFile}
        relatedHref={relatedHref}
        onOpenRelated={relatedHref ? () => router.push(relatedHref) : undefined}
      />
    </main>
  );
}
