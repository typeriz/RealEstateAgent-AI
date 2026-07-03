'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';

import { fetchBlob, openBlobFile } from '@/lib/api';
import { dispatchAssistantWorkflow, persistAssistantWorkflow, type AssistantWorkflow } from '@/lib/assistantWorkflow';
import { formatAttachmentSize } from '@/lib/commandCenter';
import { formatTimeValue } from '@/lib/dates';
import { formatCurrencyValue, useClientLocale } from '@/lib/locale';
import type { AgentDecisionType, AssistantActionCard, AssistantAttachment, AssistantTranscriptMessage } from '@/types/dashboard';
import AgentRunCard from '@/components/assistant-runtime/AgentRunCard';
import styles from './CommandCenter.module.css';
import { 
  LeadCard, 
  TaskCard, 
  EventCard, 
  DraftCard, 
  DocumentCard,
  DownloadMatchChooserCard,
  DownloadReviewCard,
  PageReviewCard,
} from './ResultCards';
import { ActionPreviewCard } from './ActionPreviewCard';

type Props = {
  message: AssistantTranscriptMessage;
  onConfirmAction?: (action: AssistantActionCard) => Promise<void> | void;
  onUpdateAction?: (action: AssistantActionCard, updates: Record<string, unknown>) => Promise<void> | void;
  onCancelAction?: (action: AssistantActionCard) => Promise<void> | void;
  onRunDecision?: (runId: string, decision: AgentDecisionType, options?: { targetStepId?: string; updates?: Record<string, unknown> }) => void;
  onAttachmentPrompt?: (prompt: string) => void;
};

function formatTime(value: string) {
  if (typeof window === 'undefined') return null;
  return formatTimeValue(value, { hour: 'numeric', minute: '2-digit' });
}

function actionStatusClass(action: AssistantActionCard) {
  if (action.status === 'completed') return styles.statusComplete;
  if (action.status === 'pending_confirmation') return styles.statusPending;
  return styles.statusFailed;
}

function openLabel(action: AssistantActionCard) {
  if (action.route?.startsWith('/finance')) return 'Open Finance';
  if (action.route?.startsWith('/mail')) return 'Open Mail';
  if (action.route?.startsWith('/calendar')) return 'Open Calendar';
  if (action.route?.startsWith('/tasks')) return 'Open Tasks';
  if (action.route?.startsWith('/leads')) return 'Open Lead';
  if (action.route?.startsWith('/workspace')) return 'Open Workspace';
  return 'Open';
}

function actionFamily(action: AssistantActionCard) {
  if (action.tool_name.startsWith('calculate') || action.tool_name.includes('Proposal') || action.route?.startsWith('/finance')) {
    return { label: 'Finance', className: styles.actionFinance };
  }
  if (action.tool_name.includes('Calendar') || action.route?.startsWith('/calendar')) {
    return { label: 'Calendar', className: styles.actionCalendar };
  }
  if (action.tool_name.toLowerCase().includes('email') || action.route?.startsWith('/mail')) {
    return { label: 'Mail', className: styles.actionMail };
  }
  if (action.tool_name.toLowerCase().includes('task') || action.route?.startsWith('/tasks')) {
    return { label: 'Tasks', className: styles.actionTask };
  }
  return { label: 'Ziza', className: styles.actionDefault };
}

function actionSummary(action: AssistantActionCard) {
  const payload = action.result_payload || {};
  const leadPayload = payload.lead as { name?: string; email?: string; phone?: string } | undefined;
  if (action.tool_name === 'createTask') {
    return payload.title ? `Task ready: ${String(payload.title)}` : 'Task workflow prepared.';
  }
  if (action.tool_name === 'createCalendarEvent') {
    return payload.starts_at ? `Scheduled for ${String(payload.starts_at)}` : 'Calendar workflow prepared.';
  }
  if (action.tool_name === 'draftEmail' || action.tool_name === 'replyToEmail') {
    return payload.subject ? `Subject: ${String(payload.subject)}` : 'Mail draft prepared.';
  }
  if (action.tool_name === 'navigateToRoute') {
    return action.route ? `Opening ${action.route}` : 'Navigation prepared.';
  }
  if (action.tool_name === 'createLead') {
    return leadPayload?.name ? `CRM lead: ${String(leadPayload.name)}` : 'Lead workflow prepared.';
  }
  if (action.tool_name === 'updateLead') {
    return 'Lead fields updated.';
  }
  if (action.tool_name === 'appendLeadNote') {
    return 'Lead note added.';
  }
  if (action.tool_name === 'assignLeadOwner') {
    return 'Lead owner updated.';
  }
  if (action.tool_name === 'addLeadTags' || action.tool_name === 'removeLeadTags') {
    return 'Lead tags updated.';
  }
  if (action.tool_name === 'updateLeadStage') {
    return 'Lead stage updated.';
  }
  if (action.tool_name === 'createReminder' || action.tool_name === 'createTask') {
    return payload.title ? `Task created: ${String(payload.title)}` : 'Task created.';
  }
  if (action.tool_name === 'completeLeadTask') {
    return 'Lead task completed.';
  }
  if (action.tool_name === 'createCalendarEvent') {
    return payload.starts_at ? `Event scheduled for ${String(payload.starts_at)}` : 'Calendar event created.';
  }
  if (action.tool_name === 'updateCalendarEvent' || action.tool_name === 'rescheduleLeadEvent') {
    return 'Calendar event updated.';
  }
  if (action.tool_name === 'sendSms' || action.tool_name === 'sendLeadMessage') {
    return typeof payload.channel === 'string' ? `${String(payload.channel).toUpperCase()} message sent.` : 'Lead message sent.';
  }
  if (action.tool_name === 'sendProposalEmail') {
    return payload.variant ? `Proposal variant: ${String(payload.variant)}` : 'Proposal materials prepared.';
  }
  if (action.tool_name === 'confirmPendingAction') {
    return 'Action confirmed and executed.';
  }
  if (action.tool_name === 'cancelPendingAction') {
    return 'Draft discarded.';
  }
  if (action.tool_name === 'updatePendingAction') {
    return 'Draft updated with changes.';
  }
  return null;
}

function actionMetadata(action: AssistantActionCard) {
  const payload = action.result_payload || {};
  const leadPayload = payload.lead as { name?: string; email?: string; phone?: string } | undefined;
  const items: string[] = [];
  if (action.entity_type && action.entity_id) {
    items.push(`${action.entity_type} ${action.entity_id}`);
  }
  if (typeof payload.due_date === 'string') {
    items.push(`Due ${payload.due_date}`);
  }
  if (typeof payload.starts_at === 'string') {
    items.push(`Starts ${payload.starts_at}`);
  }
  if (typeof payload.recipient_email === 'string') {
    items.push(payload.recipient_email);
  }
  if (typeof leadPayload?.email === 'string') {
    items.push(leadPayload.email);
  }
  if (typeof leadPayload?.phone === 'string') {
    items.push(leadPayload.phone);
  }
  if (typeof payload.variant === 'string' && !items.includes(payload.variant)) {
    items.push(payload.variant);
  }
  return items;
}

type ActionExecutionMeta = {
  risk?: 'low' | 'medium' | 'high';
  auto_mode?: 'manual' | 'assist' | 'auto';
  auto_executed?: boolean;
  label?: string;
};

function actionExecution(action: AssistantActionCard): ActionExecutionMeta | null {
  const execution = (action.result_payload || {}).execution;
  if (!execution || typeof execution !== 'object') return null;
  return execution as ActionExecutionMeta;
}

