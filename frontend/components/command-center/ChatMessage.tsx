'use client';

import { useRouter } from 'next/navigation';

import { dispatchAssistantWorkflow, persistAssistantWorkflow, type AssistantWorkflow } from '@/lib/assistantWorkflow';
import { formatAttachmentSize } from '@/lib/commandCenter';
import type { AssistantActionCard, AssistantAttachment, AssistantTranscriptMessage } from '@/types/dashboard';
import styles from './CommandCenter.module.css';
import { 
  LeadCard, 
  TaskCard, 
  EventCard, 
  DraftCard, 
  DocumentCard 
} from './ResultCards';
import { ActionPreviewCard } from './ActionPreviewCard';

type Props = {
  message: AssistantTranscriptMessage;
  onConfirmAction?: (action: AssistantActionCard) => void;
  onAttachmentPrompt?: (prompt: string) => void;
};

function formatTime(value: string) {
  if (typeof window === 'undefined') return '';
  return new Date(value).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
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

function attachmentCard(attachment: AssistantAttachment, onAttachmentPrompt?: (prompt: string) => void) {
  const title = attachment.original_filename || attachment.file_name;
  const documentSummary = attachment.kind === 'pdf' ? deriveDocumentSummary(attachment) : null;
  const preview = attachment.kind === 'image' ? (
    <div className={styles.attachmentPreview}>
      <img src={attachment.url} alt={attachment.file_name} />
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
    <a key={attachment.id} className={styles.attachmentCard} href={attachment.url} target="_blank" rel="noreferrer">
      {preview}
      <div className={styles.attachmentBody}>
        <div className={styles.attachmentTitle}>{title}</div>
        <div className={styles.attachmentMeta}>{attachment.kind.toUpperCase()} · {formatAttachmentSize(attachment.size_bytes)}</div>
        <div className={styles.attachmentSummary}>
          {attachment.caption || (attachment.kind === 'pdf' ? 'Upload ready for extraction, QA, and key date review.' : 'Image ready for vision analysis, marketing review, and listing copy support.')}
        </div>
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
              <button type="button" className={styles.inlineMetaChipButton} onClick={(event) => { event.preventDefault(); onAttachmentPrompt?.(`Summarize this PDF: ${title}`); }}>Summarize this PDF</button>
              <button type="button" className={styles.inlineMetaChipButton} onClick={(event) => { event.preventDefault(); onAttachmentPrompt?.(`Create tasks from this file: ${title}`); }}>Create tasks from this file</button>
            </>
          ) : (
            <>
              <button type="button" className={styles.inlineMetaChipButton} onClick={(event) => { event.preventDefault(); onAttachmentPrompt?.(`Review this image and suggest marketing copy: ${title}`); }}>Review image</button>
              <button type="button" className={styles.inlineMetaChipButton} onClick={(event) => { event.preventDefault(); onAttachmentPrompt?.(`Generate listing copy from this image: ${title}`); }}>Generate copy</button>
            </>
          )}
        </div>
        <div className={styles.attachmentHint}>{attachment.kind === 'pdf' ? 'Open document' : 'Open image'}</div>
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

function formatCurrency(value: unknown) {
  const amount = Number(value);
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(Number.isFinite(amount) ? amount : 0);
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

function financeMetrics(action: AssistantActionCard) {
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
      { label: 'Low', value: formatCurrency(payload.low as number) },
      { label: 'Mid', value: formatCurrency(payload.mid as number) },
      { label: 'High', value: formatCurrency(payload.high as number) },
    ];
  }
  return [];
}

