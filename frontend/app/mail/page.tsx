'use client';

import { useEffect, useMemo, useRef, useState, type ChangeEvent } from 'react';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { consumeAssistantWorkflow } from '@/lib/assistantWorkflow';
import { downloadBlobFile, fetchJson, openBlobFile, sendFormData, sendJson } from '@/lib/api';
import type { DashboardStats } from '@/types/dashboard';

import styles from './page.module.css';

type MailProvider = {
  provider: 'gmail' | 'outlook';
  label: string;
  connected: boolean;
  configured: boolean;
  authorize_path: string;
  scopes: string[];
  account_email?: string | null;
  connected_at?: string | null;
};

type MailIntegrationSummary = {
  providers: MailProvider[];
  callback_ready: boolean;
  message: string;
};

type MailMessage = {
  id: string;
  from: string;
  senderName: string;
  senderEmail?: string | null;
  subject: string;
  preview: string;
  receivedAt: string;
  receivedLabel: string;
  folder: 'priority' | 'pipeline' | 'followups';
  webLink?: string | null;
};

function summarizeScopes(scopes: string[]): string {
  const labels: string[] = [];
  if (scopes.some((scope) => scope.includes('gmail'))) labels.push('mail');
  if (scopes.some((scope) => scope.includes('calendar'))) labels.push('calendar');
  if (scopes.some((scope) => scope.includes('Mail.'))) labels.push('mail');
  if (scopes.some((scope) => scope.includes('Calendars.'))) labels.push('calendar');
  if (scopes.some((scope) => scope === 'openid' || scope === 'email' || scope === 'profile')) labels.push('identity');
  const deduped = [...new Set(labels)];
  return deduped.length ? `${deduped.join(' + ')} permissions` : `${scopes.length} scopes`;
}

type ExternalMailMessage = {
  id?: string | null;
  thread_id?: string | null;
  from_?: string | null;
  subject?: string | null;
  preview?: string | null;
  received_at?: string | null;
  web_link?: string | null;
};

type ExternalMailPayload = {
  provider?: string | null;
  account_email?: string | null;
  messages: ExternalMailMessage[];
};

type MailDraft = {
  id: string;
  to_email?: string | null;
  subject: string;
  body: string;
  tone?: string | null;
  status: string;
  related_entity_type?: string | null;
  related_entity_id?: number | null;
  proposal_sheets?: Array<{
    id: string;
    title?: string | null;
    file_name?: string | null;
    summary?: string | null;
    download_path?: string | null;
  }>;
  download_attachments?: Array<{
    id: string;
    filename: string;
    category: string;
    source_label: string;
    summary?: string | null;
    file_url: string;
    app_url: string;
  }>;
  created_at?: string | null;
  updated_at?: string | null;
};

type MailDraftList = { drafts: MailDraft[] };

type MailSendResponse = {
  draft: MailDraft;
  provider: string;
  account_email?: string | null;
  external_id?: string | null;
  web_link?: string | null;
};

const EMPTY_COMPOSER = {
  draft_id: '',
  to_email: '',
  subject: '',
  body: '',
  tone: 'professional and warm',
};

function decodeHtmlEntities(value: string): string {
  if (!value) return '';
  if (typeof document === 'undefined') {
    return value
      .replace(/&lt;/g, '<')
      .replace(/&gt;/g, '>')
      .replace(/&#39;/g, "'")
      .replace(/&quot;/g, '"')
      .replace(/&amp;/g, '&');
  }
  const textarea = document.createElement('textarea');
  textarea.innerHTML = value;
  return textarea.value;
}

function normalizeMailText(value: string | null | undefined): string {
  return decodeHtmlEntities(value || '')
    .replace(/\u00a0/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function stripQuotedReply(value: string): string {
  return value
    .replace(/\s*On .+? wrote:\s*.*/i, '')
    .replace(/\s*From:\s*.*/i, '')
    .trim();
}

function parseSender(value: string | null | undefined): { senderName: string; senderEmail?: string | null; from: string } {
  const normalized = normalizeMailText(value);
  const match = normalized.match(/^(?:"?([^"<]+?)"?\s*)?<([^>]+)>$/);
  if (match) {
    const senderName = (match[1] || match[2] || 'Unknown sender').trim();
    const senderEmail = match[2].trim();
    return {
      senderName,
      senderEmail,
      from: `${senderName} <${senderEmail}>`,
    };
  }
  return {
    senderName: normalized || 'Unknown sender',
    senderEmail: normalized.includes('@') ? normalized : null,
    from: normalized || 'Unknown sender',
  };
}

function formatMailTimestamp(value: string | null | undefined, mode: 'compact' | 'full'): string {
  if (!value) return '';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  if (mode === 'compact') {
    return parsed.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  }
  return parsed.toLocaleString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

function openAssistantContext(prompt: string, context?: Record<string, unknown>) {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt, context: context || { route: '/mail' } } }));
}

