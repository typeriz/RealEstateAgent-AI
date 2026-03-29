'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';

import LeadQuickActions from '@/components/leads/LeadQuickActions';
import ReplySuggestions from '@/components/leads/ReplySuggestions';
import ScoreBadge from '@/components/ui/ScoreBadge';
import ToastStack from '@/components/ui/ToastStack';
import { persistPendingAssistantContext } from '@/lib/assistantContext';
import { useToastStack } from '@/hooks/useToastStack';
import { persistAssistantWorkflow } from '@/lib/assistantWorkflow';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import type { GeneratedMessage, LeadAutomationRunSummary, LeadDetail, LeadIntakeSource, LeadSequenceTemplate, LeadStage, LeadSummary, Recommendation, ReplySuggestion, ReplySuggestionStrategy, ReplySuggestionTone, SmsProviderStatus } from '@/types/dashboard';

import styles from './page.module.css';

const stages: LeadStage[] = ['new', 'contacted', 'qualified', 'nurturing', 'appointment_set', 'active_buyer', 'active_seller', 'touring', 'offer', 'closed', 'lost'];
const draftKinds = [
  { value: 'first_response', label: 'First response' },
  { value: 'follow_up', label: 'Follow-up' },
  { value: 'nurture', label: 'Nurture' },
  { value: 'appointment_booking', label: 'Appointment booking' },
  { value: 'offer_support', label: 'Offer support' },
  { value: 'listing_intro', label: 'Listing intro' },
  { value: 'open_house_invite', label: 'Open house invite' },
  { value: 'check_in', label: 'Check-in' },
  { value: 'reactivation', label: 'Reactivation' },
] as const;
type HeatFilter = 'all' | 'hot' | 'warm' | 'cold';
type SortMode = 'newest' | 'oldest' | 'heat' | 'a_z';
type DraftChannel = 'email' | 'text';
type DraftTone = 'professional' | 'friendly' | 'urgent' | 'luxury';
type DraftKind = (typeof draftKinds)[number]['value'];
type InteractionDirection = 'inbound' | 'outbound' | 'internal';
type InteractionChannel = 'email' | 'text' | 'call' | 'note';

const emptyLeadForm = {
  name: '',
  phone: '',
  email: '',
  budget: '',
  preferences: '',
  notes: '',
  source: 'manual',
  lead_message: '',
};

