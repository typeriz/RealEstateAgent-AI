'use client';

import type { MouseEvent } from 'react';
import { useRouter } from 'next/navigation';

import { dispatchAssistantWorkflow } from '@/lib/assistantWorkflow';
import { recordRecentAction } from '@/components/system/systemMemory';

import styles from './LeadQuickActions.module.css';

type LeadQuickActionTarget = {
  id: number;
  name: string;
  email?: string | null;
  phone?: string | null;
  property_address?: string | null;
  next_best_action?: string | null;
};

function leadContextSummary(lead: LeadQuickActionTarget) {
  return lead.next_best_action || lead.property_address || 'Lead follow-up and next-step review.';
}

type Props = {
  lead: LeadQuickActionTarget;
  variant?: 'row' | 'bar';
  showAiShortcut?: boolean;
  onAssistantPrompt?: (prompt: string) => void;
};

function defaultFollowUpBody(name: string) {
  return `Hi ${name},\n\nI wanted to follow up with a quick update and next step.\n`;
}

export default function LeadQuickActions({
  lead,
  variant = 'row',
  showAiShortcut = true,
  onAssistantPrompt,
}: Props) {
  const router = useRouter();

  function stop(event: MouseEvent) {
    event.preventDefault();
    event.stopPropagation();
  }

  function openLead(event: MouseEvent) {
    stop(event);
    recordRecentAction({ label: 'Open Lead', description: lead.name, route: `/leads/${lead.id}` }, 'action');
    router.push(`/leads/${lead.id}`);
  }

  function callLead(event: MouseEvent) {
    stop(event);
    if (!lead.phone) return;
    recordRecentAction({ label: 'Call Lead', description: lead.name, route: `tel:${lead.phone}`, meta: 'Quick action' }, 'action');
    window.location.href = `tel:${lead.phone}`;
  }

  function textLead(event: MouseEvent) {
    stop(event);
    recordRecentAction({ label: 'Text Lead', description: lead.name, route: `/leads/${lead.id}`, meta: 'Quick action' }, 'action');
    dispatchAssistantWorkflow({
      type: 'lead.message',
      lead_id: lead.id,
      lead_name: lead.name,
      lead_email: lead.email,
      lead_phone: lead.phone,
      lead_context: leadContextSummary(lead),
      channel: 'sms',
      body: defaultFollowUpBody(lead.name),
    });
  }

  function emailLead(event: MouseEvent) {
    stop(event);
    recordRecentAction({ label: 'Email Lead', description: lead.name, route: `/leads/${lead.id}`, meta: 'Quick action' }, 'action');
    dispatchAssistantWorkflow({
      type: 'lead.message',
      lead_id: lead.id,
      lead_name: lead.name,
      lead_email: lead.email,
      lead_phone: lead.phone,
      lead_context: leadContextSummary(lead),
      channel: 'email',
      subject: `Follow-up with ${lead.name}`,
      body: defaultFollowUpBody(lead.name),
    });
  }

  function addNote(event: MouseEvent) {
    stop(event);
    recordRecentAction({ label: 'Lead Note', description: lead.name, route: `/leads/${lead.id}`, meta: 'Quick action' }, 'action');
    dispatchAssistantWorkflow({
      type: 'lead.note',
      lead_id: lead.id,
      lead_name: lead.name,
      lead_email: lead.email,
      lead_phone: lead.phone,
      lead_context: leadContextSummary(lead),
      title: `Lead note for ${lead.name}`,
      note: '',
      interaction_type: 'note',
    });
  }

  function createTask(event: MouseEvent) {
    stop(event);
    recordRecentAction({ label: 'Lead Task', description: lead.name, route: `/leads/${lead.id}`, meta: 'Quick action' }, 'action');
    dispatchAssistantWorkflow({
      type: 'task.create',
      title: `Follow up with ${lead.name}`,
      priority: 'medium',
      related_entity_type: 'lead',
      related_entity_id: lead.id,
      lead_name: lead.name,
      lead_email: lead.email,
      lead_phone: lead.phone,
      lead_context: leadContextSummary(lead),
      notes: leadContextSummary(lead),
    });
  }

  function scheduleLead(event: MouseEvent) {
    stop(event);
    recordRecentAction({ label: 'Schedule Lead', description: lead.name, route: `/leads/${lead.id}`, meta: 'Quick action' }, 'action');
    dispatchAssistantWorkflow({
      type: 'calendar.compose',
      title: `Follow up with ${lead.name}`,
      lead_name: lead.name,
      lead_email: lead.email,
      lead_phone: lead.phone,
      lead_context: leadContextSummary(lead),
      location: lead.property_address || '',
      description: leadContextSummary(lead),
    });
  }

  function summarizeLead(event: MouseEvent) {
    stop(event);
    const prompt = `Summarize ${lead.name}, tell me what matters most right now, and give me the next best move.`;
    recordRecentAction({ label: 'Summarize Lead', description: lead.name, route: `/leads/${lead.id}`, meta: 'Copilot' }, 'action');
    if (onAssistantPrompt) {
      onAssistantPrompt(prompt);
      return;
    }
    window.dispatchEvent(
      new CustomEvent('assistant:set-context', {
        detail: {
          open: true,
          prompt,
          context: { route: `/leads/${lead.id}`, entity_type: 'lead', entity_id: lead.id },
        },
      }),
    );
    router.push('/command-center');
  }

  const compact = variant === 'row';

  return (
    <div className={`${styles.actions} ${compact ? styles.actionsRow : styles.actionsBar}`}>
      <button type="button" className={styles.actionButton} onClick={callLead} disabled={!lead.phone}>
        {compact ? 'Call' : 'Call Lead'}
      </button>
      <button type="button" className={styles.actionButton} onClick={textLead}>
        {compact ? 'Text' : 'Text Lead'}
      </button>
      <button type="button" className={styles.actionButton} onClick={emailLead} disabled={!lead.email}>
        {compact ? 'Email' : 'Email Lead'}
      </button>
      <button type="button" className={styles.actionButton} onClick={addNote}>
        {compact ? 'Note' : 'Add Note'}
      </button>
      <button type="button" className={styles.actionButton} onClick={createTask}>
        {compact ? 'Task' : 'Create Task'}
      </button>
      <button type="button" className={styles.actionButton} onClick={scheduleLead}>
        {compact ? 'Schedule' : 'Schedule'}
      </button>
      {showAiShortcut ? (
        <button type="button" className={styles.actionButton} onClick={summarizeLead}>
          {compact ? 'AI' : 'Summarize Lead'}
        </button>
      ) : null}
      <button type="button" className={`${styles.actionButton} ${styles.actionPrimary}`} onClick={openLead}>
        {compact ? 'Open' : 'Open Lead'}
      </button>
    </div>
  );
}
