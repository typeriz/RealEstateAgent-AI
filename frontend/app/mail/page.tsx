'use client';

import Link from 'next/link';
import { useEffect, useMemo, useRef, useState, type ChangeEvent } from 'react';

import InlineMailWriterPanel from '@/components/mail/InlineMailWriterPanel';
import MailReplyActionCard from '@/components/mail/MailReplyActionCard';
import ToastStack from '@/components/ui/ToastStack';
import VirtualList from '@/components/ui/VirtualList';
import { useToastStack } from '@/hooks/useToastStack';
import { consumeAssistantWorkflow } from '@/lib/assistantWorkflow';
import { downloadBlobFile, fetchJson, openBlobFile, resolveApiUrl, sendFormData, sendJson, updateJson } from '@/lib/api';
import { getEmailValidationMessage, normalizeEmailAddress } from '@/lib/email';
import { formatDateOnlyValue, formatDateTimeValue, getClientLocale } from '@/lib/locale';
import type { DashboardStats } from '@/types/dashboard';

import styles from './page.module.css';

type MailFolder = 'inbox' | 'priority' | 'followups' | 'sent' | 'drafts';
type MailMessageCategory = Exclude<MailFolder, 'drafts'>;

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
  thread_id?: string | null;
  from: string;
  senderName: string;
  senderEmail?: string | null;
  subject: string;
  preview: string;
  body: string;
  htmlBody?: string | null;
  receivedAt: string;
  receivedLabel: string;
  categories: MailMessageCategory[];
  sourceLabel: string;
  webLink?: string | null;
  attachments: MailAttachment[];
};

type MailAttachment = {
  id: string;
  filename: string;
  mime_type?: string | null;
  size?: number | null;
  is_inline?: boolean;
  saved_download_id?: string | null;
  saved_download_app_url?: string | null;
};

type ExternalMailMessage = {
  id?: string | null;
  thread_id?: string | null;
  from_?: string | null;
  subject?: string | null;
  preview?: string | null;
  body?: string | null;
  html_body?: string | null;
  received_at?: string | null;
  web_link?: string | null;
  attachments?: MailAttachment[] | null;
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

type MailSignatureLogo = {
  id: string;
  filename: string;
  mime_type: string;
  file_url: string;
  app_url: string;
};

type MailSignatureSettings = {
  sign_off?: string | null;
  name?: string | null;
  title?: string | null;
  mls_id?: string | null;
  phone?: string | null;
  brokerage_label?: string | null;
  sender_email?: string | null;
  text_preview: string;
  html_preview: string;
  logo?: MailSignatureLogo | null;
};

type MailSendResponse = {
  draft: MailDraft;
  provider: string;
  account_email?: string | null;
  external_id?: string | null;
  web_link?: string | null;
};

type MailAttachmentSaveResponse = {
  provider?: string | null;
  account_email?: string | null;
  message_id: string;
  attachment_id: string;
  already_saved: boolean;
  download: {
    id: string;
    filename: string;
    app_url: string;
  };
};

type MailReplyDraftResponse = {
  subject: string;
  body: string;
  context_scope: string[];
  fallback_used: boolean;
};

type InlineWriterSuggestion = MailReplyDraftResponse & {
  instruction: string;
};

const EMPTY_COMPOSER = {
  draft_id: '',
  to_email: '',
  subject: '',
  body: '',
  tone: 'professional and warm',
};

const EMPTY_SIGNATURE: MailSignatureSettings = {
  sign_off: '',
  name: '',
  title: '',
  mls_id: '',
  phone: '',
  brokerage_label: '',
  sender_email: '',
  text_preview: '',
  html_preview: '',
  logo: null,
};

const INLINE_WRITER_QUICK_ACTIONS = [
  { label: 'Regenerate', instruction: 'Regenerate the reply' },
  { label: 'Shorter', instruction: 'Make it shorter' },
  { label: 'Warmer', instruction: 'Make it warmer' },
  { label: 'More direct', instruction: 'Make it more direct' },
  { label: 'Ask for timeline', instruction: 'Ask for a clear timeline in the reply' },
] as const;

const MAIL_SETUP_BENEFITS = [
  {
    title: 'See live inbox and sent mail',
    description: 'Connect one provider to keep inbound and outbound history in the same workflow surface.',
  },
  {
    title: 'Draft replies with thread context',
    description: 'Reply generation and follow-up drafting stay grounded in the real message thread.',
  },
  {
    title: 'Save attachments straight to Downloads',
    description: 'Pull provider attachments into the shared file shelf without leaving the mailbox.',
  },
] as const;

const PRIORITY_KEYWORDS = [
  'urgent',
  'priority',
  'asap',
  'security alert',
  'deadline',
  'contract',
  'offer',
  'inspection',
  'closing',
  'disclosure',
  'loan',
  'action required',
  'important',
];

const FOLLOWUP_KEYWORDS = [
  'follow up',
  'follow-up',
  'showing',
  'tour',
  'appointment',
  'meeting',
  'call',
  'schedule',
  'availability',
  'next steps',
  'open house',
  'property',
  'listing',
  'reply',
];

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

function resolveMailAssetUrl(value: string): string {
  const candidate = (value || '').trim();
  if (!candidate) return candidate;
  if (candidate.startsWith('/api/')) {
    return resolveApiUrl(candidate);
  }
  const localApiMatch = candidate.match(/^https?:\/\/(?:localhost|127(?:\.\d+){3}|0\.0\.0\.0)(?::\d+)?(\/api\/.*)$/i);
  if (localApiMatch?.[1]) {
    return resolveApiUrl(localApiMatch[1]);
  }
  return candidate;
}

function normalizeSignatureHtmlPreview(htmlPreview: string, logo: MailSignatureLogo | null): string {
  if (!htmlPreview || !logo?.file_url) {
    return htmlPreview;
  }
  const resolvedLogoUrl = resolveApiUrl(logo.file_url);
  if (!/<img\b/i.test(htmlPreview)) {
    return htmlPreview;
  }
  return htmlPreview.replace(/(<img\b[^>]*\bsrc=")([^"]*)(")/i, `$1${resolvedLogoUrl}$3`);
}

function normalizeMailHtmlBody(htmlBody: string | null | undefined): string {
  const candidate = (htmlBody || '').trim();
  if (!candidate) return '';
  if (typeof DOMParser === 'undefined') {
    return candidate.replace(/<script[\s\S]*?<\/script>/gi, '');
  }

  const parser = new DOMParser();
  const documentRoot = parser.parseFromString(candidate, 'text/html');

  documentRoot.querySelectorAll('script, iframe, object, embed, base, form, input, button, textarea, select').forEach((element) => {
    element.remove();
  });

  documentRoot.querySelectorAll<HTMLElement>('*').forEach((element) => {
    Array.from(element.attributes).forEach((attribute) => {
      if (/^on/i.test(attribute.name)) {
        element.removeAttribute(attribute.name);
      }
    });
  });

  documentRoot.querySelectorAll<HTMLElement>('[src]').forEach((element) => {
    const value = element.getAttribute('src');
    if (!value) return;
    element.setAttribute('src', resolveMailAssetUrl(value));
  });

  documentRoot.querySelectorAll<HTMLAnchorElement>('a[href]').forEach((anchor) => {
    const value = anchor.getAttribute('href');
    if (value) {
      anchor.setAttribute('href', resolveMailAssetUrl(value));
    }
    anchor.setAttribute('target', '_blank');
    anchor.setAttribute('rel', 'noreferrer noopener');
  });

  const bodyMarkup = documentRoot.body?.innerHTML?.trim() || candidate;
  return [
    '<!doctype html>',
    '<html>',
    '<head>',
    '<meta charset="utf-8" />',
    '<meta name="viewport" content="width=device-width, initial-scale=1" />',
    '<style>',
    'html,body{margin:0;padding:0;background:#fff;color:#111;}',
    'body{font:16px/1.6 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;}',
    'img{max-width:100%;height:auto;}',
    'table{max-width:100%;}',
    'a{color:#1a73e8;}',
    '</style>',
    '</head>',
    `<body>${bodyMarkup}</body>`,
    '</html>',
  ].join('');
}

function hydrateSignatureSettings(signatureData: MailSignatureSettings): MailSignatureSettings {
  const logo = signatureData.logo || null;
  return {
    ...EMPTY_SIGNATURE,
    ...signatureData,
    sign_off: signatureData.sign_off || '',
    name: signatureData.name || '',
    title: signatureData.title || '',
    mls_id: signatureData.mls_id || '',
    phone: signatureData.phone || '',
    brokerage_label: signatureData.brokerage_label || '',
    sender_email: signatureData.sender_email || '',
    text_preview: signatureData.text_preview || '',
    html_preview: normalizeSignatureHtmlPreview(signatureData.html_preview || '', logo),
    logo,
  };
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
  const locale = getClientLocale();
  if (mode === 'compact') {
    return formatDateOnlyValue(parsed, locale, { month: 'short', day: 'numeric' }) || value;
  }
  return formatDateTimeValue(parsed, locale, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }) || value;
}

function openAssistantContext(prompt: string, context?: Record<string, unknown>) {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt, context: context || { route: '/mail' } } }));
}