function ActionCard({ action, onConfirmAction }: { action: AssistantActionCard; onConfirmAction?: (action: AssistantActionCard) => void }) {
  const router = useRouter();
  const payload = action.result_payload || {};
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

  const handleConfirm = (updatedPayload?: any) => {
    const finalAction = updatedPayload ? { ...action, result_payload: updatedPayload } : action;
    if (onConfirmAction) onConfirmAction(finalAction);
  };

  const handleCancel = () => {
    // In a real app we'd call a cancel endpoint, but for now we just don't confirm.
  };

  // If pending confirmation, use the new structured preview card
  if (action.status === 'pending_confirmation' && action.requires_confirmation) {
    return (
      <ActionPreviewCard 
        action={action} 
        onConfirm={handleConfirm} 
        onCancel={handleCancel}
        onUpdate={(p) => { 
          // Logic for updating the local session state could go here but for now 
          // we just pass it to confirm if user saves. 
        }}
      />
    );
  }

  // Specialized Cards
  if (action.tool_name === 'createLead' || action.tool_name === 'updateLead') {
    const lead = (payload.lead as any) || {};
    return (
      <LeadCard 
        name={lead.name || 'New Lead'} 
        email={lead.email} 
        phone={lead.phone} 
        stage={lead.stage || 'new'} 
        onOpen={handleOpen}
        onAction={(a) => console.log('Lead action', a)}
      />
    );
  }

  if (action.tool_name === 'createTask' || action.tool_name === 'completeLeadTask' || action.tool_name === 'updateTask') {
    return (
      <TaskCard 
        title={String(payload.title || action.title)} 
        dueDate={String(payload.due_date || '')} 
        priority={String(payload.priority || 'medium')} 
        status={action.status === 'completed' ? 'completed' : 'open'}
        onOpen={handleOpen}
        onComplete={handleConfirm}
      />
    );
  }

  if (action.tool_name === 'createCalendarEvent' || action.tool_name === 'updateCalendarEvent' || action.tool_name === 'rescheduleLeadEvent') {
    return (
      <EventCard 
        title={String(payload.title || action.title)} 
        time={String(payload.starts_at || '')} 
        location={String(payload.location || '')}
        type={String(payload.appointment_type || 'Showing')}
        onOpen={handleOpen}
        onReschedule={handleOpen}
      />
    );
  }

  if (action.tool_name === 'draftEmail' || action.tool_name === 'replyToEmail' || action.tool_name === 'sendSms' || action.tool_name === 'sendLeadMessage') {
    const isSms = action.tool_name === 'sendSms' || payload.channel === 'sms';
    return (
      <DraftCard 
        type={isSms ? 'SMS' : 'Email'} 
        subject={String(payload.subject || '')} 
        body={String(payload.body || '')}
        onEdit={handleOpen}
        onSend={handleConfirm}
        onApprove={handleConfirm}
      />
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
                  <div><span>Loan Amount</span><strong>{formatCurrency(scenario.loan_amount)}</strong></div>
                  <div><span>Down %</span><strong>{formatPercent(scenario.down_payment_percent)}</strong></div>
                  <div><span>Total Monthly</span><strong>{formatCurrency(scenario.total_monthly_payment)}</strong></div>
                  <div><span>P + I</span><strong>{formatCurrency(scenario.principal_and_interest)}</strong></div>
                  <div><span>Taxes/Ins</span><strong>{formatCurrency(scenario.taxes_and_insurance)}</strong></div>
                  <div><span>HOA</span><strong>{formatCurrency(scenario.monthly_hoa)}</strong></div>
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

  // Fallback to generic card
  const metrics = financeMetrics(action);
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

export default function ChatMessage({ message, onConfirmAction, onAttachmentPrompt }: Props) {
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

  return (
    <article className={`${styles.message} ${roleClass}`}>
      <div className={styles.messageCard}>
        <div className={styles.messageTop}>
          <span className={styles.messageRole}>{roleLabel}</span>
          <span className={styles.messageTimestamp}>{formatTime(message.created_at)}</span>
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
        {message.actions.length ? (
          <div className={styles.actionList}>
            {actionsForRender.map((action) => (
              <ActionCard key={action.id} action={action} onConfirmAction={onConfirmAction} />
            ))}
          </div>
        ) : null}
      </div>
    </article>
  );
}