export default function MailPage() {
  const [integrations, setIntegrations] = useState<MailIntegrationSummary | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [externalMail, setExternalMail] = useState<ExternalMailPayload | null>(null);
  const [drafts, setDrafts] = useState<MailDraft[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [composer, setComposer] = useState(EMPTY_COMPOSER);
  const [composerOpen, setComposerOpen] = useState(false);
  const [busy, setBusy] = useState<'save' | 'send' | 'attach' | 'delete' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const attachmentInputRef = useRef<HTMLInputElement | null>(null);

  async function loadMailData() {
    const [integrationData, dashboardData, externalMailData, draftData] = await Promise.all([
      fetchJson<MailIntegrationSummary>('/integrations/mail'),
      fetchJson<DashboardStats>('/dashboard/stats'),
      fetchJson<ExternalMailPayload>('/integrations/mail/messages').catch(() => ({ messages: [] })),
      fetchJson<MailDraftList>('/integrations/mail/drafts').catch(() => ({ drafts: [] })),
    ]);
    setIntegrations(integrationData);
    setStats(dashboardData);
    setExternalMail(externalMailData);
    setDrafts(draftData.drafts);
  }

  useEffect(() => {
    loadMailData().catch((loadError: Error) => {
      setError(loadError.message);
      notifyError(loadError.message);
    });
  }, []);

  useEffect(() => {
    const draftId = new URLSearchParams(window.location.search).get('draft');
    const workflow = consumeAssistantWorkflow();
    if (workflow?.type === 'mail.draft') {
      openDraft(workflow.draft_id);
      return;
    }
    if (workflow?.type === 'mail.compose') {
      setComposerOpen(true);
      setComposer({
        draft_id: '',
        to_email: workflow.to_email || '',
        subject: workflow.subject || '',
        body: workflow.body || '',
        tone: 'professional and warm',
      });
      return;
    }
    if (draftId) {
      openDraft(draftId);
    }
  }, []);

  const messages = useMemo<MailMessage[]>(() => {
    if (externalMail?.messages?.length) {
      return externalMail.messages.map((message, index) => ({
        ...(() => {
          const sender = parseSender(message.from_ || externalMail.account_email || 'Connected inbox');
          const cleanedPreview = stripQuotedReply(normalizeMailText(message.preview || 'No preview available.')) || 'No preview available.';
          const receivedAt = message.received_at || new Date().toISOString();
          return {
            id: message.id || `external-${index}`,
            from: sender.from,
            senderName: sender.senderName,
            senderEmail: sender.senderEmail,
            subject: normalizeMailText(message.subject || 'No subject'),
            preview: cleanedPreview,
            receivedAt,
            receivedLabel: formatMailTimestamp(receivedAt, 'compact'),
          };
        })(),
        folder: 'priority',
        webLink: message.web_link,
      }));
    }

    if (!stats) return [];

    const priority = stats.recommendations.slice(0, 3).map((item) => {
      const receivedAt = item.acknowledged_at || new Date().toISOString();
      return {
        id: `rec-${item.id}`,
        from: 'Command Center',
        senderName: 'Command Center',
        senderEmail: null,
        subject: normalizeMailText(item.title),
        preview: stripQuotedReply(normalizeMailText(item.reason)),
        receivedAt,
        receivedLabel: formatMailTimestamp(receivedAt, 'compact'),
        folder: 'priority' as const,
      };
    });

    const followups = stats.hot_leads.slice(0, 3).map((lead) => {
      const receivedAt = lead.last_contacted_at || lead.created_at;
      return {
        id: `lead-${lead.id}`,
        from: lead.name,
        senderName: lead.name,
        senderEmail: null,
        subject: normalizeMailText(lead.next_best_action || `Follow up with ${lead.name}`),
        preview: stripQuotedReply(normalizeMailText(lead.property_address || lead.notes || 'Lead conversation ready for reply.')),
        receivedAt,
        receivedLabel: formatMailTimestamp(receivedAt, 'compact'),
        folder: 'followups' as const,
      };
    });

    const pipeline = stats.at_risk_deals.slice(0, 3).map((deal) => {
      const receivedAt = deal.updated_at || deal.created_at;
      return {
        id: `deal-${deal.id}`,
        from: deal.client_name || deal.title,
        senderName: deal.client_name || deal.title,
        senderEmail: null,
        subject: normalizeMailText(deal.next_action || 'Pipeline recovery required'),
        preview: stripQuotedReply(normalizeMailText(`${deal.confidence_label || 'Watch this deal closely'} | ${deal.days_in_stage} days in stage`)),
        receivedAt,
        receivedLabel: formatMailTimestamp(receivedAt, 'compact'),
        folder: 'pipeline' as const,
      };
    });

    return [...priority, ...followups, ...pipeline].sort((a, b) => new Date(b.receivedAt).getTime() - new Date(a.receivedAt).getTime());
  }, [externalMail, stats]);

  useEffect(() => {
    if (!selectedId && messages[0]) {
      setSelectedId(messages[0].id);
    }
  }, [messages, selectedId]);

  const selected = messages.find((item) => item.id === selectedId) || null;
  const activeDraft = drafts.find((draft) => draft.id === composer.draft_id) || null;
  const connectedProvider = integrations?.providers.find((provider) => provider.connected) || null;
  const composerHasContent = Boolean(composer.to_email.trim() || composer.subject.trim() || composer.body.trim());

  async function openDraft(draftId: string) {
    try {
      const draft = await fetchJson<MailDraft>(`/integrations/mail/drafts/${draftId}`);
      setComposerOpen(true);
      setComposer({
        draft_id: draft.id,
        to_email: draft.to_email || '',
        subject: draft.subject,
        body: draft.body,
        tone: draft.tone || 'professional and warm',
      });
    } catch (draftError) {
      notifyError(draftError instanceof Error ? draftError.message : 'Unable to open draft.');
    }
  }

  async function connectProvider(provider: MailProvider) {
    if (!provider.configured) return;
    try {
      const response = await fetchJson<{ provider: string; authorize_url: string }>(provider.authorize_path);
      window.location.href = response.authorize_url;
    } catch (connectError) {
      const message = connectError instanceof Error ? connectError.message : 'Unable to start provider sign-in.';
      setError(message);
      notifyError(message);
    }
  }

  async function saveDraft() {
    setBusy('save');
    try {
      const saved = await sendJson<MailDraft>('/integrations/mail/drafts', {
        draft_id: composer.draft_id || undefined,
        to_email: composer.to_email || null,
        subject: composer.subject,
        body: composer.body,
        tone: composer.tone,
      });
      setComposer((current) => ({ ...current, draft_id: saved.id }));
      await loadMailData();
      notifySuccess('Draft saved.');
    } catch (saveError) {
      notifyError(saveError instanceof Error ? saveError.message : 'Unable to save draft.');
    } finally {
      setBusy(null);
    }
  }

  async function ensureComposerDraft() {
    if (composer.draft_id) return composer.draft_id;
    const saved = await sendJson<MailDraft>('/integrations/mail/drafts', {
      draft_id: undefined,
      to_email: composer.to_email || null,
      subject: composer.subject.trim() || 'Attachment draft',
      body: composer.body.trim() || 'Please see attached.',
      tone: composer.tone,
    });
    setComposer((current) => ({
      ...current,
      draft_id: saved.id,
      subject: current.subject || saved.subject,
      body: current.body || saved.body,
    }));
    await loadMailData();
    return saved.id;
  }

  async function sendDraft() {
    setBusy('send');
    try {
      const draftId = composer.draft_id || (await sendJson<MailDraft>('/integrations/mail/drafts', {
        to_email: composer.to_email || null,
        subject: composer.subject,
        body: composer.body,
        tone: composer.tone,
      })).id;
      if (composer.draft_id) {
        await sendJson<MailDraft>('/integrations/mail/drafts', {
          draft_id: composer.draft_id,
          to_email: composer.to_email || null,
          subject: composer.subject,
          body: composer.body,
          tone: composer.tone,
        });
      }
      const sent = await sendJson<MailSendResponse>(`/integrations/mail/drafts/${draftId}/send`, {});
      setComposer((current) => ({ ...current, draft_id: sent.draft.id }));
      await loadMailData();
      notifySuccess(`Email sent via ${sent.provider}.`);
    } catch (sendError) {
      notifyError(sendError instanceof Error ? sendError.message : 'Unable to send email.');
    } finally {
      setBusy(null);
    }
  }

  async function deleteDraft() {
    const confirmed = typeof window === 'undefined' ? true : window.confirm('Delete this draft?');
    if (!confirmed) return;

    if (!composer.draft_id) {
      setComposer(EMPTY_COMPOSER);
      setComposerOpen(false);
      notifySuccess('Draft discarded.');
      return;
    }

    await deleteSavedDraft(composer.draft_id, { closeComposer: true });
  }

  async function deleteSavedDraft(draftId: string, options?: { closeComposer?: boolean }) {
    setBusy('delete');
    try {
      await fetchJson<{ id: string; deleted: boolean }>(`/integrations/mail/drafts/${draftId}`, { method: 'DELETE' });
      if (options?.closeComposer || composer.draft_id === draftId) {
        setComposer(EMPTY_COMPOSER);
        setComposerOpen(false);
      }
      await loadMailData();
      notifySuccess('Draft deleted.');
    } catch (deleteError) {
      notifyError(deleteError instanceof Error ? deleteError.message : 'Unable to delete draft.');
    } finally {
      setBusy(null);
    }
  }

  async function handleAttachmentSelection(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files || []);
    if (!files.length) return;
    setBusy('attach');
    try {
      const draftId = await ensureComposerDraft();
      let latestDraft: MailDraft | null = null;
      for (const file of files) {
        const body = new FormData();
        body.append('file', file);
        latestDraft = await sendFormData<MailDraft>(`/integrations/mail/drafts/${draftId}/attachments`, body);
      }
      if (latestDraft) {
        setComposer((current) => ({ ...current, draft_id: latestDraft!.id }));
      }
      await loadMailData();
      notifySuccess(files.length === 1 ? `${files[0].name} attached.` : `${files.length} files attached.`);
    } catch (attachError) {
      notifyError(attachError instanceof Error ? attachError.message : 'Unable to attach file.');
    } finally {
      if (attachmentInputRef.current) {
        attachmentInputRef.current.value = '';
      }
      setBusy(null);
    }
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>Mail</div>
          <h1 className={styles.title}>Inbox-grade communication control inside the command center.</h1>
          <p className={styles.subtitle}>
            Connect Gmail or Outlook, keep live threads alongside leads and pipeline work, and move from assistant drafts to real sends without leaving the app.
          </p>
        </div>
        <div className={styles.providerRow}>
          {integrations?.providers.map((provider) => (
            <button
              key={provider.provider}
              type="button"
              onClick={() => connectProvider(provider)}
              disabled={!provider.configured}
              className={`${styles.providerCard} ${provider.connected ? styles.providerConnected : ''} ${!provider.configured ? styles.providerDisabled : ''}`}
            >
              <strong>{provider.label}</strong>
              <span>{provider.connected ? 'Connected' : provider.configured ? 'Connect account' : 'Needs env config'}</span>
            </button>
          ))}
        </div>
        <div className={styles.statusStrip}>
          <div className={styles.statusCard}>
            <span>Connected inbox</span>
            <strong>{connectedProvider?.label || 'No provider connected'}</strong>
            <p>{connectedProvider?.account_email || 'Connect Gmail or Outlook to sync live inbox threads and proposal drafts.'}</p>
          </div>
          <div className={styles.statusCard}>
            <span>Draft pipeline</span>
            <strong>{drafts.length} saved drafts</strong>
            <p>{drafts.some((draft) => draft.proposal_sheets?.length) ? 'Proposal sheets are ready to download and email as Excel-compatible workbooks.' : 'Assistant drafts and manual replies are staged here before send.'}</p>
          </div>
        </div>
      </section>

      <section className={styles.shell}>
        <aside className={styles.sidebar}>
          <div className={styles.panel}>
              <div className={styles.panelHeader}>
                <div>
                  <h2>Folders</h2>
                  <span>{externalMail?.messages?.length ? 'Connected inbox' : 'Priority and workflow queues'}</span>
                </div>
            </div>
            <div className={styles.folders}>
              <div className={styles.folderCard}>
                <strong>Priority</strong>
                <span>{messages.filter((item) => item.folder === 'priority').length} messages</span>
              </div>
              <div className={styles.folderCard}>
                <strong>Follow-ups</strong>
                <span>{messages.filter((item) => item.folder === 'followups').length} threads</span>
              </div>
              <div className={styles.folderCard}>
                <strong>Drafts</strong>
                <span>{drafts.length} saved</span>
              </div>
            </div>
          </div>

          <div className={styles.panel}>
            <div className={styles.panelHeader}>
              <div>
                <h2>Providers</h2>
                <span>OAuth status</span>
              </div>
            </div>
            <div className={styles.providerStatus}>
              {integrations?.providers.map((provider) => (
                <div key={provider.provider} className={styles.providerStatusCard}>
                  <div className={styles.providerLine}>
                    <strong>{provider.label}</strong>
                    <span>{provider.connected ? 'Live' : provider.configured ? 'Ready' : 'Not configured'}</span>
                  </div>
                  {provider.account_email ? <div className={styles.accountText}>{provider.account_email}</div> : null}
                  <div className={styles.scopeText}>{summarizeScopes(provider.scopes)}</div>
                </div>
              ))}
              {error ? <div className={styles.empty}>Mail integration warning: {error}</div> : null}
            </div>
          </div>

          <div className={styles.panel}>
          <div className={styles.panelHeader}>
            <div>
              <h2>Draft Queue</h2>
              <span>Assistant and manual drafts</span>
            </div>
              <div className={styles.actions}>
                <button type="button" className={styles.secondaryButton} onClick={() => window.location.assign('/downloads')}>
                  Downloads
                </button>
                <button type="button" className={styles.secondaryButton} onClick={() => { setComposerOpen(true); setComposer(EMPTY_COMPOSER); }}>
                Compose
                </button>
              </div>
            </div>
            <div className={styles.messages}>
              {drafts.length ? drafts.map((draft) => (
                <div key={draft.id} className={styles.draftQueueCard}>
                  <button type="button" className={styles.messageRow} onClick={() => openDraft(draft.id)}>
                    <div className={styles.messageHeader}>
                      <strong>{draft.to_email || 'Draft recipient'}</strong>
                      <span>{draft.status}</span>
                    </div>
                    <div className={styles.messageSubject}>{draft.subject}</div>
                    <div className={styles.messagePreview}>{draft.body.slice(0, 120)}</div>
                    {draft.proposal_sheets?.length ? <div className={styles.attachmentMeta}>{draft.proposal_sheets.length} proposal sheet attached</div> : null}
                    {draft.download_attachments?.length ? <div className={styles.attachmentMeta}>{draft.download_attachments.length} managed file attached</div> : null}
                  </button>
                  <button
                    type="button"
                    className={styles.draftDeleteButton}
                    onClick={() => deleteSavedDraft(draft.id, { closeComposer: composer.draft_id === draft.id })}
                    disabled={busy === 'delete'}
                  >
                    {busy === 'delete' && composer.draft_id === draft.id ? 'Deleting...' : 'Delete'}
                  </button>
                </div>
              )) : <div className={styles.empty}>No drafts saved yet.</div>}
            </div>
          </div>
        </aside>

        <section className={styles.messageList}>
          <div className={styles.panelHeader}>
            <div>
              <h2>Inbox</h2>
              <span>Workflow-derived message queue</span>
            </div>
          </div>
          <div className={styles.messages}>
              {messages.length ? messages.map((message) => (
              <button key={message.id} type="button" className={`${styles.messageRow} ${selectedId === message.id ? styles.messageRowActive : ''}`} onClick={() => setSelectedId(message.id)}>
                <div className={styles.messageHeader}>
                  <div className={styles.senderBlock}>
                    <strong>{message.senderName}</strong>
                    {message.senderEmail ? <span className={styles.senderEmail}>{message.senderEmail}</span> : null}
                  </div>
                  <span>{message.receivedLabel}</span>
                </div>
                <div className={styles.messageSubject}>{message.subject}</div>
                <div className={styles.messageMeta}>
                  <span className={styles.messageTag}>{message.folder}</span>
                </div>
                <div className={styles.messagePreview}>{message.preview}</div>
              </button>
            )) : <div className={styles.empty}>No mail threads are ready yet.</div>}
          </div>
        </section>

        <article className={styles.reader}>
          <div className={styles.panelHeader}>
            <div>
              <h2>{composerOpen ? 'Compose' : selected?.subject || 'Select a thread'}</h2>
              <span>
                {composerOpen
                  ? 'Provider-backed draft and send flow'
                  : selected
                    ? selected.senderEmail
                      ? `${selected.senderName} <${selected.senderEmail}>`
                      : selected.senderName
                    : 'Mail reader'}
              </span>
            </div>
          </div>

          {composerOpen ? (
            <div className={styles.readerBody}>
              <div className={styles.composer}>
                <div className={styles.composerLabel}>Email draft</div>
                <input className={styles.input} value={composer.to_email} onChange={(event) => setComposer((current) => ({ ...current, to_email: event.target.value }))} placeholder="recipient@example.com" />
                <input className={styles.input} value={composer.subject} onChange={(event) => setComposer((current) => ({ ...current, subject: event.target.value }))} placeholder="Subject" />
                <textarea className={styles.textarea} value={composer.body} onChange={(event) => setComposer((current) => ({ ...current, body: event.target.value }))} placeholder="Write the email body..." />
                <input
                  ref={attachmentInputRef}
                  type="file"
                  className={styles.hiddenInput}
                  onChange={handleAttachmentSelection}
                  multiple
                  accept=".pdf,.png,.jpg,.jpeg,.gif,.webp,.doc,.docx,.xls,.xlsx,.csv,.txt"
                />
                {activeDraft?.proposal_sheets?.length ? (
                  <div className={styles.attachmentPanel}>
                    <div className={styles.composerLabel}>Proposal sheet attachments</div>
                    <div className={styles.attachmentList}>
                      {activeDraft.proposal_sheets.map((proposal) => (
                        <div key={proposal.id} className={styles.attachmentCard}>
                          <div>
                            <strong>{proposal.file_name || proposal.title || 'Proposal sheet'}</strong>
                            {proposal.summary ? <div className={styles.attachmentSummary}>{proposal.summary}</div> : null}
                          </div>
                          {proposal.download_path ? (
                            <div className={styles.attachmentActions}>
                              <a className={styles.secondaryButton} href={`http://127.0.0.1:8000/api${proposal.download_path}`} target="_blank" rel="noreferrer">
                                Workbook
                              </a>
                              <a className={styles.secondaryButton} href={`http://127.0.0.1:8000/api${proposal.download_path}?format=pdf`} target="_blank" rel="noreferrer">
                                PDF
                              </a>
                            </div>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}
                {activeDraft?.download_attachments?.length ? (
                  <div className={styles.attachmentPanel}>
                    <div className={styles.composerLabel}>Attached files</div>
                    <div className={styles.attachmentList}>
                      {activeDraft.download_attachments.map((attachment) => (
                        <div key={attachment.id} className={styles.attachmentCard}>
                          <div>
                            <strong>{attachment.filename}</strong>
                            <div className={styles.attachmentSummary}>
                              {attachment.category} | {attachment.source_label.replace(/_/g, ' ')}
                            </div>
                          </div>
                          <div className={styles.attachmentActions}>
                            <button type="button" className={styles.secondaryButton} onClick={() => openBlobFile(`${attachment.file_url}?disposition=inline`, attachment.filename).catch((error) => notifyError(error instanceof Error ? error.message : 'Unable to open file.'))}>
                              Open
                            </button>
                            <button type="button" className={styles.secondaryButton} onClick={() => downloadBlobFile(attachment.file_url, attachment.filename).catch((error) => notifyError(error instanceof Error ? error.message : 'Unable to download file.'))}>
                              Download
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}
                <div className={styles.actions}>
                  <button type="button" className={styles.secondaryButton} onClick={() => attachmentInputRef.current?.click()} disabled={busy !== null}>
                    {busy === 'attach' ? 'Attaching...' : 'Attach Files'}
                  </button>
                  <button type="button" className={styles.primaryButton} onClick={sendDraft} disabled={busy !== null || !composer.subject.trim() || !composer.body.trim() || !composer.to_email.trim()}>
                    {busy === 'send' ? 'Sending...' : 'Send Email'}
                  </button>
                  <button type="button" className={styles.secondaryButton} onClick={saveDraft} disabled={busy !== null || !composer.subject.trim() || !composer.body.trim()}>
                    {busy === 'save' ? 'Saving...' : 'Save Draft'}
                  </button>
                  {composer.draft_id || composerHasContent ? (
                    <button type="button" className={styles.deleteButton} onClick={deleteDraft} disabled={busy !== null}>
                      {busy === 'delete' ? 'Deleting...' : 'Delete Draft'}
                    </button>
                  ) : null}
                </div>
              </div>
            </div>
          ) : selected ? (
            <div className={styles.readerBody}>
              <div className={styles.readerMeta}>
                <div className={styles.senderBlock}>
                  <strong>{selected.senderName}</strong>
                  {selected.senderEmail ? <span className={styles.senderEmail}>{selected.senderEmail}</span> : null}
                </div>
                <strong>{formatMailTimestamp(selected.receivedAt, 'full')}</strong>
              </div>
              <p className={styles.readerCopy}>{selected.preview}</p>
              {selected.webLink ? <a href={selected.webLink} target="_blank" rel="noreferrer" className={styles.openLink}>Open in provider</a> : null}
              <div className={styles.actions}>
                <button
                  type="button"
                  className={styles.primaryButton}
                  onClick={() => {
                    setComposerOpen(true);
                    setComposer({
                      draft_id: '',
                      to_email: '',
                      subject: `Re: ${selected.subject}`,
                      body: `Hi,\n\nFollowing up regarding ${selected.subject}.\n\n`,
                      tone: 'professional and warm',
                    });
                  }}
                >
                  Draft Reply
                </button>
                <button
                  type="button"
                  className={styles.secondaryButton}
                  onClick={() =>
                    openAssistantContext(
                      `Draft a professional reply to this email from ${selected.from}. Subject: ${selected.subject}. Keep it warm, concise, and real-estate professional.`,
                      { route: '/mail', subject: selected.subject, from: selected.from, preview: selected.preview },
                    )
                  }
                >
                  Ask Assistant to Draft
                </button>
                <button
                  type="button"
                  className={styles.secondaryButton}
                  onClick={() =>
                    openAssistantContext(
                      `Create a follow-up reminder or calendar event for this email thread. Thread subject: ${selected.subject}. Sender: ${selected.from}.`,
                      { route: '/calendar', subject: selected.subject, from: selected.from, preview: selected.preview },
                    )
                  }
                >
                  Schedule Follow-up
                </button>
              </div>
            </div>
          ) : <div className={styles.empty}>Choose a message or open a draft to work from it.</div>}
        </article>
      </section>
    </main>
  );
}