function includesAny(haystack: string, terms: string[]) {
  return terms.some((term) => haystack.includes(term));
}

function getFolderLabel(folder: MailFolder) {
  switch (folder) {
    case 'inbox':
      return 'Inbox';
    case 'priority':
      return 'Priority';
    case 'followups':
      return 'Follow-ups';
    case 'sent':
      return 'Sent';
    case 'drafts':
      return 'Drafts';
    default:
      return 'Inbox';
  }
}

function getFolderHint(folder: MailFolder, connectedProvider: boolean, hasProviderMail: boolean) {
  switch (folder) {
    case 'inbox':
      return connectedProvider || hasProviderMail ? 'all synced mail' : 'connect a provider';
    case 'priority':
      return 'important first';
    case 'followups':
      return 'needs reply';
    case 'sent':
      return connectedProvider ? 'delivered mail' : 'connect a provider';
    case 'drafts':
      return 'saved work';
    default:
      return '';
  }
}

function getFolderSubtitle(folder: MailFolder, connectedProvider: boolean, hasProviderMail: boolean) {
  switch (folder) {
    case 'inbox':
      return connectedProvider || hasProviderMail
        ? 'Live provider mail stays front and center here.'
        : 'Connect Gmail or Outlook to make inbox the primary work surface.';
    case 'priority':
      return 'Messages and workflow items that deserve attention first.';
    case 'followups':
      return 'Threads tied to next steps, replies, and active client movement.';
    case 'sent':
      return connectedProvider ? 'Recent outgoing mail from your connected provider.' : 'Connect Gmail or Outlook to see what you have already sent.';
    case 'drafts':
      return 'Saved drafts ready to refine, attach, send, or delete.';
    default:
      return '';
  }
}

function getEmptyStateCopy(folder: MailFolder, connectedProvider: boolean) {
  switch (folder) {
    case 'inbox':
      return connectedProvider ? 'No inbox messages are synced yet.' : 'Connect a mail provider to turn this into a live inbox.';
    case 'priority':
      return 'Nothing is flagged as priority right now.';
    case 'followups':
      return 'No follow-up threads are waiting on you right now.';
    case 'sent':
      return connectedProvider ? 'No sent messages are synced yet.' : 'Connect a mail provider to load your sent mail.';
    case 'drafts':
      return 'No saved drafts yet. Start a new compose and save it here.';
    default:
      return 'Nothing to show right now.';
  }
}

function formatFolderCount(folder: MailFolder, count: number) {
  switch (folder) {
    case 'followups':
      return `${count} ${count === 1 ? 'thread' : 'threads'}`;
    case 'drafts':
      return `${count} saved`;
    default:
      return `${count} ${count === 1 ? 'message' : 'messages'}`;
  }
}

function formatStatusLabel(status: string | null | undefined) {
  const normalized = (status || 'draft').replace(/[_-]+/g, ' ').trim();
  if (!normalized) return 'Draft';
  return normalized
    .split(' ')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}

function summarizeDraftAttachments(draft: MailDraft) {
  const proposalCount = draft.proposal_sheets?.length || 0;
  const fileCount = draft.download_attachments?.length || 0;
  const total = proposalCount + fileCount;
  if (!total) return null;
  return total === 1 ? '1 attachment' : `${total} attachments`;
}

function classifyProviderMessage(message: ExternalMailMessage, hotLeadNames: string[]): MailMessageCategory[] {
  const haystack = [message.from_, message.subject, message.preview].map((value) => normalizeMailText(value || '').toLowerCase()).join(' ');
  const categories: MailMessageCategory[] = ['inbox'];

  if (includesAny(haystack, PRIORITY_KEYWORDS)) {
    categories.push('priority');
  }
  if (includesAny(haystack, FOLLOWUP_KEYWORDS) || hotLeadNames.some((leadName) => leadName && haystack.includes(leadName))) {
    categories.push('followups');
  }

  return [...new Set(categories)];
}

function buildProviderMessage(
  message: ExternalMailMessage,
  index: number,
  fallbackParty: string,
  categories: MailMessageCategory[],
  sourceLabel: string,
  prefix: string,
) {
  const sender = parseSender(message.from_ || fallbackParty);
  const cleanedPreview = stripQuotedReply(normalizeMailText(message.preview || 'No preview available.')) || 'No preview available.';
  const cleanedBody = stripQuotedReply(normalizeMailText(message.body || message.preview || 'No preview available.')) || cleanedPreview;
  const receivedAt = message.received_at || new Date().toISOString();

  return {
    id: message.id || `${prefix}-${index}`,
    thread_id: message.thread_id || null,
    from: sender.from,
    senderName: sender.senderName,
    senderEmail: sender.senderEmail,
    subject: normalizeMailText(message.subject || 'No subject'),
    preview: cleanedPreview,
    body: cleanedBody,
    htmlBody: normalizeMailHtmlBody(message.html_body),
    receivedAt,
    receivedLabel: formatMailTimestamp(receivedAt, 'compact'),
    categories,
    sourceLabel,
    webLink: message.web_link,
    attachments: (message.attachments || []).map((attachment) => ({
      id: String(attachment.id || ''),
      filename: String(attachment.filename || 'attachment'),
      mime_type: attachment.mime_type || 'application/octet-stream',
      size: typeof attachment.size === 'number' ? attachment.size : null,
      is_inline: Boolean(attachment.is_inline),
      saved_download_id: attachment.saved_download_id || null,
      saved_download_app_url: attachment.saved_download_app_url || null,
    })),
  } satisfies MailMessage;
}