export default function LeadsPage() {
  const router = useRouter();
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [selected, setSelected] = useState<LeadDetail | null>(null);
  const [selectedLeadIds, setSelectedLeadIds] = useState<number[]>([]);
  const [filter, setFilter] = useState<LeadStage | 'all'>('all');
  const [heatFilter, setHeatFilter] = useState<HeatFilter>('all');
  const [sortMode, setSortMode] = useState<SortMode>('newest');
  const [directoryLetter, setDirectoryLetter] = useState<string>('all');
  const [search, setSearch] = useState('');
  const [conversationDraft, setConversationDraft] = useState('');
  const [interactionDirection, setInteractionDirection] = useState<InteractionDirection>('outbound');
  const [interactionChannel, setInteractionChannel] = useState<InteractionChannel>('text');
  const [draftChannel, setDraftChannel] = useState<DraftChannel>('email');
  const [draftTone, setDraftTone] = useState<DraftTone>('professional');
  const [draftKind, setDraftKind] = useState<DraftKind>('follow_up');
  const [replySuggestionTone, setReplySuggestionTone] = useState<ReplySuggestionTone>('friendly');
  const [replySuggestionStrategy, setReplySuggestionStrategy] = useState<ReplySuggestionStrategy>('auto');
  const [replySuggestions, setReplySuggestions] = useState<ReplySuggestion[]>([]);
  const [replySuggestionsHidden, setReplySuggestionsHidden] = useState(false);
  const [loadingReplySuggestions, setLoadingReplySuggestions] = useState(false);
  const [creatingLead, setCreatingLead] = useState(false);
  const [working, setWorking] = useState(false);
  const [leadForm, setLeadForm] = useState(emptyLeadForm);
  const [intakeSources, setIntakeSources] = useState<LeadIntakeSource[]>([]);
  const [sequenceTemplates, setSequenceTemplates] = useState<LeadSequenceTemplate[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState('new-lead-speed-to-lead');
  const [templateDrafts, setTemplateDrafts] = useState<Record<string, LeadSequenceTemplate>>({});
  const [smsStatus, setSmsStatus] = useState<SmsProviderStatus | null>(null);
  const [proactiveRecommendations, setProactiveRecommendations] = useState<Recommendation[]>([]);

  async function loadLeads(preferredLeadId?: number) {
    const data = await fetchJson<LeadSummary[]>('/leads');
    setLeads(data);
    const nextId = preferredLeadId ?? selected?.id ?? data[0]?.id;
    if (nextId) {
      const [detail, proactive] = await Promise.all([
        fetchJson<LeadDetail>(`/leads/${nextId}`),
        fetchJson<Recommendation[]>(`/proactive/recommendations?surface=leads&entity_type=lead&entity_id=${nextId}&limit=4`),
      ]);
      setSelected(detail);
      setProactiveRecommendations(proactive);
      if (!replySuggestionsHidden) {
        await loadReplySuggestions(nextId, replySuggestionTone, replySuggestionStrategy);
      }
    } else {
      setSelected(null);
      setProactiveRecommendations([]);
      setReplySuggestions([]);
    }
  }

  useEffect(() => {
    loadLeads().catch((error: Error) => notifyError(error.message));
  }, []);

  useEffect(() => {
    Promise.all([
      fetchJson<LeadIntakeSource[]>('/leads/intake/sources'),
      fetchJson<LeadSequenceTemplate[]>('/leads/sequence-templates'),
      fetchJson<SmsProviderStatus>('/integrations/sms'),
    ])
      .then(([sources, templates, sms]) => {
        setIntakeSources(sources);
        setSequenceTemplates(templates);
        setTemplateDrafts(Object.fromEntries(templates.map((template) => [template.id, template])));
        setSmsStatus(sms);
        if (templates[0] && !templates.find((item) => item.id === selectedTemplateId)) {
          setSelectedTemplateId(templates[0].id);
        }
      })
      .catch((error: Error) => notifyError(error.message));
  }, []);

  const visible = useMemo(() => {
    return [...leads]
      .filter((lead) => {
        const matchesFilter = filter === 'all' || lead.stage === filter;
        const matchesHeat = heatFilter === 'all' || lead.heat_score === heatFilter;
        const matchesDirectory = directoryLetter === 'all' || getDirectoryLetter(lead.name) === directoryLetter;
        const needle = search.trim().toLowerCase();
        const haystack = `${lead.name} ${lead.email ?? ''} ${lead.phone ?? ''} ${lead.property_address ?? ''} ${lead.source} ${lead.notes ?? ''} ${lead.next_best_action ?? ''} ${lead.ai_summary ?? ''} ${lead.tags.join(' ')}`.toLowerCase();
        return matchesFilter && matchesHeat && matchesDirectory && (!needle || haystack.includes(needle));
      })
      .sort((a, b) => {
        if (sortMode === 'a_z') return a.name.localeCompare(b.name);
        if (sortMode === 'heat') return heatRank(a.heat_score) - heatRank(b.heat_score);
        const left = new Date(a.created_at).getTime();
        const right = new Date(b.created_at).getTime();
        return sortMode === 'oldest' ? left - right : right - left;
      });
  }, [directoryLetter, filter, heatFilter, leads, search, sortMode]);

  const directoryCounts = useMemo(() => {
    return leads.reduce<Record<string, number>>((accumulator, lead) => {
      const letter = getDirectoryLetter(lead.name);
      accumulator[letter] = (accumulator[letter] || 0) + 1;
      return accumulator;
    }, {});
  }, [leads]);

  const stats = useMemo(() => ({
    total: leads.length,
    newLeads: leads.filter((lead) => lead.stage === 'new').length,
    hotLeads: leads.filter((lead) => lead.heat_score === 'hot').length,
    replyNeeded: leads.filter((lead) => lead.reply_needed).length,
    appointmentsReady: leads.filter((lead) => lead.tags.includes('Appointment ready')).length,
  }), [leads]);

  const quickStats = useMemo(() => ([
    { label: 'New', value: stats.newLeads, tone: 'default' },
    { label: 'Reply Needed', value: stats.replyNeeded, tone: 'accent' },
    { label: 'Hot', value: stats.hotLeads, tone: 'accent' },
    { label: 'A-Z', value: directoryLetter === 'all' ? 'All' : directoryLetter, tone: 'default' },
  ]), [directoryLetter, stats.hotLeads, stats.newLeads, stats.replyNeeded]);

  async function openLead(id: number) {
    const [detail, proactive] = await Promise.all([
      fetchJson<LeadDetail>(`/leads/${id}`),
      fetchJson<Recommendation[]>(`/proactive/recommendations?surface=leads&entity_type=lead&entity_id=${id}&limit=4`),
    ]);
    setSelected(detail);
    setProactiveRecommendations(proactive);
    if (!replySuggestionsHidden) {
      await loadReplySuggestions(id, replySuggestionTone, replySuggestionStrategy);
    }
  }

  async function loadReplySuggestions(
    leadId: number,
    tone: ReplySuggestionTone = replySuggestionTone,
    strategy: ReplySuggestionStrategy = replySuggestionStrategy,
  ) {
    setLoadingReplySuggestions(true);
    try {
      const suggestions = await sendJson<ReplySuggestion[]>(`/leads/${leadId}/reply-suggestions`, {
        tone,
        strategy,
        count: 3,
      });
      setReplySuggestions(suggestions);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to generate reply suggestions.');
      setReplySuggestions([]);
    } finally {
      setLoadingReplySuggestions(false);
    }
  }

  async function updateRecommendationState(recommendation: Recommendation, status: 'snoozed' | 'not_relevant' | 'done') {
    try {
      await updateJson(`/recommendations/${recommendation.id}/state`, {
        status,
        snooze_hours: status === 'snoozed' ? 6 : undefined,
        recommendation_type: recommendation.recommendation_type,
        title: recommendation.title,
        reason: recommendation.reason,
        related_entity_type: recommendation.related_entity_type,
        related_entity_id: recommendation.related_entity_id,
        entity_label: recommendation.entity_label,
        action_path: recommendation.action_path,
        suggested_prompt: recommendation.suggested_prompt,
        source_signals: recommendation.source_signals,
      });
      if (selected) {
        const refreshed = await fetchJson<Recommendation[]>(`/proactive/recommendations?surface=leads&entity_type=lead&entity_id=${selected.id}&limit=4`);
        setProactiveRecommendations(refreshed);
      }
      notifySuccess(
        status === 'snoozed'
          ? 'Recommendation snoozed.'
          : status === 'done'
            ? 'Recommendation completed.'
            : 'Recommendation dismissed.',
      );
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update recommendation.');
    }
  }

  async function updateStage(stage: LeadStage) {
    if (!selected) return;
    try {
      const updated = await updateJson<LeadDetail>(`/leads/${selected.id}`, { stage });
      setSelected(updated);
      setLeads((current) => current.map((lead) => (lead.id === updated.id ? updated : lead)));
      notifySuccess(`Moved ${updated.name} to ${humanizeStage(stage)}.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update lead stage.');
    }
  }

  async function createLead() {
    if (!leadForm.name.trim()) {
      notifyError('Lead name is required.');
      return;
    }
    setCreatingLead(true);
    try {
      const created = await sendJson<LeadDetail>('/leads/intake', {
        source: leadForm.source.trim() || 'manual',
        sequence_template_id: selectedTemplateId || null,
        payload: {
          name: leadForm.name.trim(),
          phone: leadForm.phone.trim() || null,
          email: leadForm.email.trim() || null,
          budget: leadForm.budget ? Number(leadForm.budget) : null,
          preferences: leadForm.preferences,
          notes: leadForm.notes.trim() || null,
          source: leadForm.source.trim() || 'manual',
          message: leadForm.lead_message.trim() || `New inbound inquiry from ${leadForm.name.trim()}.`,
          lead_message: leadForm.lead_message.trim() || `New inbound inquiry from ${leadForm.name.trim()}.`,
          property_address: '',
        },
      });
      setLeadForm(emptyLeadForm);
      notifySuccess(`Lead added: ${created.name}`);
      await loadLeads(created.id);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to create lead.');
    } finally {
      setCreatingLead(false);
    }
  }

  function openLeadAssistant(lead: LeadSummary, prompt?: string) {
    const nextPrompt = prompt || `Summarize ${lead.name}, qualify their readiness, and draft the best next response.`;
    const nextContext = { route: `/leads/${lead.id}`, entity_type: 'lead' as const, entity_id: lead.id };
    window.dispatchEvent(
      new CustomEvent('assistant:set-context', {
        detail: {
          open: true,
          prompt: nextPrompt,
          context: nextContext,
        },
      }),
    );
    persistPendingAssistantContext({ prompt: nextPrompt, context: nextContext });
    router.push('/command-center');
  }

  async function addConversationMessage() {
    if (!selected || !conversationDraft.trim()) return;
    setWorking(true);
    try {
      await sendJson(`/leads/${selected.id}/interactions`, {
        interaction_type: interactionChannel === 'call' ? 'call' : interactionChannel === 'email' ? 'email' : 'note',
        direction: interactionDirection,
        channel: interactionChannel,
        content: conversationDraft.trim(),
      });
      setConversationDraft('');
      await loadLeads(selected.id);
      if (!replySuggestionsHidden) {
        await loadReplySuggestions(selected.id);
      }
      notifySuccess(interactionDirection === 'inbound' ? 'Inbound message logged.' : 'Outbound message logged.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to log conversation update.');
    } finally {
      setWorking(false);
    }
  }

  async function generateSmartDraft() {
    if (!selected) return;
    setWorking(true);
    try {
      await sendJson<GeneratedMessage>(`/leads/${selected.id}/smart-drafts/generate`, {
        channel: draftChannel,
        tone: draftTone,
        draft_kind: draftKind,
      });
      await loadLeads(selected.id);
      notifySuccess(`${humanizeDraftKind(draftKind)} drafted for ${selected.name}.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to generate smart draft.');
    } finally {
      setWorking(false);
    }
  }

  async function updateDraft(draftId: string, payload: Partial<GeneratedMessage>) {
    if (!selected) return;
    setWorking(true);
    try {
      await updateJson<GeneratedMessage>(`/leads/${selected.id}/followup-drafts/${draftId}`, payload);
      await loadLeads(selected.id);
      notifySuccess('Draft updated.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update draft.');
    } finally {
      setWorking(false);
    }
  }

  async function copyDraft(body: string) {
    if (!navigator?.clipboard) {
      notifyError('Clipboard access is unavailable.');
      return;
    }
    await navigator.clipboard.writeText(body);
    notifySuccess('Draft copied.');
  }

  function insertReplySuggestion(text: string, mode: 'replace' | 'append') {
    setConversationDraft((current) => {
      if (mode === 'append' && current.trim()) {
        return `${current.trim()}\n\n${text}`;
      }
      return text;
    });
    setInteractionDirection('outbound');
    setInteractionChannel('text');
    notifySuccess(mode === 'append' ? 'Suggestion appended to the composer.' : 'Suggestion inserted into the composer.');
  }

  async function sendTextDraft(draft: GeneratedMessage) {
    if (!selected?.phone) {
      notifyError('This lead does not have a phone number for SMS.');
      return;
    }
    setWorking(true);
    try {
      await sendJson('/integrations/sms/send', {
        lead_id: selected.id,
        to_phone: selected.phone,
        body: draft.body,
        provider: smsStatus?.selected_provider,
      });
      await updateJson<GeneratedMessage>(`/leads/${selected.id}/followup-drafts/${draft.id}`, { status: 'sent', log_interaction: false });
      await loadLeads(selected.id);
      notifySuccess(`SMS handed to ${smsStatus?.selected_provider || 'local preview'}.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to hand off SMS.');
    } finally {
      setWorking(false);
    }
  }

  function openDraftInMail(draft: GeneratedMessage) {
    if (!selected) return;
    persistAssistantWorkflow({
      type: 'mail.compose',
      to_email: selected.email || '',
      subject: draft.subject || `Follow-up with ${selected.name}`,
      body: draft.body,
    });
    router.push('/mail');
  }

  async function saveTemplate(templateId: string) {
    const draft = templateDrafts[templateId];
    if (!draft) return;
    setWorking(true);
    try {
      const updated = await updateJson<LeadSequenceTemplate>(`/leads/sequence-templates/${templateId}`, {
        name: draft.name,
        description: draft.description,
        default_channel: draft.default_channel,
        default_tone: draft.default_tone,
        pause_on_reply: draft.pause_on_reply,
        stages: draft.stages,
      });
      setSequenceTemplates((current) => current.map((item) => (item.id === templateId ? updated : item)));
      setTemplateDrafts((current) => ({ ...current, [templateId]: updated }));
      notifySuccess(`Saved sequence template: ${updated.name}`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to save sequence template.');
    } finally {
      setWorking(false);
    }
  }

  async function runAutomation() {
    setWorking(true);
    try {
      const summary = await sendJson<LeadAutomationRunSummary>('/leads/automation/run', {});
      await loadLeads(selected?.id);
      notifySuccess(
        summary.processed_leads
          ? `Automation ran on ${summary.processed_leads} leads, prepared ${summary.drafts_prepared} drafts, and sent ${summary.messages_sent} messages.`
          : 'No lead sequences were due right now.',
      );
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to run lead automation.');
    } finally {
      setWorking(false);
    }
  }

  async function updateAutomationState(payload: { enabled?: boolean; force_manual?: boolean; require_review?: boolean; pause_reason?: string | null }) {
    if (!selected) return;
    setWorking(true);
    try {
      const updated = await updateJson<LeadDetail>(`/leads/${selected.id}/automation-state`, payload);
      setSelected(updated);
      setLeads((current) => current.map((lead) => (lead.id === updated.id ? updated : lead)));
      notifySuccess('Lead automation state updated.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update lead automation state.');
    } finally {
      setWorking(false);
    }
  }

  async function resolveLeadReviewDraft(draftId: string, action: 'approve_send' | 'discard' | 'pause_automation' | 'mark_manual') {
    if (!selected) return;
    setWorking(true);
    try {
      const updated = await sendJson<LeadDetail>(`/leads/${selected.id}/followup-drafts/${draftId}/review`, {
        action,
        provider: smsStatus?.selected_provider === 'twilio' ? 'twilio' : undefined,
      });
      setSelected(updated);
      setLeads((current) => current.map((lead) => (lead.id === updated.id ? updated : lead)));
      notifySuccess(action === 'approve_send' ? 'Automation draft sent.' : action === 'discard' ? 'Queued draft discarded.' : action === 'pause_automation' ? 'Automation paused for this lead.' : 'Lead switched to manual review.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update review-required draft.');
    } finally {
      setWorking(false);
    }
  }

  function scheduleFollowUp() {
    if (!selected) return;
    const startsAt = selected.follow_up_sequence.scheduled_for || new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString();
    persistAssistantWorkflow({
      type: 'calendar.compose',
      title: `Follow up with ${selected.name}`,
      starts_at: startsAt,
      ends_at: new Date(new Date(startsAt).getTime() + 60 * 60 * 1000).toISOString(),
      description: selected.next_best_action || selected.appointment_intent.suggested_message || 'Lead follow-up',
      location: selected.property_address || '',
    });
    router.push('/calendar');
  }

  async function createTaskFromAction(title: string, notes: string, priority: 'low' | 'medium' | 'high' = 'medium') {
    if (!selected) return;
    setWorking(true);
    try {
      await sendJson('/tasks', {
        title,
        due_date: selected.follow_up_sequence.scheduled_for || new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority,
        status: 'open',
        review_state: 'new',
        recurring_rule: 'none',
        related_entity_type: 'lead',
        related_entity_id: selected.id,
        notes,
      });
      notifySuccess(`Task created for ${selected.name}.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to create task.');
    } finally {
      setWorking(false);
    }
  }

  async function bulkUpdateStage(stage: LeadStage) {
    if (!selectedLeadIds.length) return;
    try {
      await Promise.all(selectedLeadIds.map((leadId) => updateJson(`/leads/${leadId}`, { stage })));
      notifySuccess(`Updated ${selectedLeadIds.length} leads to ${humanizeStage(stage)}.`);
      setSelectedLeadIds([]);
      await loadLeads(selected?.id);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to bulk update leads.');
    }
  }

  async function bulkCreateFollowUpTasks() {
    if (!selectedLeadIds.length) return;
    setWorking(true);
    try {
      await Promise.all(
        selectedLeadIds.map((leadId) => {
          const lead = leads.find((item) => item.id === leadId);
          return sendJson('/tasks', {
            title: `Follow up with ${lead?.name || 'lead'}`,
            due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
            priority: lead?.heat_score === 'hot' ? 'high' : 'medium',
            status: 'open',
            related_entity_type: 'lead',
            related_entity_id: leadId,
            notes: lead?.next_best_action || 'Quick follow-up created from bulk mode.',
          });
        }),
      );
      notifySuccess(`Created ${selectedLeadIds.length} follow-up task${selectedLeadIds.length === 1 ? '' : 's'}.`);
      setSelectedLeadIds([]);
      await loadLeads(selected?.id);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to create bulk follow-up tasks.');
    } finally {
      setWorking(false);
    }
  }

  function bulkDraftGroupedFollowUps() {
    if (!selectedLeadIds.length) return;
    const selectedLeads = leads.filter((lead) => selectedLeadIds.includes(lead.id)).slice(0, 8);
    const names = selectedLeads.map((lead) => lead.name).join(', ');
    const prompt = `Draft grouped follow-up outreach for these leads: ${names}. Prioritize the hottest leads first, and keep each draft concise and agent-ready.`;
    window.dispatchEvent(
      new CustomEvent('assistant:set-context', {
        detail: {
          open: true,
          prompt,
          context: { route: '/leads' },
        },
      }),
    );
    persistPendingAssistantContext({ prompt, context: { route: '/leads' } });
    router.push('/command-center');
  }

  async function quickUpdateLeadStage(leadId: number, stage: LeadStage) {
    try {
      const updated = await updateJson<LeadDetail>(`/leads/${leadId}`, { stage });
      setLeads((current) => current.map((lead) => (lead.id === updated.id ? updated : lead)));
      if (selected?.id === leadId) {
        setSelected(updated);
      }
      notifySuccess(`Moved ${updated.name} to ${humanizeStage(stage)}.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update lead stage.');
    }
  }

  function toggleLeadSelection(leadId: number) {
    setSelectedLeadIds((current) => current.includes(leadId) ? current.filter((id) => id !== leadId) : [...current, leadId]);
  }

  const shouldShowReplySuggestions = !!selected && (selected.reply_needed || !!selected.conversation_messages.length || !!selected.next_best_action);
  const reviewDrafts = selected?.followup_drafts.filter((draft) => String(draft.metadata?.approval_state || '') === 'review_required') ?? [];
  const latestDrafts = selected?.followup_drafts.slice().reverse().slice(0, 3) ?? [];

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.hero}>
        <div className={styles.heroContent}>
          <div className={styles.eyebrow}>Lead Workspace</div>
          <h1 className={styles.title}>Keep the conversation moving without the extra dashboard noise.</h1>
          <p className={styles.subtitle}>Review the thread, see the clearest next move, and draft or log a response without leaving the lead flow. Intake and automation tools stay close, but out of the way.</p>
          <div className={styles.heroStats}>
            <div className={styles.heroStat}><span>Reply Needed</span><strong>{stats.replyNeeded}</strong></div>
            <div className={styles.heroStat}><span>Hot Leads</span><strong>{stats.hotLeads}</strong></div>
          </div>
          <div className={styles.inlineRow}>
            <button type="button" className={styles.buttonPrimary} onClick={runAutomation} disabled={working}>
              {working ? 'Running Automation...' : 'Run Sequence Automation'}
            </button>
            <span className={styles.panelMeta}>Run only when you want to force a pass now.</span>
          </div>
        </div>
        <section className={styles.intakeCard}>
          <div className={styles.sectionLabel}>New Lead Intake</div>
          <div className={styles.formGrid}>
            <input className={styles.input} placeholder="Lead name" value={leadForm.name} onChange={(event) => setLeadForm((current) => ({ ...current, name: event.target.value }))} />
            <input className={styles.input} placeholder="Email" value={leadForm.email} onChange={(event) => setLeadForm((current) => ({ ...current, email: event.target.value }))} />
            <input className={styles.input} placeholder="Phone" value={leadForm.phone} onChange={(event) => setLeadForm((current) => ({ ...current, phone: event.target.value }))} />
            <input className={styles.input} placeholder="Budget" value={leadForm.budget} onChange={(event) => setLeadForm((current) => ({ ...current, budget: event.target.value }))} />
            <select className={styles.select} value={leadForm.source} onChange={(event) => setLeadForm((current) => ({ ...current, source: event.target.value }))}>
              {(intakeSources.length ? intakeSources : [{ id: 'manual', label: 'Manual entry', description: '' }]).map((source) => (
                <option key={source.id} value={source.id}>{source.label}</option>
              ))}
            </select>
            <input className={styles.input} placeholder="Preferences, comma separated" value={leadForm.preferences} onChange={(event) => setLeadForm((current) => ({ ...current, preferences: event.target.value }))} />
          </div>
          <select className={styles.select} value={selectedTemplateId} onChange={(event) => setSelectedTemplateId(event.target.value)}>
            {sequenceTemplates.map((template) => <option key={template.id} value={template.id}>{template.name}</option>)}
          </select>
          <textarea className={styles.textarea} placeholder="Inbound message or inquiry" value={leadForm.lead_message} onChange={(event) => setLeadForm((current) => ({ ...current, lead_message: event.target.value }))} />
          <textarea className={styles.textareaCompact} placeholder="Notes" value={leadForm.notes} onChange={(event) => setLeadForm((current) => ({ ...current, notes: event.target.value }))} />
          <button type="button" className={styles.buttonPrimary} onClick={createLead} disabled={creatingLead}>
            {creatingLead ? 'Saving Lead...' : 'Add Lead'}
          </button>
        </section>
      </section>

      <section className={styles.shell}>
        <aside className={styles.inboxRail}>
          <div className={styles.panelHeader}>
            <div>
              <div className={styles.sectionLabel}>Conversion Hub</div>
              <strong>Lead Inbox</strong>
            </div>
            <span className={styles.panelMeta}>{visible.length} shown</span>
          </div>
          <div className={styles.toolbar}>
            <input className={styles.input} placeholder="Search name, source, property, notes, tags..." value={search} onChange={(event) => setSearch(event.target.value)} />
            <div className={styles.inlineRow}>
              <select className={styles.select} value={sortMode} onChange={(event) => setSortMode(event.target.value as SortMode)}>
                <option value="newest">Newest</option>
                <option value="oldest">Oldest</option>
                <option value="heat">Heat</option>
                <option value="a_z">A-Z</option>
              </select>
              <select className={styles.select} value={filter} onChange={(event) => setFilter(event.target.value as LeadStage | 'all')}>
                <option value="all">All stages</option>
                {stages.map((stage) => <option key={stage} value={stage}>{humanizeStage(stage)}</option>)}
              </select>
            </div>
            <div className={styles.filterRow}>
              {(['all', 'hot', 'warm', 'cold'] as HeatFilter[]).map((value) => (
                <button key={value} type="button" className={heatFilter === value ? styles.filterActive : styles.filter} onClick={() => setHeatFilter(value)}>
                  {value === 'all' ? 'All Heat' : capitalize(value)}
                </button>
              ))}
            </div>
            <details className={styles.disclosure}>
              <summary className={styles.disclosureSummary}>Directory and quick counts</summary>
              <div className={styles.summaryGrid}>
                {quickStats.map((item) => (
                  <article key={item.label} className={`${styles.summaryTile} ${item.tone === 'accent' ? styles.summaryTileAccent : ''}`}>
                    <span>{item.label}</span>
                    <strong>{item.value}</strong>
                  </article>
                ))}
              </div>
              <div className={styles.directoryGrid}>
                {['all', ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split(''), '#'].map((letter) => {
                  const count = letter === 'all' ? leads.length : (directoryCounts[letter] || 0);
                  return (
                    <button
                      key={letter}
                      type="button"
                      className={directoryLetter === letter ? styles.directoryButtonActive : styles.directoryButton}
                      onClick={() => setDirectoryLetter(letter)}
                    >
                      <span>{letter === 'all' ? 'All' : letter}</span>
                      <strong>{count}</strong>
                    </button>
                  );
                })}
              </div>
            </details>
          </div>

          {selectedLeadIds.length ? (
            <div className={styles.bulkBar}>
              <span className={styles.bulkLabel}>{selectedLeadIds.length} selected</span>
              <button type="button" className={styles.buttonSecondary} onClick={bulkCreateFollowUpTasks} disabled={working}>
                Create Follow-Up Tasks
              </button>
              <button type="button" className={styles.buttonSecondary} onClick={bulkDraftGroupedFollowUps}>
                Draft Group Follow-Ups
              </button>
              {(['contacted', 'qualified', 'nurturing', 'appointment_set'] as LeadStage[]).map((stage) => (
                <button key={stage} type="button" className={styles.filter} onClick={() => bulkUpdateStage(stage)}>
                  Move to {humanizeStage(stage)}
                </button>
              ))}
              <button type="button" className={styles.buttonSecondary} onClick={() => setSelectedLeadIds([])}>Clear</button>
            </div>
          ) : null}

          <div className={styles.leadList}>
            {visible.map((lead) => (
              <article key={lead.id} className={`${styles.leadRow} ${selected?.id === lead.id ? styles.leadRowActive : ''}`} onClick={() => openLead(lead.id)}>
                <div className={styles.rowTopCompact}>
                  <label className={styles.checkRow} onClick={(event) => event.stopPropagation()}>
                    <input type="checkbox" checked={selectedLeadIds.includes(lead.id)} onChange={() => toggleLeadSelection(lead.id)} />
                    <span />
                  </label>
                  <div className={styles.leadHeading}>
                    <strong>{lead.name}</strong>
                    <ScoreBadge value={lead.heat_score} variant={lead.heat_score} />
                  </div>
                </div>
                <div className={styles.leadMetaRow}>
                  <div className={styles.meta}>{lead.property_address || 'No property linked'} | {capitalize(lead.source)}</div>
                  <div className={styles.stateChips}>
                    {lead.reply_needed ? <span className={styles.replyBadge}>Reply needed</span> : null}
                    {isRecentLead(lead.created_at) ? <span className={styles.newTag}>New</span> : null}
                    {lead.unread_count ? <span className={styles.unreadTag}>{lead.unread_count} unread</span> : null}
                  </div>
                </div>
                <div className={styles.preview}>{lead.latest_message_preview || lead.ai_summary || 'No conversation summary yet.'}</div>
                <div className={styles.tagRow}>
                  {lead.tags.slice(0, 3).map((tag) => <span key={tag} className={styles.tag}>{tag}</span>)}
                </div>
                <div className={styles.rowActions}>
                  <select
                    className={styles.inlineSelect}
                    value={lead.stage}
                    onClick={(event) => event.stopPropagation()}
                    onChange={(event) => {
                      event.stopPropagation();
                      void quickUpdateLeadStage(lead.id, event.target.value as LeadStage);
                    }}
                  >
                    {stages.map((stage) => <option key={stage} value={stage}>{humanizeStage(stage)}</option>)}
                  </select>
                  <LeadQuickActions
                    lead={lead}
                    onAssistantPrompt={(prompt) => openLeadAssistant(lead, prompt)}
                  />
                </div>
              </article>
            ))}
          </div>
        </aside>

        <section className={styles.threadPanel}>
          {selected ? (
            <>
              <header className={styles.threadHeader}>
                <div className={styles.threadIdentity}>
                  <div className={styles.sectionLabel}>Lead Conversation</div>
                  <div className={styles.threadTitleRow}>
                    <h2 className={styles.threadTitle}>{selected.name}</h2>
                    <ScoreBadge value={selected.heat_score} variant={selected.heat_score} />
                  </div>
                  <div className={styles.meta}>{selected.email || selected.phone || 'No contact details'} | {humanizeStage(selected.stage).replace(/\b\w/g, (value) => value.toUpperCase())}</div>
                </div>
                <div className={styles.threadActions}>
                  <select className={styles.select} value={selected.stage} onChange={(event) => updateStage(event.target.value as LeadStage)}>
                    {stages.map((stage) => <option key={stage} value={stage}>{humanizeStage(stage)}</option>)}
                  </select>
                  <details className={styles.moreMenu}>
                    <summary className={styles.buttonSecondary}>More</summary>
                    <div className={styles.moreMenuPanel}>
                      <button type="button" className={styles.moreMenuAction} onClick={() => openLeadAssistant(selected)}>Open in Assistant</button>
                      <button type="button" className={styles.moreMenuAction} onClick={() => router.push(`/leads/${selected.id}`)}>Full Record</button>
                      <button type="button" className={styles.moreMenuAction} onClick={scheduleFollowUp}>Schedule Follow-Up</button>
                    </div>
                  </details>
                </div>
              </header>

              <div className={styles.threadSummaryCompact}>
                <div className={styles.focusCard}>
                  <div className={styles.focusHeader}>
                    <span className={styles.focusEyebrow}>Focus</span>
                    {selected.reply_needed ? <span className={styles.replyBadge}>Reply needed</span> : null}
                  </div>
                  <strong className={styles.focusTitle}>{selected.next_best_action || 'Stay close to the thread and keep qualifying this lead.'}</strong>
                  <p className={styles.summaryText}>{selected.ai_summary}</p>
                </div>
              </div>

              {proactiveRecommendations.length ? (
                <details className={styles.disclosure}>
                  <summary className={styles.disclosureSummary}>Ziza suggestions</summary>
                  <div className={styles.proactiveStack}>
                    {proactiveRecommendations.slice(0, 2).map((recommendation) => (
                      <article key={recommendation.id} className={styles.proactiveCard}>
                        <div className={styles.proactiveTop}>
                          <div className={styles.proactiveText}>
                            <span className={styles.proactiveEyebrow}>Ziza noticed</span>
                            <strong>{recommendation.title}</strong>
                            <p>{recommendation.reason}</p>
                          </div>
                          <ScoreBadge value={recommendation.priority} variant={recommendation.priority} />
                        </div>
                        {recommendation.source_signals?.length ? (
                          <div className={styles.proactiveMetaRow}>
                            {recommendation.source_signals.slice(0, 3).map((signal) => (
                              <span key={signal} className={styles.touchpoint}>{signal}</span>
                            ))}
                          </div>
                        ) : null}
                        <div className={styles.proactiveActions}>
                          {recommendation.action_path ? (
                            <button type="button" className={styles.buttonPrimary} onClick={() => router.push(recommendation.action_path || '/leads')}>
                              {recommendation.cta_label || 'Open'}
                            </button>
                          ) : null}
                          {recommendation.suggested_prompt ? (
                            <button type="button" className={styles.buttonSecondary} onClick={() => openLeadAssistant(selected, recommendation.suggested_prompt || undefined)}>
                              Ask AI
                            </button>
                          ) : null}
                          <button type="button" className={styles.buttonSecondary} onClick={() => updateRecommendationState(recommendation, 'snoozed')}>
                            Snooze
                          </button>
                          <button type="button" className={styles.buttonSecondary} onClick={() => updateRecommendationState(recommendation, 'not_relevant')}>
                            Dismiss
                          </button>
                        </div>
                      </article>
                    ))}
                  </div>
                </details>
              ) : null}

              <div className={styles.messageThread}>
                {selected.conversation_messages.map((message) => (
                  <article key={message.id} className={`${styles.messageBubble} ${message.direction === 'inbound' ? styles.messageInbound : message.direction === 'outbound' ? styles.messageOutbound : styles.messageInternal}`}>
                    <div className={styles.messageMeta}>
                      <span>{message.author_label} | {message.channel}</span>
                      <span>{new Date(message.created_at).toLocaleString()}</span>
                    </div>
                    {message.metadata && (message.metadata.delivery_status || message.metadata.status || message.metadata.provider) ? (
                      <div className={styles.messageStatusRow}>
                        {message.metadata.delivery_status ? <span className={styles.deliveryChip}>{humanizeStatus(String(message.metadata.delivery_status))}</span> : null}
                        {!message.metadata.delivery_status && message.metadata.status ? <span className={styles.deliveryChip}>{humanizeStatus(String(message.metadata.status))}</span> : null}
                        {message.metadata.provider ? <span className={styles.deliverySubtle}>{String(message.metadata.provider)}</span> : null}
                        {message.metadata.error_message ? <span className={styles.deliveryError}>{String(message.metadata.error_message)}</span> : null}
                      </div>
                    ) : null}
                    <div>{message.content}</div>
                  </article>
                ))}
              </div>

              {shouldShowReplySuggestions ? (
                <ReplySuggestions
                  suggestions={replySuggestions}
                  tone={replySuggestionTone}
                  strategy={replySuggestionStrategy}
                  loading={loadingReplySuggestions}
                  hidden={replySuggestionsHidden}
                  onToneChange={(value) => {
                    setReplySuggestionTone(value);
                    if (selected) {
                      void loadReplySuggestions(selected.id, value, replySuggestionStrategy);
                    }
                  }}
                  onStrategyChange={(value) => {
                    setReplySuggestionStrategy(value);
                    if (selected) {
                      void loadReplySuggestions(selected.id, replySuggestionTone, value);
                    }
                  }}
                  onRegenerate={() => selected ? void loadReplySuggestions(selected.id) : undefined}
                  onDismiss={() => setReplySuggestionsHidden(true)}
                  onShow={() => {
                    setReplySuggestionsHidden(false);
                    if (selected) {
                      void loadReplySuggestions(selected.id);
                    }
                  }}
                  onInsert={insertReplySuggestion}
                  onCopy={copyDraft}
                />
              ) : null}

              <div className={styles.composerCard}>
                <div className={styles.inlineRow}>
                  <select className={styles.select} value={interactionDirection} onChange={(event) => setInteractionDirection(event.target.value as InteractionDirection)}>
                    <option value="outbound">Outbound</option>
                    <option value="inbound">Inbound</option>
                    <option value="internal">Internal note</option>
                  </select>
                  <select className={styles.select} value={interactionChannel} onChange={(event) => setInteractionChannel(event.target.value as InteractionChannel)}>
                    <option value="text">Text</option>
                    <option value="email">Email</option>
                    <option value="call">Call</option>
                    <option value="note">Note</option>
                  </select>
                </div>
                <textarea className={styles.textarea} placeholder="Log the latest conversation, inbound text, call recap, or outbound response..." value={conversationDraft} onChange={(event) => setConversationDraft(event.target.value)} />
                <div className={styles.inlineRow}>
                  <button type="button" className={styles.buttonPrimary} onClick={addConversationMessage} disabled={working || !conversationDraft.trim()}>
                    {working ? 'Saving...' : interactionDirection === 'inbound' ? 'Log Inbound Message' : interactionDirection === 'outbound' ? 'Log Outbound Message' : 'Save CRM Note'}
                  </button>
                  <button type="button" className={styles.buttonSecondary} onClick={scheduleFollowUp}>Schedule Follow-Up</button>
                </div>
              </div>
            </>
          ) : (
            <div className={styles.emptyState}>Select a lead to review the conversation thread, qualification status, and AI follow-up recommendations.</div>
          )}
        </section>

        <aside className={styles.intelligenceRail}>
          {selected ? (
            <>
              <details className={styles.card} open>
                <summary className={styles.disclosureSummary}>
                  <div className={styles.panelHeader}>
                    <div>
                      <div className={styles.sectionLabel}>Ziza Context</div>
                      <strong>Intelligence Snapshot</strong>
                    </div>
                    <span className={styles.panelMeta}>{selected.score_details.value}/12 score</span>
                  </div>
                </summary>
                <div className={styles.metricList}>
                  <div className={styles.metric}>
                    <span>Budget</span>
                    <strong className={!selected.qualification_summary.budget ? styles.metricValueUnknown : ''}>
                      {selected.qualification_summary.budget ? `$${selected.qualification_summary.budget.toLocaleString()}` : 'Awaiting discovery'}
                    </strong>
                  </div>
                  <div className={styles.metric}>
                    <span>Timeline</span>
                    <strong className={!selected.qualification_summary.timeline ? styles.metricValueUnknown : ''}>
                      {selected.qualification_summary.timeline || 'Awaiting discovery'}
                    </strong>
                  </div>
                  <div className={styles.metric}>
                    <span>Financing</span>
                    <strong className={!selected.qualification_summary.financing_status ? styles.metricValueUnknown : ''}>
                      {selected.qualification_summary.financing_status || 'Awaiting discovery'}
                    </strong>
                  </div>
                  <div className={styles.metric}>
                    <span>Motivation</span>
                    <strong className={selected.qualification_summary.motivation === 'Needs discovery' || !selected.qualification_summary.motivation ? styles.metricValueUnknown : ''}>
                      {selected.qualification_summary.motivation || 'Awaiting discovery'}
                    </strong>
                  </div>
                </div>
                <div className={styles.tagRow}>
                  {selected.tags.map((tag) => <span key={tag} className={styles.tag}>{tag}</span>)}
                </div>
                <div className={styles.metricList}>
                  <div className={styles.metric}><span>Current Step</span><strong>{selected.follow_up_sequence.current_step}</strong></div>
                  <div className={styles.metric}><span>Scheduled For</span><strong>{selected.follow_up_sequence.scheduled_for ? new Date(selected.follow_up_sequence.scheduled_for).toLocaleString() : 'Not scheduled'}</strong></div>
                  <div className={styles.metric}><span>Execution</span><strong>{selected.follow_up_sequence.execution_status || 'pending'}</strong></div>
                  <div className={styles.metric}><span>Last Touchpoint</span><strong>{selected.follow_up_sequence.last_executed_at ? new Date(selected.follow_up_sequence.last_executed_at).toLocaleString() : 'Not executed yet'}</strong></div>
                  <div className={styles.metric}><span>Appointment Intent</span><strong>{selected.appointment_intent.ready ? `${capitalize(selected.appointment_intent.confidence)} confidence` : 'Not ready yet'}</strong></div>
                  <div className={styles.metric}><span>Mode</span><strong>{humanizeAutomationMode(selected.follow_up_sequence.mode || 'review_before_send')}</strong></div>
                </div>
                <div className={styles.touchpoints}>
                  {selected.follow_up_sequence.touchpoints.map((step) => <span key={step} className={styles.touchpoint}>{step}</span>)}
                </div>
                <div className={styles.inlineRow}>
                  <span className={styles.panelMeta}>{selected.follow_up_sequence.template || 'Smart lead conversion'}</span>
                  <span className={styles.panelMeta}>{selected.follow_up_sequence.pause_on_reply ? 'Pauses on reply' : 'Keeps running after reply'}</span>
                </div>
                {(selected.follow_up_sequence.review_required || selected.follow_up_sequence.pause_reason || selected.follow_up_sequence.blocked_reason) ? (
                  <div className={styles.callout}>
                    {selected.follow_up_sequence.review_required ? `Review required: ${selected.follow_up_sequence.review_reason || 'A human should review the next touchpoint.'}` : null}
                    {selected.follow_up_sequence.pause_reason ? ` Paused: ${humanizeStatus(selected.follow_up_sequence.pause_reason)}.` : null}
                    {selected.follow_up_sequence.blocked_reason ? ` Blocked: ${humanizeStatus(selected.follow_up_sequence.blocked_reason)}.` : null}
                  </div>
                ) : null}
                <div className={styles.rowActions}>
                  <button
                    type="button"
                    className={styles.buttonSecondary}
                    onClick={() =>
                      updateAutomationState(
                        selected.follow_up_sequence.status === 'paused'
                          ? { enabled: true, pause_reason: null }
                          : { enabled: false, pause_reason: 'Paused by agent' },
                      )
                    }
                  >
                    {selected.follow_up_sequence.status === 'paused' ? 'Resume Automation' : 'Pause Automation'}
                  </button>
                  <button type="button" className={styles.buttonSecondary} onClick={() => updateAutomationState({ force_manual: true, require_review: true })}>
                    Manual Takeover
                  </button>
                </div>
                {selected.appointment_intent.suggested_message ? <div className={styles.callout}>{selected.appointment_intent.suggested_message}</div> : null}
              </details>

              {reviewDrafts.length ? (
                <details className={styles.card}>
                  <summary className={styles.disclosureSummary}>
                    <div className={styles.panelHeader}>
                      <div>
                        <div className={styles.sectionLabel}>Needs Review</div>
                        <strong>Approval queue</strong>
                      </div>
                      <span className={styles.panelMeta}>{reviewDrafts.length} waiting</span>
                    </div>
                  </summary>
                  <div className={styles.draftList}>
                    {reviewDrafts.slice(0, 2).map((draft) => (
                      <article key={draft.id} className={styles.draftCard}>
                        <div className={styles.messageMeta}>
                          <span>{draft.channel || 'email'} | {draft.template || 'follow_up'}</span>
                          <span>{String(draft.metadata?.safety_decision || 'review_required')}</span>
                        </div>
                        <div className={styles.draftBody}>{draft.body}</div>
                        <div className={styles.rowActions}>
                          <button type="button" className={styles.buttonPrimary} onClick={() => resolveLeadReviewDraft(draft.id, 'approve_send')}>Approve + Send</button>
                          <button type="button" className={styles.buttonSecondary} onClick={() => resolveLeadReviewDraft(draft.id, 'discard')}>Discard</button>
                        </div>
                      </article>
                    ))}
                  </div>
                </details>
              ) : null}

              <details className={styles.card}>
                <summary className={styles.disclosureSummary}>
                  <div className={styles.panelHeader}>
                    <div>
                      <div className={styles.sectionLabel}>Drafting</div>
                      <strong>Email + text drafts</strong>
                    </div>
                    <span className={styles.panelMeta}>{latestDrafts.length ? `${latestDrafts.length} recent` : smsStatus?.selected_provider || 'local'}</span>
                  </div>
                </summary>
                <div className={styles.inlineRow}>
                  <select className={styles.select} value={draftChannel} onChange={(event) => setDraftChannel(event.target.value as DraftChannel)}>
                    <option value="email">Email</option>
                    <option value="text">Text</option>
                  </select>
                  <select className={styles.select} value={draftTone} onChange={(event) => setDraftTone(event.target.value as DraftTone)}>
                    <option value="professional">Professional</option>
                    <option value="friendly">Friendly</option>
                    <option value="urgent">Urgent</option>
                    <option value="luxury">Luxury client</option>
                  </select>
                </div>
                <select className={styles.select} value={draftKind} onChange={(event) => setDraftKind(event.target.value as DraftKind)}>
                  {draftKinds.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
                </select>
                <button type="button" className={styles.buttonPrimary} onClick={generateSmartDraft} disabled={working}>
                  {working ? 'Generating...' : 'Generate Draft'}
                </button>

                <div className={styles.draftList}>
                  {latestDrafts.length ? (
                    latestDrafts.map((draft) => (
                      <article key={draft.id} className={styles.draftCard}>
                        <div className={styles.messageMeta}>
                          <span>{draft.channel || 'email'} | {draft.template || 'follow_up'}</span>
                          <span>{draft.status || 'draft'}</span>
                        </div>
                        {draft.subject ? <strong>{draft.subject}</strong> : null}
                        <div className={styles.draftBody}>{draft.body}</div>
                        <div className={styles.rowActions}>
                          <button type="button" className={styles.buttonSecondary} onClick={() => copyDraft(draft.body)}>Copy</button>
                          <button type="button" className={styles.buttonSecondary} onClick={() => updateDraft(draft.id, { status: 'approved' })}>Approve</button>
                          {draft.channel !== 'text' ? <button type="button" className={styles.buttonSecondary} onClick={() => openDraftInMail(draft)}>Open in Mail</button> : null}
                          {draft.channel === 'text' ? <button type="button" className={styles.buttonSecondary} onClick={() => sendTextDraft(draft)}>Send SMS Hook</button> : null}
                          <button type="button" className={styles.buttonSecondary} onClick={() => updateDraft(draft.id, { status: 'sent' })}>Log Sent</button>
                        </div>
                      </article>
                    ))
                  ) : (
                    <div className={styles.emptyState}>Generate a first response, nurture text, appointment message, or listing intro draft from the lead context.</div>
                  )}
                </div>
              </details>

              <details className={styles.card}>
                <summary className={styles.disclosureSummary}>
                  <div className={styles.panelHeader}>
                    <div>
                      <div className={styles.sectionLabel}>Next Best Actions</div>
                      <strong>What the agent should do next</strong>
                    </div>
                  </div>
                </summary>
                <div className={styles.actionList}>
                  {selected.next_best_actions.map((action) => (
                    <article key={`${action.kind}-${action.title}`} className={styles.actionCard}>
                      <div className={styles.actionTop}>
                        <strong>{action.title}</strong>
                        <span className={styles.priorityChip}>{action.priority}</span>
                      </div>
                      <p>{action.reason}</p>
                      <div className={styles.rowActions}>
                        <button type="button" className={styles.buttonSecondary} onClick={() => createTaskFromAction(action.title, action.reason, action.priority === 'high' ? 'high' : 'medium')}>Create Task</button>
                        {(action.kind === 'reply' || action.kind === 'nurture') ? (
                          <button type="button" className={styles.buttonSecondary} onClick={() => {
                            setDraftKind(action.kind === 'reply' ? 'follow_up' : 'nurture');
                            setDraftChannel('text');
                            void generateSmartDraft();
                          }}>
                            Draft Response
                          </button>
                        ) : null}
                        {action.kind === 'appointment' ? <button type="button" className={styles.buttonSecondary} onClick={scheduleFollowUp}>Schedule</button> : null}
                        {action.kind === 'finance' ? <button type="button" className={styles.buttonSecondary} onClick={() => openLeadAssistant(selected, `Draft a financing overview and qualification follow-up for ${selected.name}.`)}>Ask AI</button> : null}
                      </div>
                    </article>
                  ))}
                </div>
              </details>

              <details className={styles.card}>
                <summary className={styles.disclosureSummary}>
                  <div className={styles.panelHeader}>
                    <div>
                      <div className={styles.sectionLabel}>Advanced</div>
                      <strong>Sequence templates</strong>
                    </div>
                  </div>
                </summary>
                <div className={styles.draftList}>
                  {sequenceTemplates.map((template) => {
                    const draft = templateDrafts[template.id] || template;
                    return (
                      <article key={template.id} className={styles.draftCard}>
                        <input
                          className={styles.input}
                          value={draft.name}
                          onChange={(event) => setTemplateDrafts((current) => ({ ...current, [template.id]: { ...draft, name: event.target.value } }))}
                        />
                        <textarea
                          className={styles.textareaCompact}
                          value={draft.description || ''}
                          onChange={(event) => setTemplateDrafts((current) => ({ ...current, [template.id]: { ...draft, description: event.target.value } }))}
                        />
                        <div className={styles.inlineRow}>
                          <select
                            className={styles.select}
                            value={draft.default_channel}
                            onChange={(event) => setTemplateDrafts((current) => ({ ...current, [template.id]: { ...draft, default_channel: event.target.value as 'email' | 'text' } }))}
                          >
                            <option value="email">Email</option>
                            <option value="text">Text</option>
                          </select>
                          <select
                            className={styles.select}
                            value={draft.default_tone}
                            onChange={(event) => setTemplateDrafts((current) => ({ ...current, [template.id]: { ...draft, default_tone: event.target.value as 'professional' | 'friendly' | 'urgent' | 'luxury' } }))}
                          >
                            <option value="professional">Professional</option>
                            <option value="friendly">Friendly</option>
                            <option value="urgent">Urgent</option>
                            <option value="luxury">Luxury</option>
                          </select>
                        </div>
                        <div className={styles.metricList}>
                          {draft.stages.map((stage, index) => (
                            <div key={`${template.id}-${index}`} className={styles.inlineRow}>
                              <input
                                className={styles.input}
                                value={stage.label}
                                onChange={(event) => setTemplateDrafts((current) => ({
                                  ...current,
                                  [template.id]: {
                                    ...draft,
                                    stages: draft.stages.map((item, itemIndex) => itemIndex === index ? { ...item, label: event.target.value } : item),
                                  },
                                }))}
                              />
                              <input
                                className={styles.input}
                                value={stage.delay_hours}
                                onChange={(event) => setTemplateDrafts((current) => ({
                                  ...current,
                                  [template.id]: {
                                    ...draft,
                                    stages: draft.stages.map((item, itemIndex) => itemIndex === index ? { ...item, delay_hours: Number(event.target.value || 0) } : item),
                                  },
                                }))}
                              />
                            </div>
                          ))}
                        </div>
                        <button type="button" className={styles.buttonSecondary} onClick={() => saveTemplate(template.id)} disabled={working}>Save Template</button>
                      </article>
                    );
                  })}
                </div>
              </details>
            </>
          ) : null}
        </aside>
      </section>
    </main>
  );
}

function heatRank(score: LeadSummary['heat_score']) {
  return { hot: 0, warm: 1, cold: 2 }[score];
}

function capitalize(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function humanizeStage(stage: LeadStage) {
  return stage.replace(/_/g, ' ');
}

function humanizeDraftKind(value: DraftKind) {
  return draftKinds.find((item) => item.value === value)?.label || value.replace(/_/g, ' ');
}

function isRecentLead(createdAt: string) {
  const created = new Date(createdAt).getTime();
  const cutoff = Date.now() - 72 * 60 * 60 * 1000;
  return created >= cutoff;
}

function humanizeStatus(value: string) {
  return value.replace(/_/g, ' ');
}

function humanizeAutomationMode(value: string) {
  return value.replace(/_/g, ' ');
}

function getDirectoryLetter(name: string) {
  const trimmed = name.trim();
  const first = trimmed.charAt(0).toUpperCase();
  return /^[A-Z]$/.test(first) ? first : '#';
}
