'use client';

import { useEffect, useMemo, useRef, useState, type DragEvent, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';

import DownloadsPanel, { type DownloadPreviewKind, type DownloadPreviewState, type ManagedDownloadItem } from '@/components/downloads/DownloadsPanel';
import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { downloadBlobFile, fetchBlob, fetchJson, openBlobFile, sendFormData, sendJson } from '@/lib/api';

import styles from './page.module.css';

type DownloadsResponse = { items: ManagedDownloadItem[] };
type MailDraft = { id: string };
type PreviewState = DownloadPreviewState;
type IntakeMode = 'upload' | 'link';

type DownloadUrlState = {
  downloadId: string | null;
  previewRequested: boolean;
};

type LeadOption = {
  id: number;
  name: string;
  stage?: string | null;
  email?: string | null;
  property_address?: string | null;
};

const UPLOAD_ACCEPT = '.pdf,.png,.jpg,.jpeg,.webp,.gif,.txt,.md,.markdown,.json,.xml,.csv,.doc,.docx,.rtf,.xls,.xlsx';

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

function readDownloadUrlState(): DownloadUrlState {
  if (typeof window === 'undefined') return { downloadId: null, previewRequested: false };
  const params = new URLSearchParams(window.location.search);
  return { downloadId: params.get('download'), previewRequested: params.get('preview') === '1' };
}

function replaceDownloadUrlState(downloadId: string | null, previewRequested: boolean) {
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  if (downloadId) url.searchParams.set('download', downloadId);
  else url.searchParams.delete('download');
  if (previewRequested) url.searchParams.set('preview', '1');
  else url.searchParams.delete('preview');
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
  if (mimeType.startsWith('text/') || item.category === 'document' || ['txt', 'md', 'markdown', 'rtf'].includes(extension)) return 'text';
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
      if (row.some((entry) => entry.length > 0)) rows.push(row);
      row = [];
      cell = '';
      continue;
    }
    cell += char;
  }
  row.push(cell);
  if (row.some((entry) => entry.length > 0)) rows.push(row);
  return rows;
}

function normalizeTagInput(value: string) {
  const tags = value.split(',').map((tag) => tag.trim()).filter(Boolean);
  return tags.length ? tags : undefined;
}