function formatAttachmentSize(value: number | null | undefined): string {
  if (!value || value <= 0) return '';
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${Math.round(value / 102.4) / 10} KB`;
  return `${Math.round(value / (1024 * 102.4)) / 10} MB`;
}

function buildReplyComposer(selected: MailMessage, isSentView: boolean) {
  return {
    draft_id: '',
    to_email: normalizeEmailAddress(selected.senderEmail),
    subject: selected.subject.toLowerCase().startsWith('re:') ? selected.subject : `Re: ${selected.subject}`,
    body: isSentView ? `Hi${selected.senderName ? ` ${selected.senderName}` : ''},\n\n` : '',
    tone: 'professional and warm',
  };
}

function shouldDisplayMessageAttachment(attachment: MailAttachment): boolean {
  const filename = (attachment.filename || '').trim();
  if (!filename) return false;
  const loweredName = filename.toLowerCase();
  const mimeType = (attachment.mime_type || '').toLowerCase();
  if (attachment.is_inline && mimeType.startsWith('image/')) {
    return false;
  }
  if (
    attachment.is_inline &&
    /\.(png|jpe?g|gif|webp|svg)$/i.test(loweredName) &&
    /(logo|signature|image\d*|icon|banner)/i.test(loweredName)
  ) {
    return false;
  }
  return true;
}

function MailHtmlFrame({ htmlBody }: { htmlBody: string }) {
  const frameRef = useRef<HTMLIFrameElement | null>(null);
  const [frameHeight, setFrameHeight] = useState(520);

  useEffect(() => {
    setFrameHeight(520);
  }, [htmlBody]);

  useEffect(() => {
    if (!htmlBody) return undefined;

    let cancelled = false;
    const syncFrameHeight = () => {
      const frame = frameRef.current;
      const doc = frame?.contentDocument;
      if (!doc) return;
      const measuredHeight = Math.max(doc.body?.scrollHeight || 0, doc.documentElement?.scrollHeight || 0, 320);
      if (measuredHeight > 0) {
        setFrameHeight((currentHeight) => (Math.abs(currentHeight - measuredHeight) > 4 ? measuredHeight : currentHeight));
      }
    };

    const timers = [0, 120, 400, 1200].map((delay) =>
      window.setTimeout(() => {
        if (!cancelled) {
          syncFrameHeight();
        }
      }, delay),
    );

    return () => {
      cancelled = true;
      timers.forEach((timer) => window.clearTimeout(timer));
    };
  }, [htmlBody]);

  return (
    <div className={styles.readerHtmlShell}>
      <iframe
        ref={frameRef}
        title="HTML email preview"
        className={styles.readerHtmlFrame}
        sandbox="allow-popups allow-popups-to-escape-sandbox allow-same-origin"
        referrerPolicy="no-referrer"
        srcDoc={htmlBody}
        style={{ height: `${frameHeight}px` }}
      />
    </div>
  );
}

export default function MailPage() {
  const [integrations, setIntegrations] = useState<MailIntegrationSummary | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [externalMail, setExternalMail] = useState<ExternalMailPayload | null>(null);
  const [sentMail, setSentMail] = useState<ExternalMailPayload | null>(null);
  const [drafts, setDrafts] = useState<MailDraft[]>([]);
  const [signature, setSignature] = useState<MailSignatureSettings>(EMPTY_SIGNATURE);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [composer, setComposer] = useState(EMPTY_COMPOSER);
  const [composerOpen, setComposerOpen] = useState(false);
  const [busy, setBusy] = useState<'save' | 'send' | 'attach' | 'delete' | null>(null);
  const [signatureBusy, setSignatureBusy] = useState<'save' | 'upload' | 'remove' | null>(null);
  const [savingAttachmentId, setSavingAttachmentId] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeFolder, setActiveFolder] = useState<MailFolder | null>(null);
  const [showRecipientValidation, setShowRecipientValidation] = useState(false);
  const [inlineWriterPrompt, setInlineWriterPrompt] = useState('');
  const [inlineWriterBusy, setInlineWriterBusy] = useState(false);
  const [inlineWriterError, setInlineWriterError] = useState<string | null>(null);
  const [inlineWriterMessageId, setInlineWriterMessageId] = useState<string | null>(null);
  const [inlineWriterResult, setInlineWriterResult] = useState<MailReplyDraftResponse | null>(null);
  const [inlineWriterSuggestion, setInlineWriterSuggestion] = useState<InlineWriterSuggestion | null>(null);
  const [inlineWriterLastAppliedBody, setInlineWriterLastAppliedBody] = useState('');
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const attachmentInputRef = useRef<HTMLInputElement | null>(null);
  const signatureLogoInputRef = useRef<HTMLInputElement | null>(null);
  const recipientInputRef = useRef<HTMLInputElement | null>(null);
  const composerRef = useRef(EMPTY_COMPOSER);

  function resetInlineWriter() {
    setInlineWriterPrompt('');
    setInlineWriterBusy(false);
    setInlineWriterError(null);
    setInlineWriterMessageId(null);
    setInlineWriterResult(null);
    setInlineWriterSuggestion(null);
    setInlineWriterLastAppliedBody('');
  }

  function applyInlineWriterDraft(reply: MailReplyDraftResponse) {
    const nextComposer = {
      ...composerRef.current,
      subject: reply.subject,
      body: reply.body,
    };
    composerRef.current = nextComposer;
    setComposer(() => ({
      ...nextComposer,
    }));
    setInlineWriterResult(reply);
    setInlineWriterLastAppliedBody(reply.body);
    setInlineWriterSuggestion(null);
    setInlineWriterError(null);
  }

  function upsertDraftState(draft: MailDraft) {
    setDrafts((current) => {
      const remaining = current.filter((item) => item.id !== draft.id);
      return [draft, ...remaining];
    });
  }

  function removeDraftState(draftId: string) {
    setDrafts((current) => current.filter((item) => item.id !== draftId));
  }

  function markMessageAttachmentSaved(messageId: string, attachmentId: string, download: { id: string; app_url: string }) {
    const updatePayload = (payload: ExternalMailPayload | null) => {
      if (!payload) return payload;
      return {
        ...payload,
        messages: payload.messages.map((message) => {
          if (message.id !== messageId) {
            return message;
          }
          return {
            ...message,
            attachments: (message.attachments || []).map((attachment) =>
              attachment.id !== attachmentId
                ? attachment
                : {
                    ...attachment,
                    saved_download_id: download.id,
                    saved_download_app_url: `${download.app_url}&preview=1`,
                  },
            ),
          };
        }),
      };
    };

    setExternalMail((current) => updatePayload(current));
    setSentMail((current) => updatePayload(current));
  }

  async function loadMailData() {
    const [integrationData, dashboardData, externalMailData, sentMailData, draftData, signatureData] = await Promise.all([
      fetchJson<MailIntegrationSummary>('/integrations/mail'),
      fetchJson<DashboardStats>('/dashboard/stats'),
      fetchJson<ExternalMailPayload>('/integrations/mail/messages').catch(() => ({ messages: [] })),
      fetchJson<ExternalMailPayload>('/integrations/mail/messages?folder=sent').catch(() => ({ messages: [] })),
      fetchJson<MailDraftList>('/integrations/mail/drafts').catch(() => ({ drafts: [] })),
      fetchJson<MailSignatureSettings>('/integrations/mail/signature').catch(() => EMPTY_SIGNATURE),
    ]);
    setIntegrations(integrationData);
    setStats(dashboardData);
    setExternalMail(externalMailData);
    setSentMail(sentMailData);
    setDrafts(draftData.drafts);
    setSignature(hydrateSignatureSettings(signatureData));
  }

  async function refreshMailData() {
    setRefreshing(true);
    try {
      await loadMailData();
      notifySuccess('Mail refreshed.');
    } catch (refreshError) {
      notifyError(refreshError instanceof Error ? refreshError.message : 'Unable to refresh mail.');
    } finally {
      setRefreshing(false);
    }
  }

  function applyDraftToComposer(draft: MailDraft) {
    resetInlineWriter();
    setComposerOpen(true);
    setShowRecipientValidation(false);
    setComposer({
      draft_id: draft.id,
      to_email: normalizeEmailAddress(draft.to_email),
      subject: draft.subject,
      body: draft.body,
      tone: draft.tone || 'professional and warm',
    });
  }

  function startNewComposer(preset?: Partial<typeof EMPTY_COMPOSER>) {
    resetInlineWriter();
    setComposerOpen(true);
    setActiveFolder('drafts');
    setShowRecipientValidation(false);
    setComposer({
      ...EMPTY_COMPOSER,
      ...(preset || {}),
      to_email: normalizeEmailAddress(preset?.to_email),
    });
  }

  async function openDraft(draftId: string, draftOverride?: MailDraft) {
    try {
      if (draftOverride) {
        setActiveFolder('drafts');
        applyDraftToComposer(draftOverride);
        return;
      }
      const draft = await fetchJson<MailDraft>(`/integrations/mail/drafts/${draftId}`);
      setActiveFolder('drafts');
      applyDraftToComposer(draft);
    } catch (draftError) {
      notifyError(draftError instanceof Error ? draftError.message : 'Unable to open draft.');
    }
  }

  async function requestInlineWriterDraft(message: MailMessage, instruction: string) {
    setInlineWriterBusy(true);
    setInlineWriterError(null);
    const existingDraftBody = instruction ? composerRef.current.body.trim() : '';
    try {
      const reply = await sendJson<MailReplyDraftResponse>(`/integrations/mail/messages/${message.id}/reply-draft`, {
        thread_id: message.thread_id || '',
        instruction,
        existing_draft_body: existingDraftBody,
        include_app_context: true,
      });
      setInlineWriterResult(reply);
      const hasManualEdits = Boolean(composerRef.current.body.trim()) && composerRef.current.body !== inlineWriterLastAppliedBody;
      if (hasManualEdits) {
        setInlineWriterSuggestion({ ...reply, instruction });
      } else {
        applyInlineWriterDraft(reply);
      }
    } catch (replyError) {
      const messageText = replyError instanceof Error ? replyError.message : 'Unable to draft a reply right now.';
      setInlineWriterError(messageText);
      notifyError(messageText);
    } finally {
      setInlineWriterBusy(false);
    }
  }

  function startInlineReplyComposer(message: MailMessage, isSentView: boolean) {
    const baseComposer = buildReplyComposer(message, isSentView);
    resetInlineWriter();
    composerRef.current = baseComposer;
    setComposerOpen(true);
    setShowRecipientValidation(false);
    setComposer(baseComposer);
    setInlineWriterMessageId(message.id);
    if (isSentView) {
      return;
    }
    void requestInlineWriterDraft(message, '');
  }

  useEffect(() => {
    loadMailData().catch((loadError: Error) => {
      setError(loadError.message);
      notifyError(loadError.message);
    });
  }, []);

  useEffect(() => {
    composerRef.current = composer;
  }, [composer]);

  useEffect(() => {
    const draftId = new URLSearchParams(window.location.search).get('draft');
    const workflow = consumeAssistantWorkflow();
    if (workflow?.type === 'mail.draft') {
      openDraft(workflow.draft_id);
      return;
    }
    if (workflow?.type === 'mail.compose') {
      startNewComposer({
        to_email: workflow.to_email || '',
        subject: workflow.subject || '',
        body: workflow.body || '',
      });
      return;
    }
    if (draftId) {
      openDraft(draftId);
    }
  }, []);

  const connectedProvider = integrations?.providers.find((provider) => provider.connected) || null;
  const connectableProviders = integrations?.providers.filter((provider) => provider.configured) || [];
  const hasProviderMail = Boolean(externalMail?.messages?.length);
  const resolvedActiveFolder: MailFolder = activeFolder ?? (hasProviderMail || connectedProvider ? 'inbox' : 'priority');
  const normalizedRecipient = normalizeEmailAddress(composer.to_email);
  const recipientValidationMessage = showRecipientValidation ? getEmailValidationMessage(normalizedRecipient) : null;
  const composerHasContent = Boolean(normalizedRecipient || composer.subject.trim() || composer.body.trim());
  const hasUnsavedComposer = composerHasContent && !composer.draft_id;
  const showMailboxSetupWorkbench =
    !connectedProvider && !hasProviderMail && resolvedActiveFolder !== 'drafts' && connectableProviders.length > 0;

  const inboxMessages = useMemo<MailMessage[]>(() => {
    const hotLeadNames = (stats?.hot_leads || [])
      .map((lead) => normalizeMailText(lead.name || '').toLowerCase())
      .filter(Boolean);

    const providerMessages = (externalMail?.messages || []).map((message, index) => {
      return buildProviderMessage(message, index, externalMail?.account_email || 'Connected inbox', classifyProviderMessage(message, hotLeadNames), 'Inbox', 'external');
    });

    const workflowMessages: MailMessage[] = [];

    if (stats) {
      workflowMessages.push(
        ...stats.recommendations.slice(0, 4).map((item) => {
          const receivedAt = item.acknowledged_at || new Date().toISOString();
          return {
            id: `rec-${item.id}`,
            from: 'Command Center',
            senderName: 'Command Center',
            senderEmail: null,
            subject: normalizeMailText(item.title),
            preview: stripQuotedReply(normalizeMailText(item.reason)),
            body: stripQuotedReply(normalizeMailText(item.reason)),
            receivedAt,
            receivedLabel: formatMailTimestamp(receivedAt, 'compact'),
            categories: ['priority'],
            sourceLabel: 'Assistant',
            attachments: [],
          } satisfies MailMessage;
        }),
      );

      workflowMessages.push(
        ...stats.hot_leads.slice(0, 4).map((lead) => {
          const receivedAt = lead.last_contacted_at || lead.created_at;
          return {
            id: `lead-${lead.id}`,
            from: lead.name,
            senderName: lead.name,
            senderEmail: null,
            subject: normalizeMailText(lead.next_best_action || `Follow up with ${lead.name}`),
            preview: stripQuotedReply(normalizeMailText(lead.property_address || lead.notes || 'Lead conversation ready for reply.')),
            body: stripQuotedReply(normalizeMailText(lead.property_address || lead.notes || 'Lead conversation ready for reply.')),
            receivedAt,
            receivedLabel: formatMailTimestamp(receivedAt, 'compact'),
            categories: ['followups'],
            sourceLabel: 'Lead',
            attachments: [],
          } satisfies MailMessage;
        }),
      );

      workflowMessages.push(
        ...stats.at_risk_deals.slice(0, 4).map((deal) => {
          const receivedAt = deal.updated_at || deal.created_at;
          return {
            id: `deal-${deal.id}`,
            from: deal.client_name || deal.title,
            senderName: deal.client_name || deal.title,
            senderEmail: null,
            subject: normalizeMailText(deal.next_action || 'Pipeline recovery required'),
            preview: stripQuotedReply(normalizeMailText(`${deal.confidence_label || 'Watch this deal closely'} | ${deal.days_in_stage} days in stage`)),
            body: stripQuotedReply(normalizeMailText(`${deal.confidence_label || 'Watch this deal closely'} | ${deal.days_in_stage} days in stage`)),
            receivedAt,
            receivedLabel: formatMailTimestamp(receivedAt, 'compact'),
            categories: ['priority'],
            sourceLabel: 'Pipeline',
            attachments: [],
          } satisfies MailMessage;
        }),
      );
    }

    return [...providerMessages, ...workflowMessages].sort((a, b) => new Date(b.receivedAt).getTime() - new Date(a.receivedAt).getTime());
  }, [externalMail, stats]);

  const sentMessages = useMemo<MailMessage[]>(
    () =>
      (sentMail?.messages || [])
        .map((message, index) => buildProviderMessage(message, index, sentMail?.account_email || 'Sent mail', ['sent'], 'Sent', 'sent'))
        .sort((a, b) => new Date(b.receivedAt).getTime() - new Date(a.receivedAt).getTime()),
    [sentMail],
  );

  const savedDrafts = useMemo(
    () =>
      drafts
        .filter((draft) => (draft.status || 'draft').toLowerCase() !== 'sent')
        .sort((a, b) => {
          const left = new Date(a.updated_at || a.created_at || 0).getTime();
          const right = new Date(b.updated_at || b.created_at || 0).getTime();
          return right - left;
        }),
    [drafts],
  );

  const filteredMessages = useMemo(() => {
    if (resolvedActiveFolder === 'drafts') return [];
    if (resolvedActiveFolder === 'sent') return sentMessages;
    return inboxMessages.filter((message) => message.categories.includes(resolvedActiveFolder));
  }, [inboxMessages, resolvedActiveFolder, sentMessages]);

  const folderCounts = useMemo(
    () => ({
      inbox: inboxMessages.filter((message) => message.categories.includes('inbox')).length,
      priority: inboxMessages.filter((message) => message.categories.includes('priority')).length,
      followups: inboxMessages.filter((message) => message.categories.includes('followups')).length,
      sent: sentMessages.length,
      drafts: savedDrafts.length,
    }),
    [inboxMessages, savedDrafts, sentMessages],
  );

  const draftQueuePreview = useMemo(() => savedDrafts.slice(0, 2), [savedDrafts]);

  useEffect(() => {
    if (resolvedActiveFolder === 'drafts') return;
    if (!filteredMessages.length) {
      setSelectedId(null);
      return;
    }
    if (!selectedId || !filteredMessages.some((message) => message.id === selectedId)) {
      setSelectedId(filteredMessages[0].id);
    }
  }, [filteredMessages, resolvedActiveFolder, selectedId]);

  useEffect(() => {
    if (resolvedActiveFolder !== 'drafts') return;

    if (hasUnsavedComposer) {
      if (!composerOpen) {
        setComposerOpen(true);
      }
      return;
    }

    if (composer.draft_id && savedDrafts.some((draft) => draft.id === composer.draft_id)) {
      if (!composerOpen) {
        setComposerOpen(true);
      }
      return;
    }

    if (composer.draft_id && composerOpen) {
      return;
    }

    if (!savedDrafts.length) {
      if (composer.draft_id) {
        setComposer(EMPTY_COMPOSER);
        setComposerOpen(false);
      }
      return;
    }

    applyDraftToComposer(savedDrafts[0]);
  }, [resolvedActiveFolder, savedDrafts, composer.draft_id, composerOpen, hasUnsavedComposer]);

  const selected = resolvedActiveFolder === 'drafts' ? null : filteredMessages.find((item) => item.id === selectedId) || null;
  const activeDraft = savedDrafts.find((draft) => draft.id === composer.draft_id) || drafts.find((draft) => draft.id === composer.draft_id) || null;
  const listCount = resolvedActiveFolder === 'drafts' ? savedDrafts.length : filteredMessages.length;
  const rightModeLabel = composerOpen ? (activeDraft ? formatStatusLabel(activeDraft.status) : 'Unsaved draft') : selected ? 'Thread' : resolvedActiveFolder === 'drafts' ? 'Draft mode' : 'Reader';
  const inlineWriterAvailable = composerOpen && Boolean(inlineWriterMessageId);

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
    const recipient = normalizeEmailAddress(composer.to_email);
    setBusy('save');
    try {
      const saved = await sendJson<MailDraft>('/integrations/mail/drafts', {
        draft_id: composer.draft_id || undefined,
        to_email: recipient || null,
        subject: composer.subject,
        body: composer.body,
        tone: composer.tone,
      });
      upsertDraftState(saved);
      setComposer((current) => ({ ...current, draft_id: saved.id }));
      setActiveFolder('drafts');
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
    const recipient = normalizeEmailAddress(composer.to_email);
    const saved = await sendJson<MailDraft>('/integrations/mail/drafts', {
      draft_id: undefined,
      to_email: recipient || null,
      subject: composer.subject.trim() || 'Attachment draft',
      body: composer.body.trim() || 'Please see attached.',
      tone: composer.tone,
    });
    upsertDraftState(saved);
    setComposer((current) => ({
      ...current,
      draft_id: saved.id,
      subject: current.subject || saved.subject,
      body: current.body || saved.body,
    }));
    setActiveFolder('drafts');
    await loadMailData();
    return saved.id;
  }

  async function sendDraft() {
    const recipient = normalizeEmailAddress(composer.to_email);
    const validationMessage = getEmailValidationMessage(recipient);
    if (validationMessage) {
      setShowRecipientValidation(true);
      recipientInputRef.current?.focus();
      return;
    }
    setBusy('send');
    try {
      const draftId = composer.draft_id || (
        await sendJson<MailDraft>('/integrations/mail/drafts', {
          to_email: recipient || null,
          subject: composer.subject,
          body: composer.body,
          tone: composer.tone,
        })
      ).id;
      if (composer.draft_id) {
        await sendJson<MailDraft>('/integrations/mail/drafts', {
          draft_id: composer.draft_id,
          to_email: recipient || null,
          subject: composer.subject,
          body: composer.body,
          tone: composer.tone,
        });
      }
      const sent = await sendJson<MailSendResponse>(`/integrations/mail/drafts/${draftId}/send`, {});
      removeDraftState(draftId);
      await loadMailData();
      setComposer(EMPTY_COMPOSER);
      setComposerOpen(false);
      setShowRecipientValidation(false);
      resetInlineWriter();
      if (hasProviderMail || connectedProvider) {
        setActiveFolder('sent');
      }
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
      setShowRecipientValidation(false);
      resetInlineWriter();
      notifySuccess('Draft discarded.');
      return;
    }

    await deleteSavedDraft(composer.draft_id, { closeComposer: true });
  }

  async function deleteSavedDraft(draftId: string, options?: { closeComposer?: boolean }) {
    setBusy('delete');
    try {
      await fetchJson<{ id: string; deleted: boolean }>(`/integrations/mail/drafts/${draftId}`, { method: 'DELETE' });
      removeDraftState(draftId);
      if (options?.closeComposer || composer.draft_id === draftId) {
        setComposer(EMPTY_COMPOSER);
        setComposerOpen(false);
        setShowRecipientValidation(false);
        resetInlineWriter();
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
        upsertDraftState(latestDraft);
        setComposer((current) => ({ ...current, draft_id: latestDraft.id }));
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

  async function saveSignature() {
    setSignatureBusy('save');
    try {
      const saved = await updateJson<MailSignatureSettings>('/integrations/mail/signature', {
        sign_off: signature.sign_off || null,
        name: signature.name || null,
        title: signature.title || null,
        mls_id: signature.mls_id || null,
        phone: signature.phone || null,
        brokerage_label: signature.brokerage_label || null,
        clear_logo: false,
      });
      setSignature(hydrateSignatureSettings(saved));
      notifySuccess('Signature saved.');
    } catch (signatureError) {
      notifyError(signatureError instanceof Error ? signatureError.message : 'Unable to save signature.');
    } finally {
      setSignatureBusy(null);
    }
  }

  async function removeSignatureLogo() {
    setSignatureBusy('remove');
    try {
      const saved = await updateJson<MailSignatureSettings>('/integrations/mail/signature', {
        sign_off: signature.sign_off || null,
        name: signature.name || null,
        title: signature.title || null,
        mls_id: signature.mls_id || null,
        phone: signature.phone || null,
        brokerage_label: signature.brokerage_label || null,
        clear_logo: true,
      });
      setSignature(hydrateSignatureSettings(saved));
      notifySuccess('Signature logo removed.');
    } catch (signatureError) {
      notifyError(signatureError instanceof Error ? signatureError.message : 'Unable to remove signature logo.');
    } finally {
      setSignatureBusy(null);
    }
  }

  async function handleSignatureLogoSelection(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setSignatureBusy('upload');
    try {
      const body = new FormData();
      body.append('file', file);
      const saved = await sendFormData<MailSignatureSettings>('/integrations/mail/signature/logo', body);
      setSignature(hydrateSignatureSettings(saved));
      notifySuccess(`${file.name} uploaded for the signature.`);
    } catch (signatureError) {
      notifyError(signatureError instanceof Error ? signatureError.message : 'Unable to upload signature logo.');
    } finally {
      if (signatureLogoInputRef.current) {
        signatureLogoInputRef.current.value = '';
      }
      setSignatureBusy(null);
    }
  }

  async function saveMessageAttachment(messageId: string, attachment: MailAttachment) {
    if (!attachment.id || attachment.saved_download_app_url) {
      return;
    }
    setSavingAttachmentId(attachment.id);
    try {
      const payload = await sendJson<MailAttachmentSaveResponse>(
        `/integrations/mail/messages/${messageId}/attachments/${attachment.id}/save`,
        {},
      );
      markMessageAttachmentSaved(messageId, attachment.id, {
        id: payload.download.id,
        app_url: payload.download.app_url,
      });
      notifySuccess(payload.already_saved ? 'Attachment already saved to Downloads.' : 'Attachment saved to Downloads.');
    } catch (saveError) {
      notifyError(saveError instanceof Error ? saveError.message : 'Unable to save attachment to Downloads.');
    } finally {
      setSavingAttachmentId(null);
    }
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>Mail</div>
          <h1 className={styles.title}>Inbox-first communication that stays connected to the rest of the app.</h1>
          <p className={styles.subtitle}>
            Keep live inbox work visible, move from triage to draft-send without losing context, and use the assistant only where it actually helps.
          </p>
        </div>
        <div className={styles.statusStrip}>
          <div className={styles.statusCard}>
            <span>Connected inbox</span>
            <strong>{connectedProvider?.label || 'No provider connected'}</strong>
            <p>{connectedProvider?.account_email || 'Connect Gmail or Outlook to make the inbox your primary communication surface.'}</p>
          </div>
          <div className={styles.statusCard}>
            <span>Current view</span>
            <strong>{getFolderLabel(resolvedActiveFolder)}</strong>
            <p>{listCount ? `${formatFolderCount(resolvedActiveFolder, listCount)} ready to work.` : getFolderSubtitle(resolvedActiveFolder, Boolean(connectedProvider), hasProviderMail)}</p>
          </div>
        </div>
      </section>

      <section className={styles.shell}>
        <aside className={styles.sidebar}>
          <div className={styles.panel}>
            <div className={styles.panelHeader}>
              <div className={styles.panelTitleGroup}>
                <h2>Folders</h2>
                <span>Mailbox navigation</span>
              </div>
            </div>
            <div className={styles.folderNav}>
              {(['inbox', 'priority', 'followups', 'sent', 'drafts'] as MailFolder[]).map((folder) => (
                <button
                  key={folder}
                  type="button"
                  className={`${styles.folderButton} ${resolvedActiveFolder === folder ? styles.folderButtonActive : ''}`}
                  aria-pressed={resolvedActiveFolder === folder}
                  onClick={() => setActiveFolder(folder)}
                >
                  <div className={styles.folderButtonCopy}>
                    <strong>{getFolderLabel(folder)}</strong>
                    <span className={styles.folderHint}>{getFolderHint(folder, Boolean(connectedProvider), hasProviderMail)}</span>
                  </div>
                  <span className={styles.folderCount}>{formatFolderCount(folder, folderCounts[folder])}</span>
                </button>
              ))}
            </div>
          </div>

          <div className={styles.panel}>
            <div className={styles.panelHeader}>
              <div className={styles.panelTitleGroup}>
                <h2>Providers</h2>
                <span>Quiet status, live connection controls</span>
              </div>
            </div>
            <div className={styles.providerStatus}>
              {integrations?.providers.map((provider) => (
                <div key={provider.provider} className={styles.providerStatusCard}>
                  <div className={styles.providerStatusTop}>
                    <div className={styles.providerIdentity}>
                      <strong>{provider.label}</strong>
                      <div className={styles.accountText}>
                        {provider.account_email || (provider.configured ? 'Ready to connect' : 'Needs env configuration')}
                      </div>
                    </div>
                    <span className={`${styles.providerBadge} ${provider.connected ? styles.providerBadgeLive : ''}`}>
                      {provider.connected ? 'Live' : provider.configured ? 'Ready' : 'Unavailable'}
                    </span>
                  </div>
                  <div className={styles.scopeText}>{summarizeScopes(provider.scopes)}</div>
                  <div className={styles.providerActions}>
                    <button type="button" className={styles.utilityButton} onClick={() => connectProvider(provider)} disabled={!provider.configured}>
                      {provider.connected ? 'Reconnect' : provider.configured ? 'Connect' : 'Configure env'}
                    </button>
                  </div>
                </div>
              ))}
              {error ? <div className={styles.empty}>Mail integration warning: {error}</div> : null}
            </div>
          </div>

          <div className={styles.panel}>
            <div className={styles.panelHeader}>
              <div className={styles.panelTitleGroup}>
                <h2>Draft Queue</h2>
                <span>Compact draft utility</span>
              </div>
              <div className={styles.actions}>
                <Link href="/downloads" className={styles.secondaryButton}>
                  Downloads
                </Link>
                <button type="button" className={styles.secondaryButton} onClick={() => startNewComposer()}>
                  Compose
                </button>
              </div>
            </div>
            <div className={styles.draftQueuePreview}>
              {draftQueuePreview.length ? (
                draftQueuePreview.map((draft) => (
                  <div key={draft.id} className={styles.draftQueueCard}>
                    <button type="button" className={styles.utilityCardButton} onClick={() => openDraft(draft.id, draft)}>
                      <div className={styles.utilityRow}>
                        <div className={styles.utilityMeta}>
                          <strong>{draft.to_email || 'Draft recipient'}</strong>
                          <span>{draft.subject || 'Untitled draft'}</span>
                        </div>
                        <span className={styles.folderCount}>{formatStatusLabel(draft.status)}</span>
                      </div>
                      <div className={styles.utilityPreview}>{draft.body.slice(0, 110) || 'No preview yet.'}</div>
                    </button>
                    <button
                      type="button"
                      className={styles.draftDeleteButton}
                      onClick={() => deleteSavedDraft(draft.id, { closeComposer: composer.draft_id === draft.id })}
                      disabled={busy === 'delete'}
                    >
                      {busy === 'delete' && composer.draft_id === draft.id ? 'Deleting…' : 'Delete'}
                    </button>
                  </div>
                ))
              ) : (
                <div className={styles.empty}>No saved drafts queued yet.</div>
              )}
              {savedDrafts.length > draftQueuePreview.length ? (
                <div className={styles.utilityFooterHint}>Showing {draftQueuePreview.length} of {savedDrafts.length} saved drafts.</div>
              ) : null}
            </div>
          </div>

          <div className={styles.panel}>
            <div className={styles.panelHeader}>
              <div className={styles.panelTitleGroup}>
                <h2>Signature</h2>
                <span>Per-agent email block</span>
              </div>
            </div>
            <div className={styles.signaturePanel}>
              <div className={styles.signatureHelp}>Signature is auto-applied on send and stays out of the draft body.</div>
              <div className={styles.signatureSender}>
                Sending as <strong>{signature.sender_email || 'your connected email once available'}</strong>
              </div>
              <div className={styles.signatureFields}>
                <label className={styles.signatureField}>
                  <span>Sign-off</span>
                  <input
                    aria-label="Sign-off"
                    className={styles.input}
                    name="sign_off"
                    value={signature.sign_off || ''}
                    onChange={(event) => setSignature((current) => ({ ...current, sign_off: event.target.value }))}
                    placeholder="Best regards,"
                  />
                </label>
                <label className={styles.signatureField}>
                  <span>Signature name</span>
                  <input
                    aria-label="Signature name"
                    className={styles.input}
                    name="name"
                    value={signature.name || ''}
                    onChange={(event) => setSignature((current) => ({ ...current, name: event.target.value }))}
                    placeholder="Agent name"
                  />
                </label>
                <label className={styles.signatureField}>
                  <span>Title</span>
                  <input
                    aria-label="Title"
                    className={styles.input}
                    name="title"
                    value={signature.title || ''}
                    onChange={(event) => setSignature((current) => ({ ...current, title: event.target.value }))}
                    placeholder="Realtor"
                  />
                </label>
                <label className={styles.signatureField}>
                  <span>MLS ID</span>
                  <input
                    aria-label="MLS ID"
                    className={styles.input}
                    name="mls_id"
                    spellCheck={false}
                    value={signature.mls_id || ''}
                    onChange={(event) => setSignature((current) => ({ ...current, mls_id: event.target.value }))}
                    placeholder="CA DRE 01234567"
                  />
                </label>
                <label className={styles.signatureField}>
                  <span>Phone</span>
                  <input
                    aria-label="Phone"
                    className={styles.input}
                    name="phone"
                    type="tel"
                    autoComplete="tel"
                    value={signature.phone || ''}
                    onChange={(event) => setSignature((current) => ({ ...current, phone: event.target.value }))}
                    placeholder="555-111-2222"
                  />
                </label>
                <label className={styles.signatureField}>
                  <span>Brokerage label</span>
                  <input
                    aria-label="Brokerage label"
                    className={styles.input}
                    name="brokerage_label"
                    value={signature.brokerage_label || ''}
                    onChange={(event) => setSignature((current) => ({ ...current, brokerage_label: event.target.value }))}
                    placeholder="Northstar Realty"
                  />
                </label>
              </div>
              <input
                ref={signatureLogoInputRef}
                type="file"
                aria-label="Upload signature logo"
                className={styles.hiddenInput}
                onChange={handleSignatureLogoSelection}
                accept="image/*"
              />
              <div className={styles.logoRow}>
                <div className={styles.logoMeta}>
                  <strong>{signature.logo?.filename || 'No logo uploaded'}</strong>
                  <span>{signature.logo ? 'One active logo is used on all outgoing emails.' : 'Optional image. Best for brokerage or personal branding marks.'}</span>
                </div>
                <div className={styles.actions}>
                  <button
                    type="button"
                    className={styles.secondaryButton}
                    onClick={() => signatureLogoInputRef.current?.click()}
                    disabled={signatureBusy !== null}
                  >
                    {signatureBusy === 'upload' ? 'Uploading…' : 'Upload Logo'}
                  </button>
                  {signature.logo ? (
                    <button type="button" className={styles.secondaryButton} onClick={removeSignatureLogo} disabled={signatureBusy !== null}>
                      {signatureBusy === 'remove' ? 'Removing…' : 'Remove Logo'}
                    </button>
                  ) : null}
                  <button type="button" className={styles.primaryButton} onClick={saveSignature} disabled={signatureBusy !== null}>
                    {signatureBusy === 'save' ? 'Saving…' : 'Save Signature'}
                  </button>
                </div>
              </div>
              <div className={styles.signaturePreviewGrid}>
                <div className={styles.signaturePreviewCard}>
                  <div className={styles.composerLabel}>Text preview</div>
                  <pre className={styles.signaturePreviewText}>{signature.text_preview || 'No signature preview yet.'}</pre>
                </div>
                <div className={styles.signaturePreviewCard}>
                  <div className={styles.composerLabel}>HTML preview</div>
                  <div
                    className={styles.signaturePreviewHtml}
                    dangerouslySetInnerHTML={{ __html: signature.html_preview || '<p>No signature preview yet.</p>' }}
                  />
                </div>
              </div>
            </div>
          </div>
        </aside>

        <section className={styles.messageList}>
          <div className={styles.listHeader}>
            <div className={styles.panelTitleGroup}>
              <span className={styles.listEyebrow}>Viewing</span>
              <h2>{getFolderLabel(resolvedActiveFolder)}</h2>
              <span>{getFolderSubtitle(resolvedActiveFolder, Boolean(connectedProvider), hasProviderMail)}</span>
            </div>
            <div className={styles.actions}>
              <button type="button" className={styles.secondaryButton} onClick={refreshMailData} disabled={refreshing}>
                {refreshing ? 'Refreshing...' : 'Refresh'}
              </button>
              <span className={styles.countPill}>{formatFolderCount(resolvedActiveFolder, listCount)}</span>
            </div>
          </div>
          {showMailboxSetupWorkbench ? (
            <section className={styles.emptyWorkbench}>
              <div className={styles.emptyWorkbenchCopy}>
                <span className={styles.listEyebrow}>Setup</span>
                <h2>Connect your first mailbox</h2>
                <p>
                  Choose Gmail or Outlook to turn this quiet center pane into a working inbox, keep sent history visible,
                  and move directly into replies and drafts.
                </p>
              </div>
              <div className={styles.actions}>
                {connectableProviders.map((provider) => (
                  <button
                    key={provider.provider}
                    type="button"
                    className={styles.primaryButton}
                    onClick={() => connectProvider(provider)}
                  >
                    Connect {provider.label}
                  </button>
                ))}
              </div>
              <div className={styles.setupChecklist}>
                {MAIL_SETUP_BENEFITS.map((benefit) => (
                  <article key={benefit.title} className={styles.setupBenefitCard}>
                    <strong>{benefit.title}</strong>
                    <p>{benefit.description}</p>
                  </article>
                ))}
              </div>
            </section>
          ) : resolvedActiveFolder === 'drafts' ? (
            <VirtualList
              items={savedDrafts}
              getKey={(draft) => draft.id}
              estimateItemHeight={140}
              gap={10}
              className={styles.messagePane}
              emptyState={<div className={styles.empty}>{getEmptyStateCopy('drafts', Boolean(connectedProvider))}</div>}
              renderItem={(draft) => {
                  const attachmentSummary = summarizeDraftAttachments(draft);
                  const updatedLabel = formatMailTimestamp(draft.updated_at || draft.created_at || null, 'compact');
                  return (
                    <button
                      key={draft.id}
                      type="button"
                      className={`${styles.messageRow} ${composer.draft_id === draft.id ? styles.messageRowActive : ''}`}
                      onClick={() => openDraft(draft.id, draft)}
                    >
                      <div className={styles.messageHeader}>
                        <div className={styles.senderBlock}>
                          <strong>{draft.to_email || 'Draft recipient'}</strong>
                          <span className={styles.senderEmail}>{formatStatusLabel(draft.status)}</span>
                        </div>
                        <span className={styles.messageTimestamp}>{updatedLabel || 'Saved'}</span>
                      </div>
                      <div className={styles.messageSubject}>{draft.subject || 'Untitled draft'}</div>
                      <div className={styles.messageMeta}>
                        <span className={`${styles.messageTag} ${styles.messageTagAccent}`}>Draft</span>
                        {attachmentSummary ? <span className={styles.messageTag}>{attachmentSummary}</span> : null}
                      </div>
                      <div className={styles.messagePreview}>{draft.body || 'No draft body yet.'}</div>
                    </button>
                  );
                }}
            />
          ) : (
            <VirtualList
              items={filteredMessages}
              getKey={(message) => message.id}
              estimateItemHeight={124}
              gap={10}
              className={styles.messagePane}
              emptyState={<div className={styles.empty}>{getEmptyStateCopy(resolvedActiveFolder, Boolean(connectedProvider))}</div>}
              renderItem={(message) => {
                const messageTags = [
                  <span key="source" className={styles.messageTag}>
                    {message.sourceLabel}
                  </span>,
                ];

                if (message.categories.includes('priority')) {
                  messageTags.push(
                    <span key="priority" className={`${styles.messageTag} ${styles.messageTagAccent}`}>
                      Priority
                    </span>,
                  );
                }

                if (message.categories.includes('followups')) {
                  messageTags.push(
                    <span key="followups" className={styles.messageTag}>
                      Follow-up
                    </span>,
                  );
                }

                return (
                  <button
                    key={message.id}
                    type="button"
                    className={`${styles.messageRow} ${selectedId === message.id ? styles.messageRowActive : ''}`}
                    onClick={() => {
                      resetInlineWriter();
                      setComposerOpen(false);
                      setSelectedId(message.id);
                    }}
                  >
                    <div className={styles.messageHeader}>
                      <div className={styles.senderBlock}>
                        <strong>{message.senderName}</strong>
                        {message.senderEmail ? <span className={styles.senderEmail}>{message.senderEmail}</span> : null}
                      </div>
                      <span className={styles.messageTimestamp}>{message.receivedLabel}</span>
                    </div>
                    <div className={styles.messageSubject}>{message.subject}</div>
                    <div className={styles.messageMeta}>{messageTags}</div>
                    <div className={styles.messagePreview}>{message.preview}</div>
                  </button>
                );
              }}
            />
          )}
        </section>

        <article className={styles.reader}>
          <div className={styles.listHeader}>
            <div className={styles.panelTitleGroup}>
              <span className={styles.listEyebrow}>{composerOpen ? 'Draft mode' : 'Selected thread'}</span>
              <h2>{composerOpen ? (activeDraft ? 'Draft ready to send' : 'Compose') : selected?.subject || (resolvedActiveFolder === 'drafts' ? 'Draft details' : 'Select a thread')}</h2>
              <span>
                {composerOpen
                  ? activeDraft
                    ? activeDraft.to_email || 'Saved draft without recipient yet'
                    : 'Create, save, attach, or send from this draft surface.'
                  : selected
                    ? selected.senderEmail
                      ? `${selected.senderName} <${selected.senderEmail}>`
                      : selected.senderName
                    : resolvedActiveFolder === 'drafts'
                      ? 'Select a saved draft from the center list or start a new compose.'
                      : 'Open a message to read it and work from it here.'}
              </span>
            </div>
            <span className={styles.countPill}>{rightModeLabel}</span>
          </div>

          {composerOpen ? (
            <div className={styles.readerBody}>
              <div className={styles.composer}>
                <div className={styles.composerLabel}>Provider-backed draft</div>
                <input
                  ref={recipientInputRef}
                  aria-label="Recipient email"
                  className={`${styles.input} ${recipientValidationMessage ? styles.inputError : ''}`}
                  name="to_email"
                  type="email"
                  autoComplete="email"
                  spellCheck={false}
                  value={composer.to_email}
                  onChange={(event) => setComposer((current) => ({ ...current, to_email: event.target.value }))}
                  onBlur={() => setShowRecipientValidation(true)}
                  placeholder="recipient@example.com"
                  aria-invalid={Boolean(recipientValidationMessage)}
                  aria-describedby={recipientValidationMessage ? 'mail-recipient-error' : undefined}
                />
                {recipientValidationMessage ? (
                  <div id="mail-recipient-error" className={styles.fieldError} role="alert">
                    {recipientValidationMessage}
                  </div>
                ) : null}
                <input
                  aria-label="Email subject"
                  className={styles.input}
                  name="subject"
                  value={composer.subject}
                  onChange={(event) => setComposer((current) => ({ ...current, subject: event.target.value }))}
                  placeholder="Subject"
                />
                {inlineWriterAvailable && selected ? (
                  <InlineMailWriterPanel
                    busy={inlineWriterBusy}
                    error={inlineWriterError}
                    latestReply={inlineWriterResult}
                    prompt={inlineWriterPrompt}
                    promptDisabled={inlineWriterBusy || !inlineWriterPrompt.trim()}
                    quickActions={INLINE_WRITER_QUICK_ACTIONS.map((action) => ({ ...action }))}
                    suggestion={inlineWriterSuggestion}
                    onApplySuggestion={() => {
                      if (inlineWriterSuggestion) {
                        applyInlineWriterDraft(inlineWriterSuggestion);
                      }
                    }}
                    onDismissSuggestion={() => setInlineWriterSuggestion(null)}
                    onPromptChange={setInlineWriterPrompt}
                    onQuickAction={(instruction) => void requestInlineWriterDraft(selected, instruction)}
                    onSubmitPrompt={() => void requestInlineWriterDraft(selected, inlineWriterPrompt.trim())}
                  />
                ) : null}
                <textarea
                  aria-label="Email body"
                  className={styles.textarea}
                  name="body"
                  value={composer.body}
                  onChange={(event) => setComposer((current) => ({ ...current, body: event.target.value }))}
                  placeholder="Write the email body…"
                />
                <input
                  ref={attachmentInputRef}
                  type="file"
                  aria-label="Attach draft files"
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
                              <a className={styles.secondaryButton} href={resolveApiUrl(`/api${proposal.download_path}`)} target="_blank" rel="noreferrer">
                                Workbook
                              </a>
                              <a className={styles.secondaryButton} href={resolveApiUrl(`/api${proposal.download_path}?format=pdf`)} target="_blank" rel="noreferrer">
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
                            <button
                              type="button"
                              className={styles.secondaryButton}
                              onClick={() => openBlobFile(`${attachment.file_url}?disposition=inline`, attachment.filename).catch((openError) => notifyError(openError instanceof Error ? openError.message : 'Unable to open file.'))}
                            >
                              Open
                            </button>
                            <button
                              type="button"
                              className={styles.secondaryButton}
                              onClick={() => downloadBlobFile(attachment.file_url, attachment.filename).catch((downloadError) => notifyError(downloadError instanceof Error ? downloadError.message : 'Unable to download file.'))}
                            >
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
                    {busy === 'attach' ? 'Attaching…' : 'Attach Files'}
                  </button>
                  <button type="button" className={styles.secondaryButton} onClick={saveDraft} disabled={busy !== null || !composer.subject.trim() || !composer.body.trim()}>
                    {busy === 'save' ? 'Saving…' : 'Save Draft'}
                  </button>
                  {composer.draft_id || composerHasContent ? (
                    <button type="button" className={styles.deleteButton} onClick={deleteDraft} disabled={busy !== null}>
                      {busy === 'delete' ? 'Deleting…' : 'Delete Draft'}
                    </button>
                  ) : null}
                  <button type="button" className={styles.primaryButton} onClick={sendDraft} disabled={busy !== null || !composer.subject.trim() || !composer.body.trim() || !normalizedRecipient}>
                    {busy === 'send' ? 'Sending…' : 'Send Email'}
                  </button>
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
              {selected.htmlBody ? <MailHtmlFrame htmlBody={selected.htmlBody} /> : <p className={styles.readerCopy}>{selected.body || selected.preview}</p>}
              {selected.attachments.filter(shouldDisplayMessageAttachment).length ? (
                <div className={styles.attachmentPanel}>
                  <div className={styles.composerLabel}>Message attachments</div>
                  <div className={styles.attachmentList}>
                    {selected.attachments
                      .filter(shouldDisplayMessageAttachment)
                      .map((attachment) => (
                        <div key={attachment.id} className={styles.attachmentCard}>
                          <div>
                            <strong>{attachment.filename}</strong>
                            <div className={styles.attachmentSummary}>
                              {[attachment.mime_type || 'file', formatAttachmentSize(attachment.size)].filter(Boolean).join(' | ')}
                            </div>
                          </div>
                          <div className={styles.attachmentActions}>
                            {attachment.saved_download_app_url ? (
                              <Link
                                href={attachment.saved_download_app_url || '/downloads'}
                                className={styles.secondaryButton}
                              >
                                Open in Downloads
                              </Link>
                            ) : (
                              <button
                                type="button"
                                className={styles.secondaryButton}
                                onClick={() => saveMessageAttachment(selected.id, attachment)}
                                disabled={savingAttachmentId === attachment.id}
                              >
                                {savingAttachmentId === attachment.id ? 'Saving…' : 'Save to Downloads'}
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                  </div>
                </div>
              ) : null}
              <MailReplyActionCard
                isSentView={resolvedActiveFolder === 'sent'}
                onDraftReply={() => startInlineReplyComposer(selected, resolvedActiveFolder === 'sent')}
                onScheduleFollowUp={() =>
                  openAssistantContext(
                    `Create a follow-up reminder or calendar event for this email thread. Thread subject: ${selected.subject}. Sender: ${selected.from}.`,
                    { route: '/calendar', subject: selected.subject, from: selected.from, preview: selected.preview, body: selected.body || selected.preview },
                  )
                }
                webLink={selected.webLink}
              />
            </div>
          ) : (
            <div className={styles.empty}>
              {showMailboxSetupWorkbench
                ? 'Connect a provider first, then open a thread here to read it and work from it.'
                : resolvedActiveFolder === 'drafts'
                  ? 'Choose a draft from the center list or start a new compose.'
                  : 'Select a thread to read it here.'}
            </div>
          )}
        </article>
      </section>
    </main>
  );
}
