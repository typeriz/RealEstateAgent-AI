'use client';

import { useEffect, useMemo, useState } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';

import ReplySuggestions from '@/components/leads/ReplySuggestions';
import ScoreBadge from '@/components/ui/ScoreBadge';
import ToastStack from '@/components/ui/ToastStack';
import VirtualList from '@/components/ui/VirtualList';
import { persistPendingAssistantContext } from '@/lib/assistantContext';
import { useToastStack } from '@/hooks/useToastStack';
import { dispatchAssistantWorkflow, persistAssistantWorkflow } from '@/lib/assistantWorkflow';
import { LEAD_STAGE_OPTIONS, formatLeadStage } from '@/lib/leadStages';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { buildQueryRoute, parsePositiveInteger } from '@/lib/queryState';
import type { GeneratedMessage, LeadAutomationRunSummary, LeadDetail, LeadIntakeSource, LeadSequenceTemplate, LeadStage, LeadSummary, Recommendation, ReplySuggestion, ReplySuggestionStrategy, ReplySuggestionTone, SmsProviderStatus } from '@/types/dashboard';

import styles from './page.module.css';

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
type LeadQueueFilter = 'all' | 'reply_needed' | 'hot' | 'appointments' | 'new';
type SortMode = 'newest' | 'oldest' | 'heat' | 'a_z';
type DraftChannel = 'email' | 'text';
type DraftTone = 'professional' | 'friendly' | 'urgent' | 'luxury';
type DraftKind = (typeof draftKinds)[number]['value'];
type InteractionDirection = 'inbound' | 'outbound' | 'internal';
type InteractionChannel = 'email' | 'text' | 'call' | 'note';
type ThreadWorkspaceMode = 'conversation' | 'draft' | 'log';

const leadQueueFilterValues: LeadQueueFilter[] = ['all', 'reply_needed', 'hot', 'appointments', 'new'];
const heatFilterValues: HeatFilter[] = ['all', 'hot', 'warm', 'cold'];
const sortModeValues: SortMode[] = ['newest', 'oldest', 'heat', 'a_z'];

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

const sampleLeadForm = {
  name: 'Jordan Lee',
  phone: '510-555-0199',
  email: 'jordan.lee@example.com',
  budget: '1450000',
  preferences: '3 bed, home office, yard',
  notes: 'Created from onboarding to explore the lead inbox and drafting flow.',
  source: 'manual',
  lead_message: 'Hi, I am relocating this summer and want to tour move-in ready homes in Fremont.',
};

function parseLeadQueueFilter(value: string | null): LeadQueueFilter {
  return leadQueueFilterValues.includes(value as LeadQueueFilter) ? (value as LeadQueueFilter) : 'all';
}

function parseLeadStageFilter(value: string | null): LeadStage | 'all' {
  if (!value || value === 'all') return 'all';
  return LEAD_STAGE_OPTIONS.includes(value as LeadStage) ? (value as LeadStage) : 'all';
}

function parseHeatFilter(value: string | null): HeatFilter {
  return heatFilterValues.includes(value as HeatFilter) ? (value as HeatFilter) : 'all';
}

function parseSortMode(value: string | null): SortMode {
  return sortModeValues.includes(value as SortMode) ? (value as SortMode) : 'newest';
}

function parseDirectoryLetter(value: string | null) {
  if (!value) return 'all';
  const normalized = value.trim().toUpperCase();
  if (normalized === 'ALL') return 'all';
  return /^[A-Z]$/.test(normalized) ? normalized : 'all';
}