function renderActionExecution(action: AssistantActionCard) {
  const execution = actionExecution(action);
  const completionLabel = action.status === 'completed'
    ? (
        action.tool_name === 'draftEmail'
        || action.tool_name === 'replyToEmail'
        || action.tool_name === 'sendSms'
        || action.tool_name === 'sendLeadMessage'
        || action.tool_name === 'sendProposalEmail'
      )
        ? 'Sent'
        : 'Completed'
    : null;
  if (!execution && !completionLabel) return null;
  const displayLabel = completionLabel || execution?.label;
  return (
    <div className={styles.actionMetaRow}>
      {execution?.auto_executed ? (
        <span className={styles.inlineMetaChip}>Auto-executed</span>
      ) : null}
      {execution?.auto_mode ? (
        <span className={styles.inlineMetaChip}>{execution.auto_mode.replace(/^./, (value) => value.toUpperCase())} Mode</span>
      ) : null}
      {execution?.risk ? (
        <span className={styles.inlineMetaChip}>{execution.risk.replace(/^./, (value) => value.toUpperCase())} risk</span>
      ) : null}
      {displayLabel ? (
        <span className={styles.inlineMetaChip}>{displayLabel}</span>
      ) : null}
    </div>
  );
}

function isModalWorkflow(workflow?: AssistantWorkflow) {
  return workflow?.type === 'task.create'
    || workflow?.type === 'mail.compose'
    || workflow?.type === 'calendar.compose'
    || workflow?.type === 'workspace.studio'
    || workflow?.type === 'lead.note'
    || workflow?.type === 'proposal.compose';
}

function deriveDocumentSummary(attachment: AssistantAttachment) {
  const name = (attachment.original_filename || attachment.file_name).toLowerCase();
  const type = name.includes('purchase') || name.includes('contract')
    ? 'Purchase contract'
    : name.includes('listing') || name.includes('packet')
      ? 'Listing packet'
      : name.includes('disclosure')
        ? 'Disclosure package'
        : 'Client document';
  const dateMatch = name.match(/(20\d{2}[-_]\d{2}[-_]\d{2})|(\d{1,2}[-_]\d{1,2}[-_]\d{2,4})/);
  return {
    type,
    keyDate: dateMatch?.[0]?.replaceAll('_', '/')?.replaceAll('-', '/') || 'No date found in filename',
  };
}

function AttachmentImagePreview({ attachment }: { attachment: AssistantAttachment }) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;

    fetchBlob(attachment.url)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setBlobUrl(objectUrl);
      })
      .catch(() => {
        if (!cancelled) setBlobUrl(null);
      });

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [attachment.url]);

  if (!blobUrl) {
    return (
      <div className={styles.imagePreviewFallback}>
        <span>IMG</span>
        <small>{formatAttachmentSize(attachment.size_bytes)}</small>
      </div>
    );
  }

  return <img src={blobUrl} alt={attachment.file_name} />;
}

function attachmentCard(attachment: AssistantAttachment, onAttachmentPrompt?: (prompt: string) => void) {
  const title = attachment.original_filename || attachment.file_name;
  const documentSummary = attachment.kind === 'pdf' ? deriveDocumentSummary(attachment) : null;
  const preview = attachment.kind === 'image' ? (
    <div className={styles.attachmentPreview}>
      <AttachmentImagePreview attachment={attachment} />
    </div>
  ) : (
    <div className={styles.attachmentPreview}>
      <div className={styles.pdfPreview}>
        <span>PDF</span>
        <small>{formatAttachmentSize(attachment.size_bytes)}</small>
      </div>
    </div>
  );

  return (
    <a
      key={attachment.id}
      className={styles.attachmentCard}
      href={attachment.url}
      target="_blank"
      rel="noreferrer"
      onClick={(event) => {
        event.preventDefault();
        void openBlobFile(attachment.url, title);
      }}
    >
      {preview}
      <div className={styles.attachmentBody}>
        <div className={styles.attachmentTitle}>{title}</div>
        <div className={styles.attachmentMeta}>{attachment.kind.toUpperCase()} · {formatAttachmentSize(attachment.size_bytes)}</div>
        <div className={styles.attachmentSummary}>
          {attachment.caption || (attachment.kind === 'pdf' ? 'Upload ready for extraction, QA, and key date review.' : 'Image ready for vision analysis, marketing review, and listing copy support.')}
        </div>
        {attachment.kind === 'pdf' ? (
          <div className={styles.actionMetaRow}>
            <span className={styles.inlineMetaChip}>Analysis-ready</span>
            <span className={styles.inlineMetaChip}>Thread context preserved</span>
          </div>
        ) : null}
        {documentSummary ? (
          <div className={styles.documentCard}>
            <div className={styles.documentCardTitle}>Document Snapshot</div>
            <div className={styles.documentGrid}>
              <div><span>Type</span><strong>{documentSummary.type}</strong></div>
              <div><span>Key date</span><strong>{documentSummary.keyDate}</strong></div>
            </div>
          </div>
        ) : null}
        <div className={styles.attachmentChipRow}>
          {attachment.kind === 'pdf' ? (
            <>
              <button type="button" className={styles.inlineMetaChipButton} onClick={(event) => { event.preventDefault(); event.stopPropagation(); onAttachmentPrompt?.(`Summarize this PDF: ${title}`); }}>Summarize this PDF</button>
              <button type="button" className={styles.inlineMetaChipButton} onClick={(event) => { event.preventDefault(); event.stopPropagation(); onAttachmentPrompt?.(`Create tasks from this file: ${title}`); }}>Create tasks from this file</button>
              <button type="button" className={styles.inlineMetaChipButton} onClick={(event) => { event.preventDefault(); event.stopPropagation(); onAttachmentPrompt?.(`Compare this document to the California real estate knowledge base: ${title}`); }}>Compare to CA guidance</button>
            </>
          ) : (
            <>
              <button type="button" className={styles.inlineMetaChipButton} onClick={(event) => { event.preventDefault(); event.stopPropagation(); onAttachmentPrompt?.(`Review this image and suggest marketing copy: ${title}`); }}>Review image</button>
              <button type="button" className={styles.inlineMetaChipButton} onClick={(event) => { event.preventDefault(); event.stopPropagation(); onAttachmentPrompt?.(`Generate listing copy from this image: ${title}`); }}>Generate copy</button>
            </>
          )}
        </div>
        <div className={styles.attachmentHint}>
          {attachment.kind === 'pdf'
            ? 'Open document. This thread can keep using it for summary, key dates, and follow-up actions.'
            : 'Open image. This thread can keep using it for visual review and listing support.'}
        </div>
      </div>
    </a>
  );
}

type MortgageScenarioView = {
  label: string;
  scenario_type: 'fixed' | 'arm';
  annual_rate_percent?: number;
  term_years?: number;
  loan_amount?: number;
  down_payment_percent?: number;
  total_monthly_payment?: number;
  principal_and_interest?: number;
  taxes_and_insurance?: number;
  monthly_hoa?: number;
  monthly_pmi?: number;
  arm_note?: string;
};

type KnowledgeBaseSearchItemView = {
  id: string;
  score?: number;
  term_coverage?: number;
  topic: string;
  subtopic: string;
  question: string;
  answer: string;
  practical_note?: string;
  snippet?: string;
  match_reasons: string[];
  tags: string[];
};

type KnowledgeBaseSourceView = {
  title: string;
  url: string;
  domain: string;
  snippet?: string;
};

type KnowledgeBaseSearchPayload = {
  type: 'knowledge_base_search';
  query?: string;
  answer?: string;
  items: KnowledgeBaseSearchItemView[];
  sources: KnowledgeBaseSourceView[];
  fallback_mode?: 'kb' | 'hybrid' | 'web';
  no_results?: boolean;
};

type DocumentComparisonCoverageView = {
  concept: string;
  topic: string;
  status: 'found' | 'likely_found' | 'unclear' | 'not_found';
  reason: string;
  evidence_snippet?: string;
};

