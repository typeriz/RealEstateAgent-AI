'use client';

import { useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';

import { sendJson } from '@/lib/api';
import { persistAssistantWorkflow, subscribeAssistantWorkflow, type AssistantWorkflow } from '@/lib/assistantWorkflow';
import { recordRecentAction } from './systemMemory';

import styles from './WorkflowOverlay.module.css';

type OverlayState =
  | { workflow: null; open: false }
  | { workflow: AssistantWorkflow; open: true };

function defaultDateOffset(hours: number) {
  const date = new Date(Date.now() + hours * 60 * 60 * 1000);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function defaultEndForStart(startValue: string, endValue?: string | null, fallbackHours = 1) {
  const start = new Date(startValue);
  const end = endValue ? new Date(endValue) : null;
  if (!Number.isNaN(start.getTime()) && end && end > start) {
    return new Date(end.getTime() - end.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  }
  if (Number.isNaN(start.getTime())) {
    return defaultDateOffset(fallbackHours);
  }
  const next = new Date(start.getTime() + fallbackHours * 60 * 60 * 1000);
  return new Date(next.getTime() - next.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function workflowLeadContext(workflow: AssistantWorkflow | null) {
  if (!workflow) return null;
  if (workflow.type === 'lead.note' || workflow.type === 'lead.message' || workflow.type === 'task.create' || workflow.type === 'calendar.compose') {
    const leadId = 'lead_id' in workflow ? workflow.lead_id : ('related_entity_type' in workflow && workflow.related_entity_type === 'lead' ? workflow.related_entity_id : null);
    if (!workflow.lead_name && !workflow.lead_email && !workflow.lead_phone && !workflow.lead_context && !leadId) {
      return null;
    }
    return {
      name: workflow.lead_name || null,
      email: workflow.lead_email || null,
      phone: workflow.lead_phone || null,
      context: workflow.lead_context || null,
      leadId,
    };
  }
  return null;
}

export default function WorkflowOverlay() {
  const router = useRouter();
  const [overlay, setOverlay] = useState<OverlayState>({ workflow: null, open: false });
  const [busy, setBusy] = useState<'save' | 'send' | 'create' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [taskForm, setTaskForm] = useState({
    title: '',
    due_date: defaultDateOffset(24),
    priority: 'medium' as 'low' | 'medium' | 'high',
    notes: '',
    related_entity_type: 'listing' as 'listing' | 'lead' | 'pipeline',
    related_entity_id: '',
  });
  const [mailForm, setMailForm] = useState({
    draft_id: '',
    to_email: '',
    subject: '',
    body: '',
    tone: 'professional and warm',
  });
  const [calendarForm, setCalendarForm] = useState({
    title: '',
    starts_at: defaultDateOffset(1),
    ends_at: defaultDateOffset(2),
    location: '',
    description: '',
  });
  const [leadNoteForm, setLeadNoteForm] = useState({
    lead_id: '',
    interaction_type: 'note' as 'note' | 'call' | 'email' | 'tour' | 'offer',
    title: 'Lead note',
    note: '',
  });
  const [leadMessageForm, setLeadMessageForm] = useState({
    lead_id: '',
    channel: 'sms' as 'sms' | 'email',
    subject: '',
    body: '',
  });
  const [proposalForm, setProposalForm] = useState({
    client_name: '',
    to_email: '',
    title: 'Client financing proposal',
    variant: 'buyer' as 'buyer' | 'agent' | 'refinance',
    home_price: '825000',
    down_payment: '82500',
    annual_rate_percent: '6.625',
    term_years: '30',
    annual_taxes: '0',
    annual_insurance: '0',
    monthly_pmi: '0',
    monthly_hoa: '0',
    fixed30_rate: '6.625',
    arm5_rate: '5.875',
    arm7_rate: '6.05',
    arm10_rate: '6.2',
    current_loan_balance: '',
    current_rate_percent: '',
    current_term_years: '',
    current_monthly_payment: '',
  });

  useEffect(() => {
    return subscribeAssistantWorkflow((workflow) => {
      setError(null);
      if (workflow.type === 'task.create') {
        setTaskForm({
          title: workflow.title || '',
          due_date: workflow.due_date ? new Date(new Date(workflow.due_date).getTime() - new Date(workflow.due_date).getTimezoneOffset() * 60000).toISOString().slice(0, 16) : defaultDateOffset(24),
          priority: workflow.priority || 'medium',
          notes: workflow.notes || '',
          related_entity_type: workflow.related_entity_type || 'listing',
          related_entity_id: workflow.related_entity_id ? String(workflow.related_entity_id) : '',
        });
      }
      if (workflow.type === 'mail.compose') {
        setMailForm({
          draft_id: '',
          to_email: workflow.to_email || '',
          subject: workflow.subject || '',
          body: workflow.body || '',
          tone: 'professional and warm',
        });
      }
      if (workflow.type === 'calendar.compose') {
        const startsAt = workflow.starts_at
          ? new Date(new Date(workflow.starts_at).getTime() - new Date(workflow.starts_at).getTimezoneOffset() * 60000).toISOString().slice(0, 16)
          : defaultDateOffset(1);
        setCalendarForm({
          title: workflow.title || '',
          starts_at: startsAt,
          ends_at: defaultEndForStart(startsAt, workflow.ends_at || null),
          location: workflow.location || '',
          description: workflow.description || '',
        });
      }
      if (workflow.type === 'lead.note') {
        setLeadNoteForm({
          lead_id: workflow.lead_id ? String(workflow.lead_id) : '',
          interaction_type: workflow.interaction_type || 'note',
          title: workflow.title || 'Lead note',
          note: workflow.note || '',
        });
      }
      if (workflow.type === 'lead.message') {
        setLeadMessageForm({
          lead_id: workflow.lead_id ? String(workflow.lead_id) : '',
          channel: workflow.channel || 'sms',
          subject: workflow.subject || '',
          body: workflow.body || '',
        });
      }
      if (workflow.type === 'proposal.compose') {
        setProposalForm({
          client_name: workflow.client_name || '',
          to_email: workflow.to_email || '',
          title: workflow.title || 'Client financing proposal',
          variant: workflow.variant || 'buyer',
          home_price: String(workflow.home_price ?? 825000),
          down_payment: String(workflow.down_payment ?? 82500),
          annual_rate_percent: String(workflow.annual_rate_percent ?? 6.625),
          term_years: String(workflow.term_years ?? 30),
          annual_taxes: String(workflow.annual_taxes ?? 0),
          annual_insurance: String(workflow.annual_insurance ?? 0),
          monthly_pmi: String(workflow.monthly_pmi ?? 0),
          monthly_hoa: String(workflow.monthly_hoa ?? 0),
          fixed30_rate: String(workflow.fixed30_rate ?? workflow.annual_rate_percent ?? 6.625),
          arm5_rate: String(workflow.arm5_rate ?? 5.875),
          arm7_rate: String(workflow.arm7_rate ?? 6.05),
          arm10_rate: String(workflow.arm10_rate ?? 6.2),
          current_loan_balance: workflow.current_loan_balance != null ? String(workflow.current_loan_balance) : '',
          current_rate_percent: workflow.current_rate_percent != null ? String(workflow.current_rate_percent) : '',
          current_term_years: workflow.current_term_years != null ? String(workflow.current_term_years) : '',
          current_monthly_payment: workflow.current_monthly_payment != null ? String(workflow.current_monthly_payment) : '',
        });
      }
      setOverlay({ workflow, open: true });
    });
  }, []);

  const title = useMemo(() => {
    if (!overlay.workflow) return '';
    if (overlay.workflow.type === 'task.create') return 'Quick Task';
    if (overlay.workflow.type === 'mail.compose') return 'Quick Mail Draft';
    if (overlay.workflow.type === 'calendar.compose') return 'Quick Calendar Event';
    if (overlay.workflow.type === 'lead.note') return 'Lead Note';
    if (overlay.workflow.type === 'lead.message') return 'Lead Message';
    if (overlay.workflow.type === 'proposal.compose') return 'Proposal Composer';
    if (overlay.workflow.type === 'workspace.studio') return 'Listing Draft Handoff';
    return 'Quick Flow';
  }, [overlay.workflow]);
  const leadContext = useMemo(() => workflowLeadContext(overlay.workflow), [overlay.workflow]);

  function closeOverlay() {
    setOverlay({ workflow: null, open: false });
    setError(null);
  }

  async function createTask() {
    setBusy('create');
    setError(null);
    try {
      await sendJson('/tasks', {
        title: taskForm.title,
        due_date: new Date(taskForm.due_date).toISOString(),
        priority: taskForm.priority,
        status: 'open',
        related_entity_type: taskForm.related_entity_type,
        related_entity_id: taskForm.related_entity_id ? Number(taskForm.related_entity_id) : null,
        notes: taskForm.notes || null,
      });
      recordRecentAction({ label: 'Task Created', description: taskForm.title, route: '/tasks', workflow: { type: 'task.create', title: taskForm.title } }, 'action');
      closeOverlay();
      router.push('/tasks');
    } catch (taskError) {
      setError(taskError instanceof Error ? taskError.message : 'Unable to create task.');
    } finally {
      setBusy(null);
    }
  }

  async function saveDraft(sendAfterSave: boolean) {
    setBusy(sendAfterSave ? 'send' : 'save');
    setError(null);
    try {
      const draft = await sendJson<{ id: string }>('/integrations/mail/drafts', {
        draft_id: mailForm.draft_id || undefined,
        to_email: mailForm.to_email || null,
        subject: mailForm.subject,
        body: mailForm.body,
        tone: mailForm.tone,
      });
      if (sendAfterSave) {
        await sendJson(`/integrations/mail/drafts/${draft.id}/send`, {});
      }
      recordRecentAction({ label: sendAfterSave ? 'Mail Sent' : 'Mail Draft Saved', description: mailForm.subject, route: `/mail?draft=${draft.id}`, workflow: { type: 'mail.compose', subject: mailForm.subject } }, 'action');
      closeOverlay();
      router.push(`/mail?draft=${draft.id}`);
    } catch (mailError) {
      setError(mailError instanceof Error ? mailError.message : 'Unable to save mail draft.');
    } finally {
      setBusy(null);
    }
  }

  async function createCalendarEvent() {
    setBusy('create');
    setError(null);
    try {
      const created = await sendJson<{ event?: { id?: string | null } }>('/integrations/calendar/events', calendarForm);
      recordRecentAction({ label: 'Event Created', description: calendarForm.title, route: created.event?.id ? `/calendar?event=${created.event.id}` : '/calendar', workflow: { type: 'calendar.compose', title: calendarForm.title } }, 'action');
      closeOverlay();
      router.push(created.event?.id ? `/calendar?event=${created.event.id}` : '/calendar');
    } catch (calendarError) {
      setError(calendarError instanceof Error ? calendarError.message : 'Unable to create calendar event.');
    } finally {
      setBusy(null);
    }
  }

  if (!overlay.open || !overlay.workflow) {
    return null;
  }

  async function saveLeadNote() {
    setBusy('save');
    setError(null);
    try {
      const leadId = Number(leadNoteForm.lead_id);
      await sendJson(`/leads/${leadId}/interactions`, {
        interaction_type: leadNoteForm.interaction_type,
        content: leadNoteForm.note,
      });
      recordRecentAction({ label: 'Lead Note Saved', description: leadNoteForm.title || leadNoteForm.note.slice(0, 60), route: `/leads/${leadId}`, workflow: { type: 'lead.note', lead_id: leadId } }, 'action');
      closeOverlay();
      router.push(`/leads/${leadId}`);
    } catch (noteError) {
      setError(noteError instanceof Error ? noteError.message : 'Unable to save lead note.');
    } finally {
      setBusy(null);
    }
  }

  async function sendLeadMessage() {
    setBusy('send');
    setError(null);
    try {
      const leadId = Number(leadMessageForm.lead_id);
      await sendJson(`/leads/${leadId}/messages/send`, {
        channel: leadMessageForm.channel,
        subject: leadMessageForm.channel === 'email' ? (leadMessageForm.subject || null) : null,
        body: leadMessageForm.body,
      });
      recordRecentAction(
        {
          label: leadMessageForm.channel === 'sms' ? 'Lead Text Sent' : 'Lead Email Sent',
          description: leadMessageForm.body.slice(0, 80),
          route: `/leads/${leadId}`,
          workflow: {
            type: 'lead.message',
            lead_id: leadId,
            channel: leadMessageForm.channel,
          },
        },
        'action',
      );
      closeOverlay();
      router.push(`/leads/${leadId}`);
    } catch (messageError) {
      setError(messageError instanceof Error ? messageError.message : 'Unable to send lead message.');
    } finally {
      setBusy(null);
    }
  }

  async function createProposal() {
    setBusy('create');
    setError(null);
    try {
      const created = await sendJson<{ proposal_id: string; draft_id?: string | null }>('/integrations/mail/proposals', {
        client_name: proposalForm.client_name || null,
        to_email: proposalForm.to_email || null,
        title: proposalForm.title,
        variant: proposalForm.variant,
        home_price: Number(proposalForm.home_price),
        down_payment: Number(proposalForm.down_payment),
        annual_rate_percent: Number(proposalForm.annual_rate_percent),
        term_years: Number(proposalForm.term_years),
        annual_taxes: Number(proposalForm.annual_taxes),
        annual_insurance: Number(proposalForm.annual_insurance),
        monthly_pmi: Number(proposalForm.monthly_pmi),
        monthly_hoa: Number(proposalForm.monthly_hoa),
        fixed30_rate: Number(proposalForm.fixed30_rate),
        arm5_rate: Number(proposalForm.arm5_rate),
        arm7_rate: Number(proposalForm.arm7_rate),
        arm10_rate: Number(proposalForm.arm10_rate),
        current_loan_balance: proposalForm.current_loan_balance ? Number(proposalForm.current_loan_balance) : null,
        current_rate_percent: proposalForm.current_rate_percent ? Number(proposalForm.current_rate_percent) : null,
        current_term_years: proposalForm.current_term_years ? Number(proposalForm.current_term_years) : null,
        current_monthly_payment: proposalForm.current_monthly_payment ? Number(proposalForm.current_monthly_payment) : null,
      });
      recordRecentAction({ label: 'Proposal Created', description: proposalForm.title, route: created.draft_id ? `/mail?draft=${created.draft_id}` : '/finance', workflow: { type: 'proposal.compose', title: proposalForm.title, variant: proposalForm.variant } }, 'action');
      closeOverlay();
      router.push(created.draft_id ? `/mail?draft=${created.draft_id}` : '/finance');
    } catch (proposalError) {
      setError(proposalError instanceof Error ? proposalError.message : 'Unable to create proposal.');
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className={styles.backdrop} role="presentation" onClick={closeOverlay}>
      <section className={styles.modal} role="dialog" aria-modal="true" aria-label={title} onClick={(event) => event.stopPropagation()}>
        <div className={styles.header}>
          <div>
            <div className={styles.eyebrow}>Quick Flow</div>
            <h2 className={styles.title}>{title}</h2>
          </div>
          <button type="button" className={styles.closeButton} onClick={closeOverlay}>Close</button>
        </div>

        {leadContext ? (
          <div className={styles.summaryCard}>
            <strong>{leadContext.name || `Lead #${leadContext.leadId || 'Unknown'}`}</strong>
            <p>
              {[leadContext.email, leadContext.phone].filter(Boolean).join(' • ') || 'No contact details on this quick flow yet.'}
            </p>
            <p>{leadContext.context || 'No extra lead context attached to this quick flow.'}</p>
          </div>
        ) : null}

        {overlay.workflow.type === 'task.create' ? (
          <div className={styles.formGrid}>
            <label className={styles.field}>
              <span>Title</span>
              <input value={taskForm.title} onChange={(event) => setTaskForm((current) => ({ ...current, title: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Due</span>
              <input type="datetime-local" value={taskForm.due_date} onChange={(event) => setTaskForm((current) => ({ ...current, due_date: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Priority</span>
              <select value={taskForm.priority} onChange={(event) => setTaskForm((current) => ({ ...current, priority: event.target.value as 'low' | 'medium' | 'high' }))}>
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
              </select>
            </label>
            <label className={styles.field}>
              <span>Entity</span>
              <select value={taskForm.related_entity_type} onChange={(event) => setTaskForm((current) => ({ ...current, related_entity_type: event.target.value as 'listing' | 'lead' | 'pipeline' }))}>
                <option value="listing">listing</option>
                <option value="lead">lead</option>
                <option value="pipeline">pipeline</option>
              </select>
            </label>
            <label className={`${styles.field} ${styles.spanTwo}`}>
              <span>Notes</span>
              <textarea value={taskForm.notes} onChange={(event) => setTaskForm((current) => ({ ...current, notes: event.target.value }))} />
            </label>
            <div className={styles.actions}>
              <button type="button" className={styles.primaryButton} disabled={busy !== null} onClick={createTask}>Create Task</button>
            </div>
          </div>
        ) : null}

        {overlay.workflow.type === 'mail.compose' ? (
          <div className={styles.formGrid}>
            <label className={styles.field}>
              <span>To</span>
              <input value={mailForm.to_email} onChange={(event) => setMailForm((current) => ({ ...current, to_email: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Subject</span>
              <input value={mailForm.subject} onChange={(event) => setMailForm((current) => ({ ...current, subject: event.target.value }))} />
            </label>
            <label className={`${styles.field} ${styles.spanTwo}`}>
              <span>Body</span>
              <textarea value={mailForm.body} onChange={(event) => setMailForm((current) => ({ ...current, body: event.target.value }))} />
            </label>
            <div className={styles.actions}>
              <button type="button" className={styles.secondaryButton} disabled={busy !== null} onClick={() => saveDraft(false)}>Save Draft</button>
              <button type="button" className={styles.primaryButton} disabled={busy !== null} onClick={() => saveDraft(true)}>Save and Send</button>
            </div>
          </div>
        ) : null}

        {overlay.workflow.type === 'calendar.compose' ? (
          <div className={styles.formGrid}>
            <label className={styles.field}>
              <span>Title</span>
              <input value={calendarForm.title} onChange={(event) => setCalendarForm((current) => ({ ...current, title: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Starts</span>
              <input type="datetime-local" value={calendarForm.starts_at} onChange={(event) => setCalendarForm((current) => ({ ...current, starts_at: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Ends</span>
              <input type="datetime-local" value={calendarForm.ends_at} onChange={(event) => setCalendarForm((current) => ({ ...current, ends_at: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Location</span>
              <input value={calendarForm.location} onChange={(event) => setCalendarForm((current) => ({ ...current, location: event.target.value }))} />
            </label>
            <label className={`${styles.field} ${styles.spanTwo}`}>
              <span>Description</span>
              <textarea value={calendarForm.description} onChange={(event) => setCalendarForm((current) => ({ ...current, description: event.target.value }))} />
            </label>
            <div className={styles.actions}>
              <button type="button" className={styles.primaryButton} disabled={busy !== null} onClick={createCalendarEvent}>Create Event</button>
            </div>
          </div>
        ) : null}

        {overlay.workflow.type === 'lead.note' ? (
          <div className={styles.formGrid}>
            <label className={styles.field}>
              <span>Lead ID</span>
              <input value={leadNoteForm.lead_id} onChange={(event) => setLeadNoteForm((current) => ({ ...current, lead_id: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Type</span>
              <select value={leadNoteForm.interaction_type} onChange={(event) => setLeadNoteForm((current) => ({ ...current, interaction_type: event.target.value as 'note' | 'call' | 'email' | 'tour' | 'offer' }))}>
                <option value="note">note</option>
                <option value="call">call</option>
                <option value="email">email</option>
                <option value="tour">tour</option>
                <option value="offer">offer</option>
              </select>
            </label>
            <label className={`${styles.field} ${styles.spanTwo}`}>
              <span>Note</span>
              <textarea value={leadNoteForm.note} onChange={(event) => setLeadNoteForm((current) => ({ ...current, note: event.target.value }))} />
            </label>
            <div className={styles.actions}>
              <button type="button" className={styles.primaryButton} disabled={busy !== null} onClick={saveLeadNote}>Save Note</button>
            </div>
          </div>
        ) : null}

        {overlay.workflow.type === 'lead.message' ? (
          <div className={styles.formGrid}>
            <label className={styles.field}>
              <span>Lead ID</span>
              <input value={leadMessageForm.lead_id} onChange={(event) => setLeadMessageForm((current) => ({ ...current, lead_id: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Channel</span>
              <select value={leadMessageForm.channel} onChange={(event) => setLeadMessageForm((current) => ({ ...current, channel: event.target.value as 'sms' | 'email' }))}>
                <option value="sms">sms</option>
                <option value="email">email</option>
              </select>
            </label>
            {leadMessageForm.channel === 'email' ? (
              <label className={`${styles.field} ${styles.spanTwo}`}>
                <span>Subject</span>
                <input value={leadMessageForm.subject} onChange={(event) => setLeadMessageForm((current) => ({ ...current, subject: event.target.value }))} />
              </label>
            ) : null}
            <label className={`${styles.field} ${styles.spanTwo}`}>
              <span>Message</span>
              <textarea value={leadMessageForm.body} onChange={(event) => setLeadMessageForm((current) => ({ ...current, body: event.target.value }))} />
            </label>
            <div className={styles.actions}>
              <button type="button" className={styles.primaryButton} disabled={busy !== null || !leadMessageForm.lead_id || !leadMessageForm.body.trim()} onClick={sendLeadMessage}>
                Send {leadMessageForm.channel === 'sms' ? 'Text' : 'Email'}
              </button>
            </div>
          </div>
        ) : null}

        {overlay.workflow.type === 'proposal.compose' ? (
          <div className={styles.formGrid}>
            <label className={styles.field}>
              <span>Client Name</span>
              <input value={proposalForm.client_name} onChange={(event) => setProposalForm((current) => ({ ...current, client_name: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Email</span>
              <input value={proposalForm.to_email} onChange={(event) => setProposalForm((current) => ({ ...current, to_email: event.target.value }))} />
            </label>
            <label className={styles.field}>
              <span>Variant</span>
              <select value={proposalForm.variant} onChange={(event) => setProposalForm((current) => ({ ...current, variant: event.target.value as 'buyer' | 'agent' | 'refinance' }))}>
                <option value="buyer">buyer</option>
                <option value="agent">agent</option>
                <option value="refinance">refinance</option>
              </select>
            </label>
            <label className={styles.field}>
              <span>Title</span>
              <input value={proposalForm.title} onChange={(event) => setProposalForm((current) => ({ ...current, title: event.target.value }))} />
            </label>
            <label className={styles.field}><span>Home Price</span><input value={proposalForm.home_price} onChange={(event) => setProposalForm((current) => ({ ...current, home_price: event.target.value }))} /></label>
            <label className={styles.field}><span>Down Payment</span><input value={proposalForm.down_payment} onChange={(event) => setProposalForm((current) => ({ ...current, down_payment: event.target.value }))} /></label>
            <label className={styles.field}><span>Rate %</span><input value={proposalForm.annual_rate_percent} onChange={(event) => setProposalForm((current) => ({ ...current, annual_rate_percent: event.target.value }))} /></label>
            <label className={styles.field}><span>Term</span><input value={proposalForm.term_years} onChange={(event) => setProposalForm((current) => ({ ...current, term_years: event.target.value }))} /></label>
            <label className={styles.field}><span>Taxes / Year</span><input value={proposalForm.annual_taxes} onChange={(event) => setProposalForm((current) => ({ ...current, annual_taxes: event.target.value }))} /></label>
            <label className={styles.field}><span>Insurance / Year</span><input value={proposalForm.annual_insurance} onChange={(event) => setProposalForm((current) => ({ ...current, annual_insurance: event.target.value }))} /></label>
            <label className={styles.field}><span>30Y Fixed</span><input value={proposalForm.fixed30_rate} onChange={(event) => setProposalForm((current) => ({ ...current, fixed30_rate: event.target.value }))} /></label>
            <label className={styles.field}><span>5Y ARM</span><input value={proposalForm.arm5_rate} onChange={(event) => setProposalForm((current) => ({ ...current, arm5_rate: event.target.value }))} /></label>
            <label className={styles.field}><span>7Y ARM</span><input value={proposalForm.arm7_rate} onChange={(event) => setProposalForm((current) => ({ ...current, arm7_rate: event.target.value }))} /></label>
            <label className={styles.field}><span>10Y ARM</span><input value={proposalForm.arm10_rate} onChange={(event) => setProposalForm((current) => ({ ...current, arm10_rate: event.target.value }))} /></label>
            <div className={styles.actions}>
              <button type="button" className={styles.primaryButton} disabled={busy !== null} onClick={createProposal}>Create Proposal</button>
            </div>
          </div>
        ) : null}

        {overlay.workflow.type === 'workspace.studio' ? (
          <div className={styles.formGrid}>
            <div className={`${styles.summaryCard} ${styles.spanTwo}`}>
              <strong>{overlay.workflow.address || 'Listing draft handoff ready'}</strong>
              <p>
                {[overlay.workflow.city, overlay.workflow.neighborhood].filter(Boolean).join(' | ') || 'Workspace draft context loaded'}
              </p>
              {overlay.workflow.draft?.headline ? <p>{overlay.workflow.draft.headline}</p> : null}
              {overlay.workflow.draft?.zillow_description ? <p>{overlay.workflow.draft.zillow_description}</p> : null}
            </div>
            <div className={styles.actions}>
              <button
                type="button"
                className={styles.primaryButton}
                onClick={() => {
                  persistAssistantWorkflow(overlay.workflow);
                  closeOverlay();
                  router.push('/workspace');
                }}
              >
                Open Zillow Creator
              </button>
            </div>
          </div>
        ) : null}

        {error ? <div className={styles.error}>{error}</div> : null}
      </section>
    </div>
  );
}