function buildUploadToast(items: ManagedDownloadItem[]) {
  const readyCount = items.filter((item) => item.tc_ingest_status === 'ready').length;
  const unsupportedCount = items.filter((item) => item.tc_ingest_status === 'unsupported').length;
  if (items.length === 1 && readyCount === 1) return `${items[0]?.filename || 'File'} uploaded and linked into TC.`;
  if (items.length === 1 && unsupportedCount === 1) return `${items[0]?.filename || 'File'} uploaded. Stored in Downloads, but TC cannot analyze that file type yet.`;
  if (readyCount || unsupportedCount) return `${items.length} files uploaded. ${readyCount} TC-ready, ${unsupportedCount} shelf-only for TC.`;
  return `${items.length} files uploaded to Downloads.`;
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

function leadSummaryLabel(lead: LeadOption) {
  const parts = [lead.name];
  if (lead.stage) parts.push(lead.stage);
  return parts.join(' - ');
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
  const [intakeMode, setIntakeMode] = useState<IntakeMode | null>(null);
  const [intakeTarget, setIntakeTarget] = useState<ManagedDownloadItem | null>(null);
  const [leadSearch, setLeadSearch] = useState('');
  const [leadResults, setLeadResults] = useState<LeadOption[]>([]);
  const [leadLoading, setLeadLoading] = useState(false);
  const [selectedLead, setSelectedLead] = useState<LeadOption | null>(null);
  const [tagInput, setTagInput] = useState('');
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [dragActive, setDragActive] = useState(false);
  const [ingestForTc, setIngestForTc] = useState(false);
  const [intakeSubmitting, setIntakeSubmitting] = useState(false);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const previewUrlRef = useRef<string | null>(null);
  const previewRequestRef = useRef(0);
  const assistantReadyCount = useMemo(() => items.filter((item) => item.assistant_accessible).length, [items]);
  const tcReadyCount = useMemo(() => items.filter((item) => item.tc_ingest_status === 'ready').length, [items]);
  const leadLinkedCount = useMemo(() => items.filter((item) => item.related_entity_type === 'lead' && item.related_entity_id != null).length, [items]);
  const intakeOpen = intakeMode !== null;
  const selected = useMemo(() => items.find((item) => item.id === selectedId) || items[0] || null, [items, selectedId]);
  const relatedHref = relatedHrefForItem(selected);

  function clearPreviewUrl(url?: string | null) {
    const targetUrl = url || previewUrlRef.current;
    if (targetUrl) window.URL.revokeObjectURL(targetUrl);
    if (!url || previewUrlRef.current === url) previewUrlRef.current = null;
  }

  function resetPreview() {
    previewRequestRef.current += 1;
    clearPreviewUrl();
    setPreview(createEmptyPreview());
  }

  function resetIntakeState() {
    setIntakeMode(null);
    setIntakeTarget(null);
    setLeadSearch('');
    setLeadResults([]);
    setLeadLoading(false);
    setSelectedLead(null);
    setTagInput('');
    setSelectedFiles([]);
    setDragActive(false);
    setIngestForTc(false);
    setIntakeSubmitting(false);
  }

  function openUploadIntake() {
    resetIntakeState();
    setIntakeMode('upload');
  }

  function openLinkIntake(item: ManagedDownloadItem) {
    resetIntakeState();
    setIntakeMode('link');
    setIntakeTarget(item);
    setTagInput(item.tags?.join(', ') || '');
    if (item.related_entity_type === 'lead' && item.related_entity_id != null) {
      const lead = { id: item.related_entity_id, name: `Lead #${item.related_entity_id}` };
      setSelectedLead(lead);
      setLeadSearch(lead.name);
    }
    setIngestForTc(item.tc_ingest_status === 'ready');
  }

  function closeIntake() {
    if (intakeSubmitting) return;
    resetIntakeState();
  }

  function upsertDownloads(nextItems: ManagedDownloadItem[]) {
    setItems((currentItems) => {
      const nextIds = new Set(nextItems.map((item) => item.id));
      return [...nextItems, ...currentItems.filter((item) => !nextIds.has(item.id))];
    });
  }

  function addFiles(files: FileList | File[]) {
    const incoming = Array.from(files);
    if (!incoming.length) return;
    setSelectedFiles((currentFiles) => {
      const deduped = new Map(currentFiles.map((file) => [`${file.name}:${file.size}:${file.lastModified}`, file] as const));
      incoming.forEach((file) => {
        deduped.set(`${file.name}:${file.size}:${file.lastModified}`, file);
      });
      return Array.from(deduped.values());
    });
  }

  function removeSelectedFile(name: string) {
    setSelectedFiles((currentFiles) => currentFiles.filter((file) => file.name !== name));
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
    if (!exists) resetPreview();
  }, [items, preview.itemId]);

  useEffect(() => () => clearPreviewUrl(), []);

  useEffect(() => {
    if (!urlPreviewRequested) return;
    if (!selected || !selectedId || selected.id !== selectedId) return;
    setUrlPreviewRequested(false);
    if (preview.itemId === selected.id && (preview.status === 'loading' || preview.status === 'ready' || preview.status === 'unsupported')) return;
    void previewItem(selected).catch(() => undefined);
  }, [urlPreviewRequested, selected, selectedId, preview.itemId, preview.status]);

  useEffect(() => {
    if (!intakeOpen) return undefined;
    function handleEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') closeIntake();
    }
    window.addEventListener('keydown', handleEscape);
    return () => window.removeEventListener('keydown', handleEscape);
  }, [intakeOpen, intakeSubmitting]);

  useEffect(() => {
    if (!intakeOpen) return undefined;
    const query = leadSearch.trim();
    if (!query) {
      setLeadResults(selectedLead ? [selectedLead] : []);
      setLeadLoading(false);
      return undefined;
    }
    let cancelled = false;
    setLeadLoading(true);
    const handle = window.setTimeout(async () => {
      try {
        const results = await fetchJson<LeadOption[]>(`/leads?search=${encodeURIComponent(query)}`);
        if (cancelled) return;
        setLeadResults(results);
      } catch (leadError) {
        if (cancelled) return;
        setLeadResults([]);
        notifyError(leadError instanceof Error ? leadError.message : 'Unable to search leads.');
      } finally {
        if (!cancelled) setLeadLoading(false);
      }
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(handle);
    };
  }, [intakeOpen, leadSearch, selectedLead, notifyError]);

  async function previewItem(item: ManagedDownloadItem) {
    const nextRequest = previewRequestRef.current + 1;
    previewRequestRef.current = nextRequest;
    clearPreviewUrl();
    const kind = resolvePreviewKind(item);
    if (kind === 'unsupported') {
      setPreview({ itemId: item.id, kind, status: 'unsupported', blobUrl: null, textContent: null, csvRows: null, error: null });
      return;
    }
    setPreview({ itemId: item.id, kind, status: 'loading', blobUrl: null, textContent: null, csvRows: null, error: null });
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
        setPreview({ itemId: item.id, kind, status: 'ready', blobUrl: objectUrl, textContent: null, csvRows: null, error: null });
        return;
      }
      const text = normalizeTextContent(await blob.text());
      if (previewRequestRef.current !== nextRequest) return;
      if (kind === 'csv') {
        const rows = parseCsvText(text);
        setPreview({ itemId: item.id, kind, status: 'ready', blobUrl: null, textContent: text, csvRows: rows.length ? rows : null, error: null });
        return;
      }
      setPreview({ itemId: item.id, kind, status: 'ready', blobUrl: null, textContent: text, csvRows: null, error: null });
    } catch (previewError) {
      if (previewRequestRef.current !== nextRequest) return;
      const message = previewError instanceof Error ? previewError.message : 'Unable to load preview.';
      setPreview({ itemId: item.id, kind, status: 'error', blobUrl: null, textContent: null, csvRows: null, error: message });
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
      if (selectedId === item.id) setSelectedId(null);
      if (preview.itemId === item.id) resetPreview();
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

  async function submitIntake(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (intakeMode === 'upload' && !selectedFiles.length) {
      notifyError('Choose at least one file to upload.');
      return;
    }
    if (intakeMode === 'link' && !selectedLead) {
      notifyError('Select a lead before linking this file.');
      return;
    }
    if (ingestForTc && !selectedLead) {
      notifyError('Select a lead before making a file available to TC.');
      return;
    }
    const tags = normalizeTagInput(tagInput);
    setIntakeSubmitting(true);
    try {
      if (intakeMode === 'upload') {
        const formData = new FormData();
        selectedFiles.forEach((file) => formData.append('files', file));
        if (selectedLead) {
          formData.append('related_entity_type', 'lead');
          formData.append('related_entity_id', String(selectedLead.id));
        }
        if (tags?.length) formData.append('tags', tags.join(', '));
        if (ingestForTc && selectedLead) formData.append('ingest_for_tc', 'true');
        const payload = await sendFormData<DownloadsResponse>('/downloads/upload', formData);
        upsertDownloads(payload.items);
        if (payload.items[0]) {
          setSelectedId(payload.items[0].id);
          replaceDownloadUrlState(payload.items[0].id, false);
          resetPreview();
        }
        notifySuccess(buildUploadToast(payload.items));
        resetIntakeState();
        void loadDownloads(search, category, sort).catch(() => undefined);
        return;
      }
      if (!intakeTarget || !selectedLead) {
        notifyError('Select a lead before linking this file.');
        return;
      }
      const request: { related_entity_type: string; related_entity_id: number; ingest_for_tc: boolean; tags?: string[] } = {
        related_entity_type: 'lead',
        related_entity_id: selectedLead.id,
        ingest_for_tc: Boolean(ingestForTc),
      };
      if (tags?.length) request.tags = tags;
      const updated = await sendJson<ManagedDownloadItem>(`/downloads/${intakeTarget.id}/link`, request);
      upsertDownloads([updated]);
      setSelectedId(updated.id);
      notifySuccess(`${updated.filename} linked to ${selectedLead.name}.`);
      resetIntakeState();
      void loadDownloads(search, category, sort).catch(() => undefined);
    } catch (submitError) {
      notifyError(submitError instanceof Error ? submitError.message : 'Unable to save download intake settings.');
      setIntakeSubmitting(false);
    }
  }

  function renderIntakeModal() {
    if (!intakeOpen) return null;
    const dialogTitle = intakeMode === 'upload' ? 'Upload files into Downloads' : 'Link file to a lead for TC';
    const dialogSubtitle = intakeMode === 'upload'
      ? 'Store files directly in the managed Downloads shelf, then optionally link them to a lead so TC can pick up analyzable documents.'
      : `Promote ${intakeTarget?.filename || 'this file'} into lead-linked storage so TC can use it when the format is supported.`;
    const submitLabel = intakeMode === 'upload' ? 'Upload' : 'Link File';
    return (
      <div className={styles.dialogBackdrop} role="presentation" onClick={closeIntake}>
        <section className={styles.dialog} role="dialog" aria-modal="true" aria-labelledby="downloads-intake-title" onClick={(event) => event.stopPropagation()}>
          <div className={styles.dialogHeader}>
            <div>
              <div className={styles.eyebrow}>Downloads Intake</div>
              <h2 id="downloads-intake-title" className={styles.dialogTitle}>{dialogTitle}</h2>
              <p className={styles.dialogSubtitle}>{dialogSubtitle}</p>
            </div>
            <button type="button" className={styles.closeButton} onClick={closeIntake} aria-label="Close intake modal">Close</button>
          </div>

          <form className={styles.dialogBody} onSubmit={submitIntake}>
            {intakeMode === 'upload' ? (
              <div className={styles.field}>
                <label className={styles.fieldLabel} htmlFor="downloads-upload-input">Choose files</label>
                <div
                  className={`${styles.dropZone} ${dragActive ? styles.dropZoneActive : ''}`}
                  onDragEnter={(event: DragEvent<HTMLDivElement>) => {
                    event.preventDefault();
                    setDragActive(true);
                  }}
                  onDragOver={(event: DragEvent<HTMLDivElement>) => {
                    event.preventDefault();
                    setDragActive(true);
                  }}
                  onDragLeave={(event: DragEvent<HTMLDivElement>) => {
                    event.preventDefault();
                    if (event.currentTarget === event.target) setDragActive(false);
                  }}
                  onDrop={(event: DragEvent<HTMLDivElement>) => {
                    event.preventDefault();
                    setDragActive(false);
                    addFiles(event.dataTransfer.files);
                  }}
                >
                  <div className={styles.dropZoneTitle}>Drop files here or browse from your machine</div>
                  <p className={styles.fieldHint}>PDF, images, text, CSV, Office, and spreadsheet files up to 25 MB each.</p>
                  <input
                    id="downloads-upload-input"
                    className={styles.fileInput}
                    aria-label="Choose files"
                    type="file"
                    accept={UPLOAD_ACCEPT}
                    multiple
                    onChange={(event) => addFiles(event.target.files || [])}
                  />
                </div>
                {selectedFiles.length ? (
                  <div className={styles.fileList}>
                    {selectedFiles.map((file) => (
                      <div key={`${file.name}-${file.size}-${file.lastModified}`} className={styles.fileChip}>
                        <span>{file.name}</span>
                        <button type="button" className={styles.chipRemove} onClick={() => removeSelectedFile(file.name)} aria-label={`Remove ${file.name}`}>Remove</button>
                      </div>
                    ))}
                  </div>
                ) : null}
              </div>
            ) : (
              <div className={styles.selectedLeadCard}>
                <strong>{intakeTarget?.filename}</strong>
                <span>Reuse the existing managed download without re-uploading it.</span>
              </div>
            )}

            <div className={styles.field}>
              <label className={styles.fieldLabel} htmlFor="downloads-lead-search">Search leads</label>
              <input
                id="downloads-lead-search"
                className={styles.leadSearch}
                value={leadSearch}
                onChange={(event) => {
                  setLeadSearch(event.target.value);
                  if (!event.target.value.trim()) setSelectedLead(null);
                }}
                placeholder="Type a buyer, seller, or property address"
              />
              <p className={styles.fieldHint}>Lead-linked files stay reusable in Downloads and become available to TC when the format is analyzable.</p>
              <div className={styles.leadResults}>
                {leadLoading ? <div className={styles.inlineStatus}>Searching leads...</div> : null}
                {!leadLoading && leadSearch.trim() && !leadResults.length ? <div className={styles.inlineStatus}>No matching leads yet.</div> : null}
                {!leadLoading ? leadResults.map((lead) => (
                  <button
                    key={lead.id}
                    type="button"
                    className={`${styles.leadOption} ${selectedLead?.id === lead.id ? styles.leadOptionActive : ''}`}
                    onClick={() => {
                      setSelectedLead(lead);
                      setLeadSearch(lead.name);
                      setLeadResults([lead, ...leadResults.filter((item) => item.id !== lead.id)]);
                    }}
                  >
                    <strong>{lead.name}</strong>
                    <span>{leadSummaryLabel(lead)}</span>
                  </button>
                )) : null}
              </div>
              {selectedLead ? (
                <div className={styles.selectedLeadCard}>
                  <strong>Selected lead</strong>
                  <span>{leadSummaryLabel(selectedLead)}</span>
                </div>
              ) : null}
            </div>

            <div className={styles.field}>
              <label className={styles.fieldLabel} htmlFor="downloads-tag-input">Tags (optional)</label>
              <input
                id="downloads-tag-input"
                className={styles.leadSearch}
                value={tagInput}
                onChange={(event) => setTagInput(event.target.value)}
                placeholder="purchase_agreement, tc_intake, lender"
              />
            </div>

            <label className={styles.checkRow}>
              <input type="checkbox" checked={ingestForTc} onChange={(event) => setIngestForTc(event.target.checked)} />
              <span>
                <strong>Make available to TC</strong>
                <span className={styles.fieldHint}>TC can analyze PDFs plus text-based files like TXT, MD, JSON, XML, and CSV in v1.</span>
              </span>
            </label>

            <div className={styles.dialogFooter}>
              <button type="button" className={styles.secondaryButton} onClick={closeIntake} disabled={intakeSubmitting}>Cancel</button>
              <button type="submit" className={styles.primaryButton} disabled={intakeSubmitting || (intakeMode === 'upload' && !selectedFiles.length)}>
                {intakeSubmitting ? 'Saving...' : submitLabel}
              </button>
            </div>
          </form>
        </section>
      </div>
    );
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.hero}>
        <div className={styles.heroCopy}>
          <div className={styles.eyebrow}>Downloads</div>
          <h1 className={styles.title}>A managed shelf for files the app generates and TC can reuse.</h1>
          <p className={styles.subtitle}>
            Upload directly into Downloads, keep reusable attachments in one place, and promote lead-linked files into TC without re-uploading them from raw storage.
          </p>
          <div className={styles.heroMeta}>
            <span className={styles.heroChip}>{items.length} visible</span>
            <span className={styles.heroChip}>{assistantReadyCount} assistant-ready</span>
            <span className={styles.heroChip}>{tcReadyCount} TC-ready</span>
            <span className={styles.heroChip}>{category === 'all' ? 'All categories' : category}</span>
          </div>
        </div>
        <div className={styles.heroActions}>
          <button type="button" className={styles.primaryButton} onClick={openUploadIntake}>Upload Files</button>
          <button type="button" className={styles.secondaryButton} onClick={() => openAssistantContext('What files did I generate today?', { route: '/downloads' })}>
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
          <span>Lead-linked</span>
          <strong>{leadLinkedCount}</strong>
          <p>Managed downloads already attached to a lead and ready for reuse across deal workflows.</p>
        </article>
        <article className={styles.summaryCard}>
          <span>TC-ready files</span>
          <strong>{tcReadyCount}</strong>
          <p>Analyzable documents already promoted into TC through lead-linked storage.</p>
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
        onLinkToLead={openLinkIntake}
        onDelete={deleteFile}
        relatedHref={relatedHref}
        onOpenRelated={relatedHref ? () => router.push(relatedHref) : undefined}
      />

      {renderIntakeModal()}
    </main>
  );
}