type DocumentComparisonPayload = {
  type: 'document_kb_comparison';
  filename?: string;
  summary?: string;
  coverage: DocumentComparisonCoverageView[];
  follow_up_suggestions: string[];
  recommended_actions: Array<Record<string, unknown>>;
  status_counts?: Record<string, number>;
  ocr_required?: boolean;
};

type DocumentIntelligenceHighlightView = {
  label: string;
  value: string;
};

type DocumentIntelligenceDeadlineView = {
  title: string;
  date?: string;
  description?: string;
};

type DocumentIntelligenceActionItemView = {
  title: string;
  description: string;
  priority: 'high' | 'medium' | 'low';
};

type DocumentIntelligencePayload = {
  type: 'document_intelligence';
  filename?: string;
  document_type: string;
  document_type_label?: string;
  confidence?: number;
  summary?: string;
  key_highlights: DocumentIntelligenceHighlightView[];
  deadlines: DocumentIntelligenceDeadlineView[];
  action_items: DocumentIntelligenceActionItemView[];
  risks_or_uncertainties: string[];
  evidence_snippets: string[];
  recommended_actions: Array<Record<string, unknown>>;
  compare_prompt?: string;
  ocr_required?: boolean;
};

type DealTimelineRiskView = {
  id: string;
  severity: 'high' | 'medium' | 'low';
  title: string;
  description: string;
  suggested_prompt?: string;
};

type DealTimelineNextActionView = {
  id: string;
  title: string;
  rationale: string;
  kind: 'task' | 'calendar' | 'message' | 'note';
  priority: 'high' | 'medium' | 'low';
  suggested_prompt: string;
};

type DealTimelineMissingActionView = {
  id: string;
  title: string;
  description: string;
  severity: 'high' | 'medium' | 'low';
  preferred_action_kind: 'task' | 'calendar' | 'message' | 'note';
  suggested_prompt: string;
};

type DealTimelineCardPayload = {
  type: 'deal_timeline';
  summary: {
    headline?: string;
    stage?: string;
    next_up_title?: string;
    next_up_date?: string;
    upcoming_count?: number;
    risk_count?: number;
    missing_action_count?: number;
    document_count?: number;
  };
  risks: DealTimelineRiskView[];
  missing_actions: DealTimelineMissingActionView[];
  next_best_actions: DealTimelineNextActionView[];
  milestones: Array<{ id: string; label: string; status: 'completed' | 'upcoming' | 'at_risk'; date?: string }>;
};

function formatCurrency(value: unknown, locale: string) {
  return formatCurrencyValue(value, locale);
}

function formatPercent(value: unknown, digits = 1) {
  const amount = Number(value);
  return `${(Number.isFinite(amount) ? amount : 0).toFixed(digits)}%`;
}

function mortgageScenariosFromPayload(payload: Record<string, any>): MortgageScenarioView[] {
  if (Array.isArray(payload.scenarios)) {
    return payload.scenarios
      .filter((item) => item && typeof item === 'object')
      .map((item) => ({
        label: String(item.label || 'Mortgage scenario'),
        scenario_type: item.scenario_type === 'arm' ? 'arm' : 'fixed',
        annual_rate_percent: Number(item.annual_rate_percent),
        term_years: Number(item.term_years),
        loan_amount: Number(item.loan_amount),
        down_payment_percent: Number(item.down_payment_percent),
        total_monthly_payment: Number(item.total_monthly_payment),
        principal_and_interest: Number(item.principal_and_interest),
        taxes_and_insurance: Number(item.taxes_and_insurance),
        monthly_hoa: Number(item.monthly_hoa),
        monthly_pmi: Number(item.monthly_pmi),
        arm_note: typeof item.arm_note === 'string' ? item.arm_note : undefined,
      }));
  }
  if (typeof payload.loan_amount === 'number' || typeof payload.total_monthly_payment === 'number') {
    return [
      {
        label: String(payload.scenario_label || `${payload.term_years || 30}-Year Fixed`),
        scenario_type: payload.scenario_type === 'arm' ? 'arm' : 'fixed',
        annual_rate_percent: Number(payload.annual_rate_percent),
        term_years: Number(payload.term_years),
        loan_amount: Number(payload.loan_amount),
        down_payment_percent: Number(payload.down_payment_percent),
        total_monthly_payment: Number(payload.total_monthly_payment),
        principal_and_interest: Number(payload.principal_and_interest),
        taxes_and_insurance: Number(payload.taxes_and_insurance),
        monthly_hoa: Number(payload.monthly_hoa),
        monthly_pmi: Number(payload.monthly_pmi),
        arm_note: typeof payload.arm_note === 'string' ? payload.arm_note : undefined,
      },
    ];
  }
  return [];
}

function financeMetrics(action: AssistantActionCard, locale: string) {
  const payload = action.result_payload || {};
  if (action.tool_name === 'calculateAffordability') {
    return [
      { label: 'Front-End', value: formatPercent(payload.front_end_ratio as number) },
      { label: 'Back-End', value: formatPercent(payload.back_end_ratio as number) },
    ];
  }
  if (action.tool_name === 'calculateLtv') {
    return [{ label: 'LTV', value: formatPercent(payload.ltv as number) }];
  }
  if (action.tool_name === 'estimateClosingCosts') {
    return [
      { label: 'Low', value: formatCurrency(payload.low as number, locale) },
      { label: 'Mid', value: formatCurrency(payload.mid as number, locale) },
      { label: 'High', value: formatCurrency(payload.high as number, locale) },
    ];
  }
  return [];
}

function documentComparisonPayload(payload: Record<string, any>): DocumentComparisonPayload | null {
  if (payload.type !== 'document_kb_comparison') return null;
  return {
    type: 'document_kb_comparison',
    filename: typeof payload.filename === 'string' ? payload.filename : undefined,
    summary: typeof payload.summary === 'string' ? payload.summary : undefined,
    coverage: Array.isArray(payload.coverage)
      ? payload.coverage
          .filter((item) => item && typeof item === 'object')
          .map((item) => ({
            concept: String(item.concept || 'Concept'),
            topic: String(item.topic || 'Knowledge base'),
            status: item.status === 'found' || item.status === 'likely_found' || item.status === 'unclear' ? item.status : 'not_found',
            reason: String(item.reason || ''),
            evidence_snippet: typeof item.evidence_snippet === 'string' ? item.evidence_snippet : undefined,
          }))
      : [],
    follow_up_suggestions: Array.isArray(payload.follow_up_suggestions) ? payload.follow_up_suggestions.map((item) => String(item)) : [],
    recommended_actions: Array.isArray(payload.recommended_actions) ? payload.recommended_actions.filter((item) => item && typeof item === 'object') : [],
    status_counts: payload.status_counts && typeof payload.status_counts === 'object' ? payload.status_counts : undefined,
    ocr_required: payload.ocr_required === true,
  };
}