export default function LeadsPage() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const queryState = useMemo(() => ({
    queueFilter: parseLeadQueueFilter(searchParams.get('queue')),
    filter: parseLeadStageFilter(searchParams.get('stage')),
    heatFilter: parseHeatFilter(searchParams.get('heat')),
    sortMode: parseSortMode(searchParams.get('sort')),
    directoryLetter: parseDirectoryLetter(searchParams.get('directory')),
    search: searchParams.get('search') ?? '',
    selectedLeadId: parsePositiveInteger(searchParams.get('lead')),
  }), [searchParams]);
  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [selected, setSelected] = useState<LeadDetail | null>(null);
  const [selectedLeadIds, setSelectedLeadIds] = useState<number[]>([]);
  const [queueFilter, setQueueFilter] = useState<LeadQueueFilter>(queryState.queueFilter);
  const [filter, setFilter] = useState<LeadStage | 'all'>(queryState.filter);
  const [heatFilter, setHeatFilter] = useState<HeatFilter>(queryState.heatFilter);
  const [sortMode, setSortMode] = useState<SortMode>(queryState.sortMode);
  const [directoryLetter, setDirectoryLetter] = useState<string>(queryState.directoryLetter);
  const [search, setSearch] = useState(queryState.search);
  const [showNewLeadForm, setShowNewLeadForm] = useState(false);
  const [showMoreFilters, setShowMoreFilters] = useState(false);
  const [threadWorkspaceMode, setThreadWorkspaceMode] = useState<ThreadWorkspaceMode>('conversation');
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

  function syncSelectedLead(detail: LeadDetail, proactive: Recommendation[]) {
    setSelected(detail);
    setProactiveRecommendations(proactive);
    const needsReplyContext = detail.reply_needed || !detail.latest_reply;
    setReplySuggestionsHidden(!needsReplyContext);
    setThreadWorkspaceMode('conversation');
    if (needsReplyContext) {
      void loadReplySuggestions(detail.id, replySuggestionTone, replySuggestionStrategy);
    } else {
      setReplySuggestions([]);
    }
  }

  async function loadLeads(preferredLeadId?: number) {
    const data = await fetchJson<LeadSummary[]>('/leads');
    setLeads(data);
    const nextId = preferredLeadId ?? selected?.id ?? data[0]?.id;
    if (nextId) {
      const [detail, proactive] = await Promise.all([
        fetchJson<LeadDetail>(`/leads/${nextId}`),
        fetchJson<Recommendation[]>(`/proactive/recommendations?surface=leads&entity_type=lead&entity_id=${nextId}&limit=4`),
      ]);
      syncSelectedLead(detail, proactive);
    } else {
      setSelected(null);
      setProactiveRecommendations([]);
      setReplySuggestions([]);
    }
  }

  useEffect(() => {
    loadLeads(queryState.selectedLeadId ?? undefined).catch((error: Error) => notifyError(error.message));
  }, [queryState.selectedLeadId]);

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

  useEffect(() => {
    setQueueFilter((current) => current === queryState.queueFilter ? current : queryState.queueFilter);
    setFilter((current) => current === queryState.filter ? current : queryState.filter);
    setHeatFilter((current) => current === queryState.heatFilter ? current : queryState.heatFilter);
    setSortMode((current) => current === queryState.sortMode ? current : queryState.sortMode);
    setDirectoryLetter((current) => current === queryState.directoryLetter ? current : queryState.directoryLetter);
    setSearch((current) => current === queryState.search ? current : queryState.search);
  }, [queryState.directoryLetter, queryState.filter, queryState.heatFilter, queryState.queueFilter, queryState.search, queryState.sortMode]);

  useEffect(() => {
    if (!queryState.selectedLeadId || !leads.length || queryState.selectedLeadId === selected?.id) {
      return;
    }
    if (!leads.some((lead) => lead.id === queryState.selectedLeadId)) {
      return;
    }
    openLead(queryState.selectedLeadId).catch((error: Error) => notifyError(error.message));
  }, [leads, queryState.selectedLeadId, selected?.id]);

  useEffect(() => {
    const nextRoute = buildQueryRoute(pathname, searchParams, {
      queue: queueFilter !== 'all' ? queueFilter : null,
      stage: filter !== 'all' ? filter : null,
      heat: heatFilter !== 'all' ? heatFilter : null,
      sort: sortMode !== 'newest' ? sortMode : null,
      directory: directoryLetter !== 'all' ? directoryLetter : null,
      search: search.trim() || null,
      lead: selected?.id ? String(selected.id) : null,
    });
    const currentQuery = searchParams.toString();
    const currentRoute = currentQuery ? `${pathname}?${currentQuery}` : pathname;
    if (nextRoute !== currentRoute) {
      router.replace(nextRoute, { scroll: false });
    }
  }, [directoryLetter, filter, heatFilter, pathname, queueFilter, router, search, searchParams, selected?.id, sortMode]);

  const visible = useMemo(() => {
    return [...leads]
      .filter((lead) => {
        const matchesQueue =
          queueFilter === 'all'
            ? true
            : queueFilter === 'reply_needed'
              ? lead.reply_needed
              : queueFilter === 'hot'
                ? lead.heat_score === 'hot'
                : queueFilter === 'appointments'
                  ? lead.tags.includes('Appointment ready')
                  : lead.stage === 'new' || isRecentLead(lead.created_at);
        const matchesFilter = filter === 'all' || lead.stage === filter;
        const matchesHeat = heatFilter === 'all' || lead.heat_score === heatFilter;
        const matchesDirectory = directoryLetter === 'all' || getDirectoryLetter(lead.name) === directoryLetter;
        const needle = search.trim().toLowerCase();
        const haystack = `${lead.name} ${lead.email ?? ''} ${lead.phone ?? ''} ${lead.property_address ?? ''} ${lead.source} ${lead.notes ?? ''} ${lead.next_best_action ?? ''} ${lead.ai_summary ?? ''} ${lead.tags.join(' ')}`.toLowerCase();
        return matchesQueue && matchesFilter && matchesHeat && matchesDirectory && (!needle || haystack.includes(needle));
      })
      .sort((a, b) => {
        if (sortMode === 'a_z') return a.name.localeCompare(b.name);
        if (sortMode === 'heat') return heatRank(a.heat_score) - heatRank(b.heat_score);
        const left = new Date(a.created_at).getTime();
        const right = new Date(b.created_at).getTime();
        return sortMode === 'oldest' ? left - right : right - left;
      });
  }, [directoryLetter, filter, heatFilter, leads, queueFilter, search, sortMode]);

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

  const queueItems = useMemo(() => ([
    { id: 'all' as const, label: 'All', count: stats.total },
    { id: 'reply_needed' as const, label: 'Reply Needed', count: stats.replyNeeded },
    { id: 'hot' as const, label: 'Hot', count: stats.hotLeads },
    { id: 'appointments' as const, label: 'Appointments Ready', count: stats.appointmentsReady },
    { id: 'new' as const, label: 'New', count: stats.newLeads },
  ]), [stats]);

  async function openLead(id: number) {
    const [detail, proactive] = await Promise.all([
      fetchJson<LeadDetail>(`/leads/${id}`),
      fetchJson<Recommendation[]>(`/proactive/recommendations?surface=leads&entity_type=lead&entity_id=${id}&limit=4`),
    ]);
    syncSelectedLead(detail, proactive);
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
      setReplySuggestions(Array.isArray(suggestions) ? suggestions : []);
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

  async function createLead(nextLeadForm = leadForm, options?: { successMessage?: string }) {
    if (!nextLeadForm.name.trim()) {
      notifyError('Lead name is required.');
      return;
    }
    setCreatingLead(true);
    try {
      const source = nextLeadForm.source.trim() || intakeSources[0]?.id || 'manual';
      const created = await sendJson<LeadDetail>('/leads/intake', {
        source,
        sequence_template_id: selectedTemplateId || null,
        payload: {
          name: nextLeadForm.name.trim(),
          phone: nextLeadForm.phone.trim() || null,
          email: nextLeadForm.email.trim() || null,
          budget: nextLeadForm.budget ? Number(nextLeadForm.budget) : null,
          preferences: nextLeadForm.preferences,
          notes: nextLeadForm.notes.trim() || null,
          source,
          message: nextLeadForm.lead_message.trim() || `New inbound inquiry from ${nextLeadForm.name.trim()}.`,
          lead_message: nextLeadForm.lead_message.trim() || `New inbound inquiry from ${nextLeadForm.name.trim()}.`,
          property_address: '',
        },
      });
      setLeadForm(emptyLeadForm);
      setShowNewLeadForm(false);
      setQueueFilter('all');
      notifySuccess(options?.successMessage || `Lead added: ${created.name}`);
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

  function startLeadEmail() {
    if (!selected) return;
    persistAssistantWorkflow({
      type: 'mail.compose',
      to_email: selected.email || '',
      subject: `Follow-up with ${selected.name}`,
      body: conversationDraft.trim() || `Hi ${selected.name},\n\nI wanted to follow up with a quick update and next step.\n`,
    });
    router.push('/mail');
  }

  function startLeadText() {
    if (!selected) return;
    dispatchAssistantWorkflow(
      {
      type: 'lead.message',
      lead_id: selected.id,
      lead_name: selected.name,
      lead_email: selected.email,
      lead_phone: selected.phone,
      lead_context: selected.next_best_action || selected.property_address || 'Lead follow-up and next-step review.',
      channel: 'sms',
        body: conversationDraft.trim() || `Hi ${selected.name},\n\nI wanted to follow up with a quick update and next step.\n`,
      },
      { persist: true },
    );
    router.push('/command-center');
  }

  function openLeadStudio() {
    if (!selected) {
      persistAssistantWorkflow({
        type: 'lead.message',
        channel: 'email',
        preferred_queue: stats.replyNeeded ? 'reply_needed' : stats.hotLeads ? 'hot' : 'all',
      });
      router.push('/leads/studio');
      return;
    }
    const suggestedSubject = selected.reply_needed
      ? `Reply to ${selected.name}`
      : selected.stage === 'new'
        ? `Introduction for ${selected.name}`
        : `Follow-up with ${selected.name}`;
    persistAssistantWorkflow({
      type: 'lead.message',
      lead_id: selected.id,
      lead_name: selected.name,
      lead_email: selected.email,
      lead_phone: selected.phone,
      lead_context: selected.next_best_action || selected.property_address || 'Lead follow-up and next-step review.',
      channel: 'email',
      subject: suggestedSubject,
      body: conversationDraft.trim() || `Hi ${selected.name},\n\nI wanted to follow up with a quick update and next step.\n`,
      preferred_queue: selected.reply_needed ? 'reply_needed' : selected.heat_score === 'hot' ? 'hot' : 'all',
    });
    router.push('/leads/studio');
  }

  function createSampleLead() {
    void createLead(
      {
        ...sampleLeadForm,
        source: intakeSources[0]?.id || sampleLeadForm.source,
      },
      { successMessage: 'Sample lead created. You can explore the inbox and draft flow now.' },
    );
  }

  function startCsvImportGuide() {
    const prompt = 'Help me import a CSV of leads. Show the required columns, then walk me through the safest first import.';
    persistPendingAssistantContext({ prompt, context: { route: '/leads' } });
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
      setThreadWorkspaceMode('conversation');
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
      setThreadWorkspaceMode('draft');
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
    setThreadWorkspaceMode('draft');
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
      lead_name: selected.name,
      lead_email: selected.email,
      lead_phone: selected.phone,
      lead_context: selected.next_best_action || selected.appointment_intent.suggested_message || 'Lead follow-up',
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

  function toggleLeadSelection(leadId: number) {
    setSelectedLeadIds((current) => current.includes(leadId) ? current.filter((id) => id !== leadId) : [...current, leadId]);
  }

  const shouldShowReplySuggestions = !!selected && (selected.reply_needed || threadWorkspaceMode === 'draft' || !!replySuggestions.length);
  const reviewDrafts = selected?.followup_drafts.filter((draft) => String(draft.metadata?.approval_state || '') === 'review_required') ?? [];
  const latestDrafts = selected?.followup_drafts.slice().reverse().slice(0, 3) ?? [];
  const topRecommendation = proactiveRecommendations[0] ?? null;
  const secondaryRecommendations = proactiveRecommendations.slice(1);
  const queueFilterLabel = queueItems.find((item) => item.id === queueFilter)?.label || 'All';
  const hasSecondaryFilters = filter !== 'all' || heatFilter !== 'all' || sortMode !== 'newest' || directoryLetter !== 'all';
  const hasQueueFiltersApplied = queueFilter !== 'all' || hasSecondaryFilters || search.trim().length > 0;
  const secondaryFilterSummary = [
    filter !== 'all' ? `Stage: ${humanizeStage(filter)}` : null,
    heatFilter !== 'all' ? `Heat: ${capitalize(heatFilter)}` : null,
    sortMode !== 'newest' ? `Sort: ${sortMode.replace(/_/g, ' ')}` : null,
    directoryLetter !== 'all' ? `Directory: ${directoryLetter}` : null,
  ].filter(Boolean).join(' • ') || 'Stage: all • Heat: all • Sort: newest';
  const queueEmptyMessage =
    queueFilter === 'reply_needed'
      ? 'No leads are waiting on a reply right now.'
      : queueFilter === 'hot'
        ? 'No hot leads match the current filters.'
        : queueFilter === 'appointments'
          ? 'No appointment-ready leads are in view.'
          : queueFilter === 'new'
            ? 'No new leads match the current filters.'
            : 'No leads match the current search or filter stack.';
  const replyComposerLabel =
    threadWorkspaceMode === 'draft'
      ? 'Draft next touch'
      : threadWorkspaceMode === 'log'
        ? 'Log conversation update'
        : 'Log or draft next touch';
  const composerPlaceholder =
    threadWorkspaceMode === 'draft'
      ? 'Write the next email or text draft here, or use the smart draft controls below...'
      : threadWorkspaceMode === 'log'
        ? 'Log the latest conversation, call recap, or CRM note...'
        : 'Capture the next reply, note, or call recap without leaving the thread...';
  const composerPrimaryActionLabel =
    threadWorkspaceMode === 'draft'
      ? draftChannel === 'email'
        ? 'Open Email Draft'
        : 'Open SMS Workflow'
      : working
        ? 'Saving...'
        : interactionDirection === 'inbound'
          ? 'Log Inbound Message'
          : interactionDirection === 'outbound'
            ? 'Log Outbound Message'
            : 'Save CRM Note';
  const activeTemplateDraft = templateDrafts[selectedTemplateId] || sequenceTemplates.find((template) => template.id === selectedTemplateId) || null;
  const hasNoLeads = leads.length === 0;

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <header className={styles.workspaceBar}>
        <div className={styles.workspaceTitleBlock}>
          <div className={styles.eyebrow}>Lead Workspace</div>
          <h1 className={styles.workspaceTitle}>Lead inbox</h1>
          <p className={styles.workspaceSubtitle}>Review active conversations, qualify faster, and keep the next touch moving without leaving the page.</p>
          <div className={styles.workspaceStats}>
            <span className={styles.workspaceStat}>Reply needed: {stats.replyNeeded}</span>
            <span className={styles.workspaceStat}>Hot: {stats.hotLeads}</span>
            <span className={styles.workspaceStat}>Appointments ready: {stats.appointmentsReady}</span>
          </div>
        </div>
        <div className={styles.workspaceActions}>
          <label className={styles.searchField}>
            <span className={styles.visuallyHidden}>Search leads</span>
            <input
              className={styles.input}
              name="lead-search"
              autoComplete="off"
              placeholder="Search name, source, property, notes, tags…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
          <div className={styles.headerButtons}>
            <button type="button" className={styles.buttonPrimary} onClick={() => setShowNewLeadForm((current) => !current)}>
              {showNewLeadForm ? 'Close New Lead' : hasNoLeads ? 'Add First Lead' : 'New Lead'}
            </button>
            <button type="button" className={styles.buttonSecondary} onClick={runAutomation} disabled={working}>
              {working ? 'Running Automation...' : 'Run Automation'}
            </button>
          </div>
        </div>
      </header>

      {showNewLeadForm ? (
        <section className={styles.newLeadPanel}>
          <div className={styles.panelHeader}>
            <div>
              <div className={styles.sectionLabel}>New Lead</div>
              <strong>Add a new inquiry without leaving the queue</strong>
            </div>
            <button type="button" className={styles.buttonSecondary} onClick={() => setShowNewLeadForm(false)}>
              Close
            </button>
          </div>
          <div className={styles.formGrid}>
            <input aria-label="Lead name" name="name" className={styles.input} placeholder="Lead name" value={leadForm.name} onChange={(event) => setLeadForm((current) => ({ ...current, name: event.target.value }))} />
            <input aria-label="Email" name="email" type="email" autoComplete="email" spellCheck={false} className={styles.input} placeholder="Email" value={leadForm.email} onChange={(event) => setLeadForm((current) => ({ ...current, email: event.target.value }))} />
            <input aria-label="Phone" name="phone" type="tel" autoComplete="tel" className={styles.input} placeholder="Phone" value={leadForm.phone} onChange={(event) => setLeadForm((current) => ({ ...current, phone: event.target.value }))} />
            <input aria-label="Budget" name="budget" type="number" inputMode="numeric" className={styles.input} placeholder="Budget" value={leadForm.budget} onChange={(event) => setLeadForm((current) => ({ ...current, budget: event.target.value }))} />
            <select aria-label="Lead source" name="source" className={styles.select} value={leadForm.source} onChange={(event) => setLeadForm((current) => ({ ...current, source: event.target.value }))}>
              {(intakeSources.length ? intakeSources : [{ id: 'manual', label: 'Manual entry', description: '' }]).map((source) => (
                <option key={source.id} value={source.id}>{source.label}</option>
              ))}
            </select>
            <input aria-label="Preferences" name="preferences" className={styles.input} placeholder="Preferences, comma separated" value={leadForm.preferences} onChange={(event) => setLeadForm((current) => ({ ...current, preferences: event.target.value }))} />
          </div>
          <div className={styles.inlineRow}>
            <select aria-label="Sequence template" name="sequence_template_id" className={styles.select} value={selectedTemplateId} onChange={(event) => setSelectedTemplateId(event.target.value)}>
              {sequenceTemplates.map((template) => <option key={template.id} value={template.id}>{template.name}</option>)}
            </select>
          </div>
          <textarea aria-label="Inbound message or inquiry" name="lead_message" className={styles.textareaCompact} placeholder="Inbound message or inquiry" value={leadForm.lead_message} onChange={(event) => setLeadForm((current) => ({ ...current, lead_message: event.target.value }))} />
          <textarea aria-label="Notes" name="notes" className={styles.textareaCompact} placeholder="Notes" value={leadForm.notes} onChange={(event) => setLeadForm((current) => ({ ...current, notes: event.target.value }))} />
          <div className={styles.rowActions}>
            <button type="button" className={styles.buttonPrimary} onClick={() => void createLead()} disabled={creatingLead}>
              {creatingLead ? 'Saving Lead...' : 'Add Lead'}
            </button>
            <span className={styles.panelMeta}>The lead is added, queued, and can inherit the selected automation template.</span>
          </div>
        </section>
      ) : null}

      {hasNoLeads ? (
        <section className={styles.onboardingPanel}>
          <div className={styles.panelHeader}>
            <div>
              <div className={styles.sectionLabel}>First Run</div>
              <strong>Set up the first lead so the inbox becomes useful</strong>
            </div>
            <span className={styles.panelMeta}>No leads yet</span>
          </div>
          <p className={styles.callout}>
            Add one live inquiry, import a CSV through the assistant, or create a sample lead to learn the workflow before your first real handoff.
          </p>
          <div className={styles.onboardingGrid}>
            <div className={styles.metric}>
              <span>Primary path</span>
              <strong>Add the first lead manually</strong>
              <p className={styles.callout}>Capture one inquiry from email, text, or phone and the inbox, follow-up queue, and studio will activate immediately.</p>
            </div>
            <div className={styles.metric}>
              <span>Fast demo</span>
              <strong>Create a sample lead</strong>
              <p className={styles.callout}>Load a realistic buyer lead so you can test reply drafts, next steps, and studio handoff without touching production data.</p>
            </div>
            <div className={styles.metric}>
              <span>Bulk setup</span>
              <strong>Prepare a CSV import</strong>
              <p className={styles.callout}>Open Assistant with an import prompt that explains the required columns and walks through a safe first batch.</p>
            </div>
          </div>
          <div className={styles.rowActions}>
            <button type="button" className={styles.buttonPrimary} onClick={() => setShowNewLeadForm(true)}>
              Add First Lead
            </button>
            <button type="button" className={styles.buttonSecondary} onClick={() => void createSampleLead()} disabled={creatingLead}>
              {creatingLead ? 'Creating Sample Lead...' : 'Create Sample Lead'}
            </button>
          </div>
          <div className={styles.helperRow}>
            <span className={styles.panelMeta}>Need a batch import instead?</span>
            <button type="button" className={styles.textButton} onClick={startCsvImportGuide}>
              Open Assistant for CSV guidance
            </button>
          </div>
        </section>
      ) : (
      <section className={styles.shell} data-testid="leads-shell">
        <aside className={styles.leadRail}>
          <section className={styles.surfaceCard} aria-label="Lead queue filters">
            <div className={styles.panelHeader}>
              <div>
                <div className={styles.sectionLabel}>Step 1</div>
                <strong>Choose a lead</strong>
              </div>
              <span className={styles.panelMeta}>{visible.length} visible</span>
            </div>
            <div className={styles.queueList}>
              {queueItems.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={queueFilter === item.id ? styles.queueButtonActive : styles.queueButton}
                  aria-label={item.label}
                  aria-pressed={queueFilter === item.id}
                  onClick={() => setQueueFilter(item.id)}
                >
                  <span>{item.label}</span>
                  <strong>{item.count}</strong>
                </button>
              ))}
            </div>
          </section>

          <section className={styles.surfaceCard}>
            <button
              type="button"
              className={styles.utilityToggle}
              aria-label="More Filters"
              aria-expanded={showMoreFilters}
              onClick={() => setShowMoreFilters((current) => !current)}
            >
              <span>More Filters</span>
              <strong>{hasSecondaryFilters ? 'Active' : 'Default'}</strong>
            </button>
            <div className={styles.utilitySummary}>{secondaryFilterSummary}</div>
            {showMoreFilters ? (
              <div className={styles.filtersPanel}>
                <div className={styles.inlineRow}>
                  <select aria-label="Sort leads" className={styles.select} value={sortMode} onChange={(event) => setSortMode(event.target.value as SortMode)}>
                    <option value="newest">Newest</option>
                    <option value="oldest">Oldest</option>
                    <option value="heat">Heat</option>
                    <option value="a_z">A-Z</option>
                  </select>
                    <select aria-label="Lead stage filter" className={styles.select} value={filter} onChange={(event) => setFilter(event.target.value as LeadStage | 'all')}>
                      <option value="all">All stages</option>
                    {LEAD_STAGE_OPTIONS.map((stage) => <option key={stage} value={stage}>{humanizeStage(stage)}</option>)}
                  </select>
                </div>
                <div className={styles.filterRow}>
                  {(['all', 'hot', 'warm', 'cold'] as HeatFilter[]).map((value) => (
                      <button key={value} type="button" className={heatFilter === value ? styles.filterActive : styles.filter} onClick={() => setHeatFilter(value)}>
                      {value === 'all' ? 'All heat' : capitalize(value)}
                    </button>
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
                        aria-pressed={directoryLetter === letter}
                        onClick={() => setDirectoryLetter(letter)}
                      >
                        <span>{letter === 'all' ? 'All' : letter}</span>
                        <strong>{count}</strong>
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}
          </section>

          {selectedLeadIds.length ? (
            <div className={styles.selectionBar}>
              <span className={styles.bulkLabel}>{selectedLeadIds.length} selected</span>
              <button type="button" className={styles.buttonSecondary} onClick={bulkCreateFollowUpTasks} disabled={working}>
                Create Follow-Up Tasks
              </button>
              <button type="button" className={styles.buttonSecondary} onClick={bulkDraftGroupedFollowUps}>
                Draft Group Follow-Ups
              </button>
              <button type="button" className={styles.buttonSecondary} onClick={() => setSelectedLeadIds([])}>
                Clear
              </button>
            </div>
          ) : null}

          <section className={styles.surfaceCard}>
            <div className={styles.panelHeader}>
              <div>
                <div className={styles.sectionLabel}>Queue</div>
                <strong>{queueFilterLabel}</strong>
              </div>
              <div className={styles.headerButtons}>
                <span className={styles.panelMeta}>{visible.length} leads</span>
                <button type="button" className={styles.buttonSecondary} onClick={openLeadStudio}>
                  Open Lead Studio
                </button>
              </div>
            </div>
            <VirtualList
              items={visible}
              getKey={(lead) => lead.id}
              estimateItemHeight={176}
              gap={14}
              className={styles.leadList}
              emptyState={(
                <div className={styles.emptyState}>
                  <div>{queueEmptyMessage}</div>
                  <div className={styles.rowActions}>
                    {hasQueueFiltersApplied ? (
                      <button
                        type="button"
                        className={styles.buttonSecondary}
                        onClick={() => {
                          setQueueFilter('all');
                          setFilter('all');
                          setHeatFilter('all');
                          setSortMode('newest');
                          setDirectoryLetter('all');
                          setSearch('');
                        }}
                      >
                        Clear Filters
                      </button>
                    ) : null}
                    <button type="button" className={styles.buttonSecondary} onClick={openLeadStudio} disabled={!selected}>
                      Open Lead Studio
                    </button>
                  </div>
                </div>
              )}
              renderItem={(lead) => (
                  <article
                    key={lead.id}
                    className={`${styles.leadRow} ${selected?.id === lead.id ? styles.leadRowActive : ''}`}
                  >
                    <div className={styles.leadRowInteractive}>
                      <label className={styles.checkRow}>
                        <input
                          type="checkbox"
                          aria-label={`Select ${lead.name}`}
                          checked={selectedLeadIds.includes(lead.id)}
                          onChange={() => toggleLeadSelection(lead.id)}
                        />
                        <span />
                      </label>
                      <button
                        type="button"
                        className={styles.leadRowButton}
                        aria-label={`Open lead ${lead.name}`}
                        aria-pressed={selected?.id === lead.id}
                        onClick={() => openLead(lead.id)}
                      >
                        <div className={styles.leadHeading}>
                          <strong>{lead.name}</strong>
                          <ScoreBadge value={lead.heat_score} variant={lead.heat_score} />
                        </div>
                        <div className={styles.leadSubline}>
                          <span>{lead.email || lead.phone || 'No contact info yet'}</span>
                          <span>{capitalize(lead.source)}</span>
                        </div>
                        <p className={styles.leadPreview}>{lead.latest_message_preview || lead.ai_summary || 'No conversation summary yet.'}</p>
                        <div className={styles.leadChipRow}>
                          <span className={styles.metaPill}>{humanizeStage(lead.stage)}</span>
                          {lead.reply_needed ? <span className={styles.replyBadge}>Reply needed</span> : null}
                          {isRecentLead(lead.created_at) ? <span className={styles.newTag}>New</span> : null}
                          {lead.unread_count ? <span className={styles.unreadTag}>{lead.unread_count} unread</span> : null}
                          {lead.tags.slice(0, 2).map((tag) => <span key={tag} className={styles.tag}>{tag}</span>)}
                        </div>
                      </button>
                    </div>
                  </article>
              )}
            />
          </section>
        </aside>

        <section className={styles.threadPanel}>
          {selected ? (
            <>
              <section className={styles.surfaceCard}>
                <header className={styles.threadHeader}>
                  <div className={styles.threadIdentity}>
                    <div className={styles.sectionLabel}>Active conversation</div>
                    <div className={styles.threadTitleRow}>
                      <h2 className={styles.threadTitle}>{selected.name}</h2>
                      <ScoreBadge value={selected.heat_score} variant={selected.heat_score} />
                      {selected.reply_needed ? <span className={styles.replyBadge}>Reply needed</span> : null}
                    </div>
                    <div className={styles.threadMetaStack}>
                      <span>{selected.email || selected.phone || 'No contact details yet'}</span>
                      <span>{capitalize(selected.source)} • {humanizeStage(selected.stage)}</span>
                      {selected.property_address ? <span>{selected.property_address}</span> : null}
                    </div>
                  </div>
                  <div className={styles.threadHeaderActions}>
                    <select className={styles.select} value={selected.stage} onChange={(event) => updateStage(event.target.value as LeadStage)}>
                      {LEAD_STAGE_OPTIONS.map((stage) => <option key={stage} value={stage}>{humanizeStage(stage)}</option>)}
                    </select>
                    <button type="button" className={styles.buttonSecondary} onClick={() => router.push(`/leads/${selected.id}`)}>
                      Full Record
                    </button>
                    <button type="button" className={styles.buttonSecondary} onClick={() => openLeadAssistant(selected)}>
                      Ask Assistant
                    </button>
                  </div>
                </header>

                <div className={styles.focusCard}>
                  <div className={styles.focusHeader}>
                    <span className={styles.focusEyebrow}>Next best action</span>
                    <span className={styles.panelMeta}>{selected.follow_up_sequence.current_step}</span>
                  </div>
                  <strong className={styles.focusTitle}>{selected.next_best_action || 'Stay close to the thread and keep qualifying this lead.'}</strong>
                  <p className={styles.summaryText}>{selected.ai_summary || 'Keep the conversation moving and qualify the next step.'}</p>
                  <div className={styles.rowActions}>
                    <button type="button" className={styles.buttonSecondary} onClick={() => { setThreadWorkspaceMode('draft'); setDraftChannel('email'); }}>
                      Email Draft
                    </button>
                    <button type="button" className={styles.buttonSecondary} onClick={() => { setThreadWorkspaceMode('draft'); setDraftChannel('text'); }}>
                      Text Draft
                    </button>
                    <button type="button" className={styles.buttonSecondary} onClick={() => { setThreadWorkspaceMode('log'); setInteractionDirection('outbound'); setInteractionChannel('call'); }}>
                      Log Call
                    </button>
                    <button type="button" className={styles.buttonSecondary} onClick={scheduleFollowUp}>
                      Schedule Follow-Up
                    </button>
                  </div>
                  {topRecommendation ? (
                    <article className={styles.inlineRecommendation}>
                      <div className={styles.inlineRecommendationBody}>
                        <span className={styles.proactiveEyebrow}>Top AI recommendation</span>
                        <strong>{topRecommendation.title}</strong>
                        <p>{topRecommendation.reason}</p>
                      </div>
                      <div className={styles.rowActions}>
                        {topRecommendation.action_path ? (
                          <button type="button" className={styles.buttonPrimary} onClick={() => router.push(topRecommendation.action_path || '/leads')}>
                            {topRecommendation.cta_label || 'Open'}
                          </button>
                        ) : null}
                        {topRecommendation.suggested_prompt ? (
                          <button type="button" className={styles.buttonSecondary} onClick={() => openLeadAssistant(selected, topRecommendation.suggested_prompt || undefined)}>
                            Ask AI
                          </button>
                        ) : null}
                        <button type="button" className={styles.buttonSecondary} onClick={() => updateRecommendationState(topRecommendation, 'snoozed')}>
                          Snooze
                        </button>
                      </div>
                    </article>
                  ) : null}
                </div>
              </section>

              <section className={styles.surfaceCard}>
                <div className={styles.panelHeader}>
                  <div>
                    <div className={styles.sectionLabel}>Step 2</div>
                    <strong>Work the thread</strong>
                  </div>
                  <span className={styles.panelMeta}>{selected.conversation_messages.length} updates in thread</span>
                </div>
                <div className={styles.messageThread}>
                  {selected.conversation_messages.length ? (
                    selected.conversation_messages.map((message) => (
                      <article key={message.id} className={`${styles.messageBubble} ${message.direction === 'inbound' ? styles.messageInbound : message.direction === 'outbound' ? styles.messageOutbound : styles.messageInternal}`}>
                        <div className={styles.messageMeta}>
                          <span>{message.author_label}</span>
                          <span>{new Date(message.created_at).toLocaleString()}</span>
                        </div>
                        <div className={styles.messageMetaSecondary}>
                          <span>{message.channel}</span>
                          {message.metadata?.provider ? <span>{String(message.metadata.provider)}</span> : null}
                        </div>
                        {message.metadata && (message.metadata.delivery_status || message.metadata.status || message.metadata.error_message) ? (
                          <div className={styles.messageStatusRow}>
                            {message.metadata.delivery_status ? <span className={styles.deliveryChip}>{humanizeStatus(String(message.metadata.delivery_status))}</span> : null}
                            {!message.metadata.delivery_status && message.metadata.status ? <span className={styles.deliveryChip}>{humanizeStatus(String(message.metadata.status))}</span> : null}
                            {message.metadata.error_message ? <span className={styles.deliveryError}>{String(message.metadata.error_message)}</span> : null}
                          </div>
                        ) : null}
                        <div>{message.content}</div>
                      </article>
                    ))
                  ) : (
                    <div className={styles.emptyState}>No conversation history has been logged for this lead yet.</div>
                  )}
                </div>
              </section>

              {shouldShowReplySuggestions ? (
                <section className={styles.surfaceCard}>
                  <div className={styles.panelHeader}>
                    <div>
                      <div className={styles.sectionLabel}>Reply support</div>
                      <strong>Suggested replies</strong>
                    </div>
                    <span className={styles.panelMeta}>{replySuggestionsHidden ? 'Hidden' : 'Active'}</span>
                  </div>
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
                </section>
              ) : null}

              <section className={styles.surfaceCard}>
                <div className={styles.panelHeader}>
                  <div>
                    <div className={styles.sectionLabel}>Next Touch</div>
                    <strong>{replyComposerLabel}</strong>
                  </div>
                </div>
                <div className={styles.modeTabs}>
                  {([
                    ['conversation', 'Conversation'],
                    ['draft', 'Draft'],
                    ['log', 'Log'],
                  ] as Array<[ThreadWorkspaceMode, string]>).map(([mode, label]) => (
                    <button
                      key={mode}
                      type="button"
                      className={threadWorkspaceMode === mode ? styles.modeTabActive : styles.modeTab}
                      aria-pressed={threadWorkspaceMode === mode}
                      onClick={() => setThreadWorkspaceMode(mode)}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                {threadWorkspaceMode === 'draft' ? (
                  <div className={styles.inlineRow}>
                    <select className={styles.select} value={draftChannel} onChange={(event) => setDraftChannel(event.target.value as DraftChannel)}>
                      <option value="email">Email</option>
                      <option value="text">Text</option>
                    </select>
                    <select className={styles.select} value={draftTone} onChange={(event) => setDraftTone(event.target.value as DraftTone)}>
                      <option value="professional">Professional</option>
                      <option value="friendly">Friendly</option>
                      <option value="urgent">Urgent</option>
                      <option value="luxury">Luxury</option>
                    </select>
                    <select className={styles.select} value={draftKind} onChange={(event) => setDraftKind(event.target.value as DraftKind)}>
                      {draftKinds.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
                    </select>
                  </div>
                ) : (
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
                )}

                <textarea className={styles.textarea} placeholder={composerPlaceholder} value={conversationDraft} onChange={(event) => setConversationDraft(event.target.value)} />
                <div className={styles.rowActions}>
                  <button
                    type="button"
                    className={styles.buttonPrimary}
                    onClick={() => {
                      if (threadWorkspaceMode === 'draft') {
                        if (draftChannel === 'email') {
                          startLeadEmail();
                        } else {
                          startLeadText();
                        }
                        return;
                      }
                      void addConversationMessage();
                    }}
                    disabled={threadWorkspaceMode !== 'draft' && (working || !conversationDraft.trim())}
                  >
                    {composerPrimaryActionLabel}
                  </button>
                  {threadWorkspaceMode === 'draft' ? (
                    <>
                      <button type="button" className={styles.buttonSecondary} onClick={generateSmartDraft} disabled={working}>
                        {working ? 'Generating...' : 'Generate Smart Draft'}
                      </button>
                      <button type="button" className={styles.buttonSecondary} onClick={openLeadStudio}>
                        Open Lead Studio
                      </button>
                    </>
                  ) : null}
                  <button type="button" className={styles.buttonSecondary} onClick={scheduleFollowUp}>
                    Schedule Follow-Up
                  </button>
                </div>
              </section>
            </>
          ) : (
            <div className={styles.emptyState}>
              <div>Select a lead from the queue to review the conversation, see the clearest next move, and work the thread.</div>
              <button type="button" className={styles.buttonSecondary} onClick={() => router.push('/leads/studio')}>
                Open Lead Studio
              </button>
            </div>
          )}
        </section>

        <aside className={styles.utilityRail} data-testid="leads-utility-rail">
          {selected ? (
            <>
              <section className={styles.utilityCard}>
                <div className={styles.panelHeader}>
                  <div>
                    <div className={styles.sectionLabel}>Qualification</div>
                    <strong>Lead summary</strong>
                  </div>
                  <span className={styles.panelMeta}>{selected.score_details.value}/12</span>
                </div>
                <div className={styles.metricGrid}>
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
                <div className={styles.leadChipRow}>
                  {selected.tags.slice(0, 6).map((tag) => <span key={tag} className={styles.tag}>{tag}</span>)}
                </div>
                {selected.appointment_intent.suggested_message ? <div className={styles.callout}>{selected.appointment_intent.suggested_message}</div> : null}
                <div className={styles.utilityDivider} />
                <div className={styles.panelHeader}>
                  <div>
                    <div className={styles.sectionLabel}>Next move</div>
                    <strong>What to do next</strong>
                  </div>
                  <span className={styles.panelMeta}>{secondaryRecommendations.length + selected.next_best_actions.length} items</span>
                </div>
                <div className={styles.utilityStackCompact}>
                  {topRecommendation ? (
                    <article className={styles.inlineRecommendation}>
                      <div className={styles.actionTop}>
                        <strong>{topRecommendation.title}</strong>
                        <ScoreBadge value={topRecommendation.priority} variant={topRecommendation.priority} />
                      </div>
                      <p>{topRecommendation.reason}</p>
                      <div className={styles.rowActions}>
                        {topRecommendation.action_path ? (
                          <button type="button" className={styles.buttonPrimary} onClick={() => router.push(topRecommendation.action_path || '/leads')}>
                            {topRecommendation.cta_label || 'Open'}
                          </button>
                        ) : null}
                        {topRecommendation.suggested_prompt ? (
                          <button type="button" className={styles.buttonSecondary} onClick={() => openLeadAssistant(selected, topRecommendation.suggested_prompt || undefined)}>
                            Ask AI
                          </button>
                        ) : null}
                      </div>
                    </article>
                  ) : null}
                  {secondaryRecommendations.slice(0, 1).map((recommendation) => (
                    <article key={recommendation.id} className={styles.utilityItem}>
                      <div className={styles.actionTop}>
                        <strong>{recommendation.title}</strong>
                        <ScoreBadge value={recommendation.priority} variant={recommendation.priority} />
                      </div>
                      <p>{recommendation.reason}</p>
                      <div className={styles.rowActions}>
                        {recommendation.suggested_prompt ? (
                          <button type="button" className={styles.buttonSecondary} onClick={() => openLeadAssistant(selected, recommendation.suggested_prompt || undefined)}>
                            Ask AI
                          </button>
                        ) : null}
                        <button type="button" className={styles.buttonSecondary} onClick={() => updateRecommendationState(recommendation, 'not_relevant')}>
                          Dismiss
                        </button>
                      </div>
                    </article>
                  ))}
                  {selected.next_best_actions.slice(0, 2).map((action) => (
                    <article key={`${action.kind}-${action.title}`} className={styles.utilityItem}>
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
                  {!topRecommendation && !secondaryRecommendations.length && !selected.next_best_actions.length ? (
                    <div className={styles.emptyState}>No additional AI recommendations are waiting on this lead right now.</div>
                  ) : null}
                </div>
              </section>

              <section className={styles.utilityCard}>
                <div className={styles.panelHeader}>
                  <div>
                    <div className={styles.sectionLabel}>Execution</div>
                    <strong>Drafts and automation</strong>
                  </div>
                  <span className={styles.panelMeta}>{reviewDrafts.length ? `${reviewDrafts.length} waiting review` : `${latestDrafts.length} recent drafts`}</span>
                </div>
                <div className={styles.metricGrid}>
                  <div className={styles.metric}><span>Current step</span><strong>{selected.follow_up_sequence.current_step}</strong></div>
                  <div className={styles.metric}><span>Scheduled for</span><strong>{selected.follow_up_sequence.scheduled_for ? new Date(selected.follow_up_sequence.scheduled_for).toLocaleString() : 'Not scheduled'}</strong></div>
                  <div className={styles.metric}><span>Status</span><strong>{humanizeStatus(selected.follow_up_sequence.status)}</strong></div>
                  <div className={styles.metric}><span>Execution</span><strong>{selected.follow_up_sequence.execution_status || 'pending'}</strong></div>
                </div>
                <div className={styles.rowActions}>
                  <button type="button" className={styles.buttonSecondary} onClick={() => { setThreadWorkspaceMode('draft'); setDraftChannel('email'); setDraftKind('follow_up'); }}>
                    New Email Draft
                  </button>
                  <button type="button" className={styles.buttonSecondary} onClick={() => { setThreadWorkspaceMode('draft'); setDraftChannel('text'); setDraftKind('follow_up'); }}>
                    New Text Draft
                  </button>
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
                </div>

                {reviewDrafts.length ? (
                  <div className={styles.utilityStack}>
                    {reviewDrafts.slice(0, 2).map((draft) => (
                      <article key={draft.id} className={styles.draftCard}>
                        <div className={styles.messageMeta}>
                          <span>{draft.channel || 'email'} • {draft.template || 'follow_up'}</span>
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
                ) : null}

                <div className={styles.utilityStack}>
                  {latestDrafts.length ? (
                    latestDrafts.map((draft) => (
                      <article key={draft.id} className={styles.draftCard}>
                        <div className={styles.messageMeta}>
                          <span>{draft.channel || 'email'} • {draft.template || 'follow_up'}</span>
                          <span>{draft.status || 'draft'}</span>
                        </div>
                        {draft.subject ? <strong>{draft.subject}</strong> : null}
                        <div className={styles.draftBody}>{draft.body}</div>
                        <div className={styles.rowActions}>
                          <button type="button" className={styles.buttonSecondary} onClick={() => copyDraft(draft.body)}>Copy</button>
                          <button type="button" className={styles.buttonSecondary} onClick={() => updateDraft(draft.id, { status: 'approved' })}>Approve</button>
                          {draft.channel !== 'text' ? <button type="button" className={styles.buttonSecondary} onClick={() => openDraftInMail(draft)}>Open in Mail</button> : null}
                          {draft.channel === 'text' ? <button type="button" className={styles.buttonSecondary} onClick={() => sendTextDraft(draft)}>Send SMS Hook</button> : null}
                        </div>
                      </article>
                    ))
                  ) : (
                    <div className={styles.emptyState}>No saved drafts yet. Generate one from the composer or switch the workspace into draft mode.</div>
                  )}
                </div>

                <details className={styles.inlineDisclosure}>
                  <summary className={styles.inlineDisclosureSummary}>Automation settings</summary>
                  <div className={styles.inlineDisclosureBody}>
                    {(selected.follow_up_sequence.review_required || selected.follow_up_sequence.pause_reason || selected.follow_up_sequence.blocked_reason) ? (
                      <div className={styles.callout}>
                        {selected.follow_up_sequence.review_required ? `Review required: ${selected.follow_up_sequence.review_reason || 'A human should review the next touchpoint.'}` : null}
                        {selected.follow_up_sequence.pause_reason ? ` Paused: ${humanizeStatus(selected.follow_up_sequence.pause_reason)}.` : null}
                        {selected.follow_up_sequence.blocked_reason ? ` Blocked: ${humanizeStatus(selected.follow_up_sequence.blocked_reason)}.` : null}
                      </div>
                    ) : null}
                    <div className={styles.inlineRow}>
                      <select className={styles.select} value={selectedTemplateId} onChange={(event) => setSelectedTemplateId(event.target.value)}>
                        {sequenceTemplates.map((template) => <option key={template.id} value={template.id}>{template.name}</option>)}
                      </select>
                      <button type="button" className={styles.buttonSecondary} onClick={() => updateAutomationState({ force_manual: true, require_review: true })}>
                        Manual Takeover
                      </button>
                    </div>
                    {activeTemplateDraft ? (
                      <div className={styles.templateEditor}>
                        <input
                          className={styles.input}
                          value={activeTemplateDraft.name}
                          onChange={(event) => setTemplateDrafts((current) => ({ ...current, [selectedTemplateId]: { ...activeTemplateDraft, name: event.target.value } }))}
                        />
                        <textarea
                          className={styles.textareaCompact}
                          value={activeTemplateDraft.description || ''}
                          onChange={(event) => setTemplateDrafts((current) => ({ ...current, [selectedTemplateId]: { ...activeTemplateDraft, description: event.target.value } }))}
                        />
                        <div className={styles.inlineRow}>
                          <select
                            className={styles.select}
                            value={activeTemplateDraft.default_channel}
                            onChange={(event) => setTemplateDrafts((current) => ({ ...current, [selectedTemplateId]: { ...activeTemplateDraft, default_channel: event.target.value as 'email' | 'text' } }))}
                          >
                            <option value="email">Email</option>
                            <option value="text">Text</option>
                          </select>
                          <select
                            className={styles.select}
                            value={activeTemplateDraft.default_tone}
                            onChange={(event) => setTemplateDrafts((current) => ({ ...current, [selectedTemplateId]: { ...activeTemplateDraft, default_tone: event.target.value as 'professional' | 'friendly' | 'urgent' | 'luxury' } }))}
                          >
                            <option value="professional">Professional</option>
                            <option value="friendly">Friendly</option>
                            <option value="urgent">Urgent</option>
                            <option value="luxury">Luxury</option>
                          </select>
                        </div>
                        <label className={styles.checkRow}>
                          <input
                            type="checkbox"
                            checked={activeTemplateDraft.pause_on_reply}
                            onChange={(event) => setTemplateDrafts((current) => ({ ...current, [selectedTemplateId]: { ...activeTemplateDraft, pause_on_reply: event.target.checked } }))}
                          />
                          <span>Pause on reply</span>
                        </label>
                        <div className={styles.sequenceSteps}>
                          {activeTemplateDraft.stages.map((stage) => (
                            <span key={`${activeTemplateDraft.id}-${stage.label}-${stage.delay_hours}`} className={styles.touchpoint}>
                              {stage.label} • +{stage.delay_hours}h
                            </span>
                          ))}
                        </div>
                        <button type="button" className={styles.buttonSecondary} onClick={() => saveTemplate(selectedTemplateId)} disabled={working}>Save Template</button>
                      </div>
                    ) : null}
                  </div>
                </details>
              </section>
            </>
          ) : (
            <div className={styles.emptyState}>Select a lead to see qualification context, AI recommendations, drafts, and automation controls.</div>
          )}
        </aside>
      </section>
      )}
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
  return formatLeadStage(stage);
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

function getDirectoryLetter(name: string) {
  const trimmed = name.trim();
  const first = trimmed.charAt(0).toUpperCase();
  return /^[A-Z]$/.test(first) ? first : '#';
}