function documentIntelligencePayload(payload: Record<string, any>): DocumentIntelligencePayload | null {
  if (payload.type !== 'document_intelligence') return null;
  return {
    type: 'document_intelligence',
    filename: typeof payload.filename === 'string' ? payload.filename : undefined,
    document_type: String(payload.document_type || 'unknown'),
    document_type_label: typeof payload.document_type_label === 'string' ? payload.document_type_label : undefined,
    confidence: typeof payload.confidence === 'number' ? payload.confidence : undefined,
    summary: typeof payload.summary === 'string' ? payload.summary : undefined,
    key_highlights: Array.isArray(payload.key_highlights)
      ? payload.key_highlights
          .filter((item) => item && typeof item === 'object')
          .map((item) => ({
            label: String(item.label || 'Detail'),
            value: String(item.value || ''),
          }))
          .filter((item) => item.value)
      : [],
    deadlines: Array.isArray(payload.deadlines)
      ? payload.deadlines
          .filter((item) => item && typeof item === 'object')
          .map((item) => ({
            title: String(item.title || 'Deadline'),
            date: typeof item.date === 'string' ? item.date : undefined,
            description: typeof item.description === 'string' ? item.description : undefined,
          }))
      : [],
    action_items: Array.isArray(payload.action_items)
      ? payload.action_items
          .filter((item) => item && typeof item === 'object')
          .map((item) => ({
            title: String(item.title || 'Follow-up'),
            description: String(item.description || ''),
            priority: item.priority === 'high' || item.priority === 'low' ? item.priority : 'medium',
          }))
      : [],
    risks_or_uncertainties: Array.isArray(payload.risks_or_uncertainties)
      ? payload.risks_or_uncertainties.map((item) => String(item))
      : [],
    evidence_snippets: Array.isArray(payload.evidence_snippets)
      ? payload.evidence_snippets.map((item) => String(item))
      : [],
    recommended_actions: Array.isArray(payload.recommended_actions) ? payload.recommended_actions : [],
    compare_prompt: typeof payload.compare_prompt === 'string' ? payload.compare_prompt : undefined,
    ocr_required: Boolean(payload.ocr_required),
  };
}

function dealTimelinePayload(payload: Record<string, any>): DealTimelineCardPayload | null {
  if (payload.type !== 'deal_timeline') return null;
  const summary = payload.summary && typeof payload.summary === 'object' ? payload.summary : {};
  return {
    type: 'deal_timeline',
    summary: {
      headline: typeof summary.headline === 'string' ? summary.headline : undefined,
      stage: typeof summary.stage === 'string' ? summary.stage : undefined,
      next_up_title: typeof summary.next_up_title === 'string' ? summary.next_up_title : undefined,
      next_up_date: typeof summary.next_up_date === 'string' ? summary.next_up_date : undefined,
      upcoming_count: Number(summary.upcoming_count || 0),
      risk_count: Number(summary.risk_count || 0),
      missing_action_count: Number(summary.missing_action_count || 0),
      document_count: Number(summary.document_count || 0),
    },
    risks: Array.isArray(payload.risks)
      ? payload.risks
          .filter((item) => item && typeof item === 'object')
          .map((item) => ({
            id: String(item.id || ''),
            severity: item.severity === 'high' || item.severity === 'low' ? item.severity : 'medium',
            title: String(item.title || 'Risk'),
            description: String(item.description || ''),
            suggested_prompt: typeof item.suggested_prompt === 'string' ? item.suggested_prompt : undefined,
          }))
      : [],
    missing_actions: Array.isArray(payload.missing_actions)
      ? payload.missing_actions
          .filter((item) => item && typeof item === 'object')
          .map((item) => ({
            id: String(item.id || ''),
            title: String(item.title || 'Missing action'),
            description: String(item.description || ''),
            severity: item.severity === 'high' || item.severity === 'low' ? item.severity : 'medium',
            preferred_action_kind: item.preferred_action_kind === 'calendar' || item.preferred_action_kind === 'message' || item.preferred_action_kind === 'note'
              ? item.preferred_action_kind
              : 'task',
            suggested_prompt: String(item.suggested_prompt || ''),
          }))
          .filter((item) => item.suggested_prompt)
      : [],
    next_best_actions: Array.isArray(payload.next_best_actions)
      ? payload.next_best_actions
          .filter((item) => item && typeof item === 'object')
          .map((item) => ({
            id: String(item.id || ''),
            title: String(item.title || 'Next action'),
            rationale: String(item.rationale || ''),
            kind: item.kind === 'calendar' || item.kind === 'message' || item.kind === 'note' ? item.kind : 'task',
            priority: item.priority === 'high' || item.priority === 'low' ? item.priority : 'medium',
            suggested_prompt: String(item.suggested_prompt || ''),
          }))
          .filter((item) => item.suggested_prompt)
      : [],
    milestones: Array.isArray(payload.milestones)
      ? payload.milestones
          .filter((item) => item && typeof item === 'object')
          .map((item) => ({
            id: String(item.id || ''),
            label: String(item.label || 'Milestone'),
            status: item.status === 'at_risk' || item.status === 'upcoming' ? item.status : 'completed',
            date: typeof item.date === 'string' ? item.date : undefined,
          }))
      : [],
  };
}

function comparisonStatusLabel(status: DocumentComparisonCoverageView['status']) {
  if (status === 'likely_found') return 'Likely Found';
  if (status === 'not_found') return 'Not Found';
  return status.charAt(0).toUpperCase() + status.slice(1);
}

function comparisonStatusClass(status: DocumentComparisonCoverageView['status']) {
  if (status === 'found') return styles.comparisonStatusFound;
  if (status === 'likely_found') return styles.comparisonStatusLikely;
  if (status === 'unclear') return styles.comparisonStatusUnclear;
  return styles.comparisonStatusMissing;
}

function knowledgeBaseSearchPayload(payload: Record<string, any>): KnowledgeBaseSearchPayload | null {
  if (payload.type !== 'knowledge_base_search') return null;
  return {
    type: 'knowledge_base_search',
    query: typeof payload.query === 'string' ? payload.query : undefined,
    answer: typeof payload.answer === 'string' ? payload.answer : undefined,
    items: Array.isArray(payload.items)
      ? payload.items
          .filter((item) => item && typeof item === 'object')
          .map((item) => ({
            id: String(item.id || ''),
            score: typeof item.score === 'number' ? item.score : undefined,
            term_coverage: typeof item.term_coverage === 'number' ? item.term_coverage : undefined,
            topic: String(item.topic || 'Knowledge Base'),
            subtopic: String(item.subtopic || 'Match'),
            question: String(item.question || ''),
            answer: String(item.answer || item.snippet || ''),
            practical_note: typeof item.practical_note === 'string' ? item.practical_note : undefined,
            snippet: typeof item.snippet === 'string' ? item.snippet : undefined,
            match_reasons: Array.isArray(item.match_reasons) ? item.match_reasons.map((reason: unknown) => String(reason)) : [],
            tags: Array.isArray(item.tags) ? item.tags.map((tag: unknown) => String(tag)) : [],
          }))
          .filter((item) => item.answer)
      : [],
    sources: Array.isArray(payload.sources)
      ? payload.sources
          .filter((item) => item && typeof item === 'object')
          .map((item) => ({
            title: String(item.title || 'Web source'),
            url: String(item.url || ''),
            domain: String(item.domain || ''),
            snippet: typeof item.snippet === 'string' ? item.snippet : undefined,
          }))
          .filter((item) => item.url)
      : [],
    fallback_mode: payload.fallback_mode === 'hybrid' || payload.fallback_mode === 'web' ? payload.fallback_mode : 'kb',
    no_results: payload.no_results === true,
  };
}

function ActionCard({ action, onConfirmAction, onUpdateAction, onCancelAction, onAttachmentPrompt }: { action: AssistantActionCard; onConfirmAction?: (action: AssistantActionCard) => Promise<void> | void; onUpdateAction?: (action: AssistantActionCard, updates: Record<string, unknown>) => Promise<void> | void; onCancelAction?: (action: AssistantActionCard) => Promise<void> | void; onAttachmentPrompt?: (prompt: string) => void }) {
  const router = useRouter();
  const locale = useClientLocale();
  const [isConfirming, setIsConfirming] = useState(false);
  const payload = action.result_payload || {};
  const previewPayload = payload.preview && typeof payload.preview === 'object' ? payload.preview as Record<string, unknown> : payload;
  const workflow = payload.workflow as AssistantWorkflow | undefined;

  const handleOpen = () => {
    if (workflow) {
      if (isModalWorkflow(workflow)) {
        dispatchAssistantWorkflow(workflow);
      } else {
        persistAssistantWorkflow(workflow);
      }
    }
    if (action.route && !(workflow && isModalWorkflow(workflow))) {
      router.push(action.route);
    }
  };

  const handleConfirm = async (updatedPayload?: any) => {
    if (isConfirming) return;
    const finalAction = updatedPayload ? { ...action, result_payload: updatedPayload } : action;
    if (!onConfirmAction) return;
    setIsConfirming(true);
    try {
      await Promise.resolve(onConfirmAction(finalAction));
    } finally {
      setIsConfirming(false);
    }
  };

  const handleCancel = async () => {
    if (!onCancelAction || isConfirming) return;
    setIsConfirming(true);
    try {
      await Promise.resolve(onCancelAction(action));
    } finally {
      setIsConfirming(false);
    }
  };

  // If pending confirmation, use the new structured preview card
  if (action.status === 'pending_confirmation' && action.requires_confirmation) {
    return (
      <ActionPreviewCard 
        action={action} 
        onConfirm={handleConfirm} 
        onCancel={handleCancel}
        onUpdate={(updates) => onUpdateAction ? Promise.resolve(onUpdateAction(action, updates)) : undefined}
      />
    );
  }

  if (payload.type === 'download_match_candidates') {
    const candidates = Array.isArray(payload.candidates) ? payload.candidates as Array<Record<string, any>> : [];
    return (
      <div>
        <DownloadMatchChooserCard
          query={String(payload.reference || payload.query || 'matching downloads')}
          candidates={candidates.map((item) => ({
            id: String(item.id || ''),
            filename: String(item.filename || 'Managed download'),
            category: String(item.category || 'file'),
            source_label: String(item.source_label || 'downloads'),
            created_at: typeof item.created_at === 'string' ? item.created_at : null,
            use_prompt: String(item.use_prompt || `Review managed download ${String(item.id || '')}`),
          }))}
          onChoose={onAttachmentPrompt}
          onOpen={(downloadId) => router.push(`/downloads?download=${downloadId}&preview=1`)}
        />
        {renderActionExecution(action)}
      </div>
    );
  }

  if (payload.type === 'download_review' || payload.type === 'download_review_unavailable') {
    const download = payload.download && typeof payload.download === 'object' ? payload.download as Record<string, any> : {};
    const suggestedPrompts = Array.isArray(payload.suggested_prompts)
      ? (payload.suggested_prompts as unknown[]).map((item) => ({
          label: String(item).toLowerCase().includes('attach') ? 'Attach to Draft' : String(item).toLowerCase().includes('compare') ? 'Compare to CA' : 'Follow up',
          prompt: String(item),
        }))
      : [];
    const csvPreview = payload.csv_preview && typeof payload.csv_preview === 'object'
      ? {
          headers: Array.isArray((payload.csv_preview as Record<string, unknown>).headers) ? ((payload.csv_preview as Record<string, unknown>).headers as string[]) : [],
          rows: Array.isArray((payload.csv_preview as Record<string, unknown>).rows) ? ((payload.csv_preview as Record<string, unknown>).rows as string[][]) : [],
        }
      : null;
    return (
      <div>
        <DownloadReviewCard
          name={String(download.filename || action.title)}
          category={String(download.category || 'file')}
          sourceLabel={typeof download.source_label === 'string' ? download.source_label : undefined}
          summary={String(payload.assistant_answer || payload.summary || action.description)}
          highlights={Array.isArray(payload.highlights) ? (payload.highlights as string[]) : []}
          excerpt={typeof payload.excerpt === 'string' ? payload.excerpt : null}
          csvPreview={csvPreview}
          previewKind={typeof payload.preview_kind === 'string' ? payload.preview_kind : null}
          unavailable={payload.type === 'download_review_unavailable'}
          onOpen={handleOpen}
          onAttach={onAttachmentPrompt ? () => onAttachmentPrompt('Attach that to an email draft') : undefined}
          onPromptSelect={onAttachmentPrompt}
          suggestedPrompts={suggestedPrompts}
        />
        {renderActionExecution(action)}
      </div>
    );
  }

  if (payload.type === 'page_review') {
    const page = payload.page && typeof payload.page === 'object' ? payload.page as Record<string, any> : {};
    const sections = Array.isArray(payload.key_sections)
      ? (payload.key_sections as Array<Record<string, unknown>>).map((item) => ({
          title: String(item.title || 'Section'),
          summary: String(item.summary || 'Visible on screen.'),
        }))
      : [];
    const suggestedPrompts = Array.isArray(payload.suggested_prompts)
      ? (payload.suggested_prompts as Array<Record<string, unknown>>).map((item) => ({
          label: String(item.label || 'Try this'),
          prompt: String(item.prompt || ''),
        })).filter((item) => item.prompt)
      : [];
    return (
      <div>
        <PageReviewCard
          pageTitle={String(page.title || action.title)}
          routeLabel={typeof page.route === 'string' ? page.route : undefined}
          focus={typeof page.focus === 'string' ? page.focus : null}
          summary={String(payload.assistant_answer || payload.summary || action.description)}
          sections={sections}
          findings={Array.isArray(payload.findings) ? (payload.findings as string[]) : []}
          nextSteps={Array.isArray(payload.recommended_next_steps) ? (payload.recommended_next_steps as string[]) : []}
          onOpen={handleOpen}
          onPromptSelect={onAttachmentPrompt}
          suggestedPrompts={suggestedPrompts}
        />
        {renderActionExecution(action)}
      </div>
    );
  }

  // Specialized Cards
  if (action.tool_name === 'createLead' || action.tool_name === 'updateLead') {
    const lead = (payload.lead as any) || {};
    return (
      <div>
        <LeadCard 
          name={lead.name || 'New Lead'} 
          email={lead.email} 
          phone={lead.phone} 
          stage={lead.stage || 'new'} 
          onOpen={handleOpen}
          onAction={(a) => console.log('Lead action', a)}
        />
        {renderActionExecution(action)}
      </div>
    );
  }

  if (action.tool_name === 'createTask' || action.tool_name === 'completeLeadTask' || action.tool_name === 'updateTask') {
    return (
      <div>
        <TaskCard 
          title={String(payload.title || action.title)} 
          dueDate={String(payload.due_date || '')} 
          priority={String(payload.priority || 'medium')} 
          status={action.status === 'completed' ? 'completed' : 'open'}
          onOpen={handleOpen}
          onComplete={handleConfirm}
        />
        {renderActionExecution(action)}
      </div>
    );
  }

  if (action.tool_name === 'createCalendarEvent' || action.tool_name === 'updateCalendarEvent' || action.tool_name === 'rescheduleLeadEvent') {
    return (
      <div>
        <EventCard 
          title={String(payload.title || action.title)} 
          time={String(payload.starts_at || '')} 
          location={String(payload.location || '')}
          type={String(payload.appointment_type || 'Showing')}
          onOpen={handleOpen}
          onReschedule={handleOpen}
        />
        {renderActionExecution(action)}
      </div>
    );
  }

  if (action.tool_name === 'draftEmail' || action.tool_name === 'replyToEmail' || action.tool_name === 'sendSms' || action.tool_name === 'sendLeadMessage') {
    if (action.status === 'failed') {
      return (
        <div className={`${styles.actionCard} ${styles.actionMail}`}>
          <div className={styles.actionRow}>
            <div className={styles.actionHeading}>
              <span className={styles.actionFamily}>Mail</span>
              <strong>{action.title}</strong>
            </div>
            <span className={`${styles.actionStatus} ${actionStatusClass(action)}`}>{action.status.replace('_', ' ')}</span>
          </div>
          {renderActionExecution(action)}
          <div className={styles.helperText}>{action.description}</div>
        </div>
      );
    }

    const isSms = action.tool_name === 'sendSms' || previewPayload.channel === 'sms';
    return (
      <div>
        <DraftCard 
          type={isSms ? 'SMS' : 'Email'} 
          subject={String(previewPayload.subject || '')} 
          body={String(previewPayload.body || '')}
          status={action.status}
          onEdit={handleOpen}
          onSend={handleConfirm}
          onApprove={handleConfirm}
          editLabel={action.status === 'completed' ? 'Open' : 'Edit'}
          sendLabel={isConfirming ? 'Sending...' : action.status === 'completed' ? 'Sent' : 'Send'}
          sendDisabled={isConfirming || action.status === 'completed'}
        />
        {renderActionExecution(action)}
      </div>
    );
  }

  if (action.tool_name === 'calculateMortgageScenario') {
    const scenarios = mortgageScenariosFromPayload(payload as Record<string, any>);
    return (
      <div className={`${styles.actionCard} ${styles.actionFinance}`}>
        <div className={styles.actionRow}>
          <div className={styles.actionHeading}>
            <span className={styles.actionFamily}>Finance</span>
            <strong>{action.title}</strong>
          </div>
          <span className={`${styles.actionStatus} ${actionStatusClass(action)}`}>{action.status.replace('_', ' ')}</span>
        </div>
        {renderActionExecution(action)}
        {action.description ? <div className={styles.actionSummary}>{action.description}</div> : null}
        {scenarios.length ? (
          <div className={styles.mortgageScenarioList}>
            {scenarios.map((scenario, index) => (
              <div key={`${scenario.label}-${index}`} className={styles.mortgageScenarioCard}>
                <div className={styles.mortgageScenarioHeader}>
                  <strong>{scenario.label}</strong>
                  <span className={styles.inlineMetaChip}>{scenario.scenario_type === 'arm' ? 'ARM' : 'Fixed'}</span>
                </div>
                <div className={styles.mortgageScenarioGrid}>
                  <div><span>Rate</span><strong>{formatPercent(scenario.annual_rate_percent, 3)}</strong></div>
                  <div><span>Loan Amount</span><strong>{formatCurrency(scenario.loan_amount, locale)}</strong></div>
                  <div><span>Down %</span><strong>{formatPercent(scenario.down_payment_percent)}</strong></div>
                  <div><span>Total Monthly</span><strong>{formatCurrency(scenario.total_monthly_payment, locale)}</strong></div>
                  <div><span>P + I</span><strong>{formatCurrency(scenario.principal_and_interest, locale)}</strong></div>
                  <div><span>Taxes/Ins</span><strong>{formatCurrency(scenario.taxes_and_insurance, locale)}</strong></div>
                  <div><span>HOA</span><strong>{formatCurrency(scenario.monthly_hoa, locale)}</strong></div>
                </div>
                {scenario.scenario_type === 'arm' ? (
                  <div className={styles.mortgageScenarioNote}>{scenario.arm_note || 'Initial payment shown. Payment may adjust later.'}</div>
                ) : null}
              </div>
            ))}
          </div>
        ) : null}
        <div className={styles.actionButtons}>
          {action.route ? (
            <button type="button" className={styles.secondaryButton} onClick={handleOpen}>
              {openLabel(action)}
            </button>
          ) : null}
        </div>
      </div>
    );
  }

  const knowledgeBaseSearch = knowledgeBaseSearchPayload(payload as Record<string, any>);
  if (action.tool_name === 'searchCaliforniaRealEstateKnowledgeBase' || knowledgeBaseSearch) {
    const knowledge = knowledgeBaseSearch || {
      type: 'knowledge_base_search',
      items: [],
      sources: [],
      no_results: false,
    } as KnowledgeBaseSearchPayload;
    const visibleItems = knowledge.items.slice(0, 4);
    return (
      <div className={`${styles.actionCard} ${styles.actionDefault}`}>
        <div className={styles.actionRow}>
          <div className={styles.actionHeading}>
            <span className={styles.actionFamily}>Knowledge Base</span>
            <strong>{action.title}</strong>
          </div>
          <span className={`${styles.actionStatus} ${actionStatusClass(action)}`}>{action.status.replace('_', ' ')}</span>
        </div>
        {renderActionExecution(action)}
        {knowledge.answer ? <div className={styles.messageText}>{knowledge.answer}</div> : null}
        <div className={styles.comparisonStatusRow}>
          {knowledge.query ? <span className={styles.inlineMetaChip}>Query: {knowledge.query}</span> : null}
          {knowledge.fallback_mode === 'hybrid' ? <span className={styles.inlineMetaChip}>KB + web fallback</span> : null}
          {knowledge.fallback_mode === 'web' ? <span className={styles.inlineMetaChip}>Web fallback used</span> : null}
          <span className={styles.inlineMetaChip}>
            {knowledge.no_results ? 'No confident matches' : `${knowledge.items.length} match${knowledge.items.length === 1 ? '' : 'es'}`}
          </span>
        </div>
        {visibleItems.length ? (
          <div className={styles.comparisonCoverageList}>
            {visibleItems.map((item) => (
              <div key={item.id || `${item.topic}-${item.subtopic}`} className={styles.comparisonFinding}>
                <div className={styles.comparisonFindingHeader}>
                  <strong>{item.subtopic}</strong>
                  <span className={styles.inlineMetaChip}>{item.topic}</span>
                </div>
                {item.question ? <div className={styles.helperText}>{item.question}</div> : null}
                <div className={styles.comparisonEvidence}>{item.answer}</div>
                {item.practical_note ? <div className={styles.helperText}>{item.practical_note}</div> : null}
                {item.match_reasons.length ? (
                  <div className={styles.comparisonStatusRow}>
                    {item.match_reasons.slice(0, 3).map((reason) => (
                      <span key={reason} className={styles.inlineMetaChip}>{reason}</span>
                    ))}
                    {typeof item.term_coverage === 'number' ? (
                      <span className={styles.inlineMetaChip}>Coverage {Math.round(item.term_coverage * 100)}%</span>
                    ) : null}
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        ) : null}
        {knowledge.sources.length ? (
          <div className={styles.comparisonFollowups}>
            <strong>Web Sources</strong>
            {knowledge.sources.slice(0, 3).map((source) => (
              <div key={source.url} className={styles.comparisonFinding}>
                <div className={styles.comparisonFindingHeader}>
                  <strong>{source.title}</strong>
                  <span className={styles.inlineMetaChip}>{source.domain}</span>
                </div>
                {source.snippet ? <div className={styles.helperText}>{source.snippet}</div> : null}
                <a className={styles.knowledgeSourceLink} href={source.url} target="_blank" rel="noreferrer">
                  Open source
                </a>
              </div>
            ))}
          </div>
        ) : null}
        {!visibleItems.length && knowledge.no_results ? (
          <div className={styles.helperText}>No strong California real estate knowledge-base match was found for this question.</div>
        ) : null}
      </div>
    );
  }

  const dealTimeline = dealTimelinePayload(payload as Record<string, any>);
  if (action.tool_name === 'getDealTimeline' || dealTimeline) {
    const timeline = dealTimeline || {
      type: 'deal_timeline',
      summary: {},
      risks: [],
      missing_actions: [],
      next_best_actions: [],
      milestones: [],
    } as DealTimelineCardPayload;
    const timelineButtons = timeline.next_best_actions.length
      ? timeline.next_best_actions.slice(0, 2).map((item) => ({
          id: item.id,
          suggested_prompt: item.suggested_prompt,
          kind: item.kind,
        }))
      : timeline.missing_actions.slice(0, 2).map((item) => ({
          id: item.id,
          suggested_prompt: item.suggested_prompt,
          kind: item.preferred_action_kind,
        }));
    return (
      <div className={`${styles.actionCard} ${styles.actionDefault}`}>
        <div className={styles.actionRow}>
          <div className={styles.actionHeading}>
            <span className={styles.actionFamily}>Deal</span>
            <strong>{action.title}</strong>
          </div>
          <span className={`${styles.actionStatus} ${actionStatusClass(action)}`}>{action.status.replace('_', ' ')}</span>
        </div>
        {renderActionExecution(action)}
        {timeline.summary.headline ? <div className={styles.actionSummary}>{timeline.summary.headline}</div> : null}
        <div className={styles.comparisonStatusRow}>
          {timeline.summary.stage ? <span className={styles.inlineMetaChip}>{timeline.summary.stage.replaceAll('_', ' ')}</span> : null}
          <span className={styles.inlineMetaChip}>Upcoming: {timeline.summary.upcoming_count || 0}</span>
          <span className={styles.inlineMetaChip}>Risks: {timeline.summary.risk_count || 0}</span>
          <span className={styles.inlineMetaChip}>Missing: {timeline.summary.missing_action_count || 0}</span>
          <span className={styles.inlineMetaChip}>Docs: {timeline.summary.document_count || 0}</span>
        </div>
        {timeline.milestones.length ? (
          <div className={styles.comparisonFollowups}>
            <strong>Milestones</strong>
            <div className={styles.comparisonStatusRow}>
              {timeline.milestones.slice(0, 4).map((item) => (
                <span key={item.id} className={`${styles.inlineMetaChip} ${item.status === 'at_risk' ? styles.comparisonStatusMissing : item.status === 'upcoming' ? styles.comparisonStatusLikely : styles.comparisonStatusFound}`}>
                  {item.label}{item.date ? ` - ${item.date}` : ''}
                </span>
              ))}
            </div>
          </div>
        ) : null}
        {timeline.risks.length ? (
          <div className={styles.comparisonFollowups}>
            <strong>Risk Alerts</strong>
            {timeline.risks.slice(0, 3).map((item) => (
              <div key={item.id} className={styles.comparisonEvidence}>
                <strong>{item.title}</strong> - {item.description}
              </div>
            ))}
          </div>
        ) : null}
        {timeline.missing_actions.length ? (
          <div className={styles.comparisonFollowups}>
            <strong>Missing Actions</strong>
            {timeline.missing_actions.slice(0, 3).map((item) => (
              <div key={item.id} className={styles.comparisonEvidence}>
                <strong>{item.title}</strong> - {item.description}
              </div>
            ))}
          </div>
        ) : null}
        {timeline.next_best_actions.length ? (
          <div className={styles.comparisonFollowups}>
            <strong>Next Actions</strong>
            {timeline.next_best_actions.slice(0, 3).map((item) => (
              <div key={item.id} className={styles.comparisonEvidence}>
                <strong>{item.title}</strong> - {item.rationale}
              </div>
            ))}
          </div>
        ) : null}
        <div className={styles.actionButtons}>
          {timelineButtons.map((item) => (
            <button
              key={item.id}
              type="button"
              className={styles.secondaryButton}
              onClick={() => onAttachmentPrompt?.(item.suggested_prompt)}
            >
              {item.kind === 'message' ? 'Draft Message' : item.kind === 'calendar' ? 'Schedule Event' : 'Create Task'}
            </button>
          ))}
          {action.route ? (
            <button type="button" className={styles.secondaryButton} onClick={handleOpen}>
              {openLabel(action)}
            </button>
          ) : null}
        </div>
      </div>
    );
  }

  const documentAnalysis = documentIntelligencePayload(payload as Record<string, any>);
  if (action.tool_name === 'analyzeDocumentIntelligence' || documentAnalysis) {
    const analysis = documentAnalysis || {
      type: 'document_intelligence',
      document_type: 'unknown',
      key_highlights: [],
      deadlines: [],
      action_items: [],
      risks_or_uncertainties: [],
      evidence_snippets: [],
      recommended_actions: [],
    } as DocumentIntelligencePayload;
    const confidenceLabel = typeof analysis.confidence === 'number'
      ? `${Math.round(analysis.confidence * 100)}% confidence`
      : null;
    return (
      <div className={`${styles.actionCard} ${styles.actionDefault}`}>
        <div className={styles.actionRow}>
          <div className={styles.actionHeading}>
            <span className={styles.actionFamily}>Document</span>
            <strong>{action.title}</strong>
          </div>
          <span className={`${styles.actionStatus} ${actionStatusClass(action)}`}>{action.status.replace('_', ' ')}</span>
        </div>
        {renderActionExecution(action)}
        {analysis.summary ? <div className={styles.actionSummary}>{analysis.summary}</div> : null}
        <div className={styles.comparisonStatusRow}>
          <span className={styles.inlineMetaChip}>{analysis.document_type_label || 'General Document'}</span>
          {confidenceLabel ? <span className={styles.inlineMetaChip}>{confidenceLabel}</span> : null}
          {analysis.filename ? <span className={styles.inlineMetaChip}>{analysis.filename}</span> : null}
        </div>
        {analysis.key_highlights.length ? (
          <div className={styles.mortgageScenarioList}>
            {analysis.key_highlights.map((item) => (
              <div key={`${item.label}-${item.value}`} className={styles.mortgageScenarioCard}>
                <span>{item.label}</span>
                <strong>{item.value}</strong>
              </div>
            ))}
          </div>
        ) : null}
        {analysis.deadlines.length ? (
          <div className={styles.comparisonFollowups}>
            <strong>Deadlines</strong>
            {analysis.deadlines.slice(0, 4).map((item) => (
              <div key={`${item.title}-${item.date || 'none'}`} className={styles.comparisonEvidence}>
                <strong>{item.title}</strong>{item.date ? ` - ${item.date}` : ''}{item.description ? ` - ${item.description}` : ''}
              </div>
            ))}
          </div>
        ) : null}
        {analysis.action_items.length ? (
          <div className={styles.comparisonFollowups}>
            <strong>Action Items</strong>
            {analysis.action_items.slice(0, 4).map((item) => (
              <div key={`${item.title}-${item.description}`} className={styles.comparisonEvidence}>
                <strong>{item.title}</strong>{` (${item.priority})`} - {item.description}
              </div>
            ))}
          </div>
        ) : null}
        {analysis.risks_or_uncertainties.length ? (
          <div className={styles.comparisonFollowups}>
            <strong>Unclear Or Worth Verifying</strong>
            {analysis.risks_or_uncertainties.slice(0, 3).map((item) => (
              <div key={item} className={styles.comparisonEvidence}>{item}</div>
            ))}
          </div>
        ) : null}
        {analysis.evidence_snippets.length ? (
          <div className={styles.comparisonFollowups}>
            <strong>Evidence</strong>
            {analysis.evidence_snippets.slice(0, 3).map((item) => (
              <div key={item} className={styles.comparisonEvidence}>{item}</div>
            ))}
          </div>
        ) : null}
        <div className={styles.actionButtons}>
          {analysis.recommended_actions.length && onAttachmentPrompt ? (
            <button
              type="button"
              className={styles.secondaryButton}
              onClick={() => onAttachmentPrompt(`Create tasks from this document: ${analysis.filename || 'attached PDF'}`)}
            >
              Create Tasks
            </button>
          ) : null}
          {analysis.compare_prompt && onAttachmentPrompt ? (
            <button
              type="button"
              className={styles.secondaryButton}
              onClick={() => onAttachmentPrompt(analysis.compare_prompt || 'Compare this document to the California real estate knowledge base')}
            >
              Compare To KB
            </button>
          ) : null}
        </div>
      </div>
    );
  }

  const comparisonPayload = documentComparisonPayload(payload as Record<string, any>);
  if (action.tool_name === 'compareDocumentToKnowledgeBase' || comparisonPayload) {
    const comparison = comparisonPayload || {
      type: 'document_kb_comparison',
      coverage: [],
      follow_up_suggestions: [],
      recommended_actions: [],
    } as DocumentComparisonPayload;
    const counts = comparison.status_counts || {};
    return (
      <div className={`${styles.actionCard} ${styles.actionDefault}`}>
        <div className={styles.actionRow}>
          <div className={styles.actionHeading}>
            <span className={styles.actionFamily}>Document Review</span>
            <strong>{action.title}</strong>
          </div>
          <span className={`${styles.actionStatus} ${actionStatusClass(action)}`}>{action.status.replace('_', ' ')}</span>
        </div>
        {renderActionExecution(action)}
        {comparison.summary ? <div className={styles.actionSummary}>{comparison.summary}</div> : null}
        <div className={styles.comparisonStatusRow}>
          {(['found', 'likely_found', 'unclear', 'not_found'] as const).map((status) => {
            const value = Number(counts[status] || 0);
            if (!value) return null;
            return (
              <span key={status} className={`${styles.inlineMetaChip} ${comparisonStatusClass(status)}`}>
                {comparisonStatusLabel(status)}: {value}
              </span>
            );
          })}
          {comparison.filename ? <span className={styles.inlineMetaChip}>{comparison.filename}</span> : null}
        </div>
        {comparison.coverage.length ? (
          <div className={styles.comparisonCoverageList}>
            {comparison.coverage.slice(0, 6).map((item) => (
              <div key={`${item.topic}-${item.concept}`} className={styles.comparisonFinding}>
                <div className={styles.comparisonFindingHeader}>
                  <strong>{item.concept}</strong>
                  <span className={`${styles.inlineMetaChip} ${comparisonStatusClass(item.status)}`}>{comparisonStatusLabel(item.status)}</span>
                </div>
                <div className={styles.helperText}>{item.reason}</div>
                {item.evidence_snippet ? <div className={styles.comparisonEvidence}>“{item.evidence_snippet}”</div> : null}
              </div>
            ))}
          </div>
        ) : null}
        {comparison.follow_up_suggestions.length ? (
          <div className={styles.comparisonFollowups}>
            <div className={styles.documentCardTitle}>Next Steps</div>
            {comparison.follow_up_suggestions.slice(0, 3).map((item) => (
              <div key={item} className={styles.helperText}>• {item}</div>
            ))}
          </div>
        ) : null}
        <div className={styles.actionButtons}>
          {comparison.recommended_actions.length && onAttachmentPrompt ? (
            <button
              type="button"
              className={styles.secondaryButton}
              onClick={() => onAttachmentPrompt(`Create tasks for anything important that seems missing or unclear in ${comparison.filename || 'this document'}`)}
            >
              Create Review Tasks
            </button>
          ) : null}
        </div>
      </div>
    );
  }

  // Fallback to generic card
  const metrics = financeMetrics(action, locale);
  const family = actionFamily(action);
  const summary = actionSummary(action);
  const metadata = actionMetadata(action);

  return (
    <div className={`${styles.actionCard} ${family.className}`}>
      <div className={styles.actionRow}>
        <div className={styles.actionHeading}>
          <span className={styles.actionFamily}>{family.label}</span>
          <strong>{action.title}</strong>
        </div>
        <span className={`${styles.actionStatus} ${actionStatusClass(action)}`}>{action.status.replace('_', ' ')}</span>
      </div>
      {renderActionExecution(action)}
      {summary ? <div className={styles.actionSummary}>{summary}</div> : null}
      {metadata.length ? (
        <div className={styles.actionMetaRow}>
          {metadata.map((item) => (
            <span key={item} className={styles.inlineMetaChip}>{item}</span>
          ))}
        </div>
      ) : null}
      <div className={styles.helperText}>{action.description}</div>
      {metrics.length ? (
        <div className={styles.financeMetrics}>
          {metrics.map((metric) => (
            <div key={metric.label} className={styles.financeMetric}>
              <span>{metric.label}</span>
              <strong>{metric.value}</strong>
            </div>
          ))}
        </div>
      ) : null}
      <div className={styles.actionButtons}>
        {action.route ? (
          <button type="button" className={styles.secondaryButton} onClick={handleOpen}>
            {openLabel(action)}
          </button>
        ) : null}
        {action.requires_confirmation && action.status === 'pending_confirmation' && onConfirmAction ? (
          <button type="button" className={styles.primaryButton} onClick={() => handleConfirm()}>
            Confirm
          </button>
        ) : null}
      </div>
    </div>
  );
}

export default function ChatMessage({ message, onConfirmAction, onUpdateAction, onCancelAction, onRunDecision, onAttachmentPrompt }: Props) {
  const roleClass = message.role === 'user' ? styles.messageUser : message.role === 'system' ? styles.messageSystem : styles.messageAssistant;
  const roleLabel = message.role === 'user' ? 'You' : message.role === 'system' ? 'System' : 'Ziza';
  const mortgageActions = message.actions.filter((action) => action.tool_name === 'calculateMortgageScenario' && action.status === 'completed');
  const comparisonAction = mortgageActions.length > 1 ? ({
    ...mortgageActions[0],
    id: `comparison-${mortgageActions.map((action) => action.id).join('-')}`,
    title: 'Mortgage scenarios compared',
    description: `Compared ${mortgageActions.length} mortgage scenarios.`,
    result_payload: {
      ...mortgageActions[0].result_payload,
      type: 'finance_scenarios',
      scenarios: mortgageActions.flatMap((action) => mortgageScenariosFromPayload((action.result_payload || {}) as Record<string, any>)),
    },
  } as AssistantActionCard) : null;
  const actionsForRender = comparisonAction
    ? [
        comparisonAction,
        ...message.actions.filter((action) => !(action.tool_name === 'calculateMortgageScenario' && action.status === 'completed')),
      ]
    : message.actions;
  const messageTimestamp = formatTime(message.created_at);

  return (
    <article className={`${styles.message} ${roleClass}`}>
      <div className={styles.messageCard}>
        <div className={styles.messageTop}>
          <span className={styles.messageRole}>{roleLabel}</span>
          {messageTimestamp ? <span className={styles.messageTimestamp}>{messageTimestamp}</span> : null}
        </div>
        {message.status_text && (
          <div className={styles.statusRow}>
            <div className={styles.statusPulse} />
            <span className={styles.statusText}>{message.status_text}</span>
          </div>
        )}
        {message.content ? <div className={styles.messageText}>{message.content}</div> : null}
        {message.attachments.length ? (
          <div className={styles.attachmentGrid}>
            {message.attachments.map((attachment) => attachmentCard(attachment, onAttachmentPrompt))}
          </div>
        ) : null}
        {message.agent_run ? (
          <AgentRunCard
            run={message.agent_run}
            onDecision={(decision, options) => onRunDecision?.(message.agent_run!.id, decision, options)}
            onRetry={() => onAttachmentPrompt?.(message.agent_run!.goal.goal)}
          />
        ) : null}
        {message.actions.length ? (
          <div className={styles.actionList}>
            {actionsForRender.map((action) => (
              <ActionCard key={action.id} action={action} onConfirmAction={onConfirmAction} onUpdateAction={onUpdateAction} onCancelAction={onCancelAction} onAttachmentPrompt={onAttachmentPrompt} />
            ))}
          </div>
        ) : null}
      </div>
    </article>
  );
}
