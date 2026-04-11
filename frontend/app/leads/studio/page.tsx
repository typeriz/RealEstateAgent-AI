'use client';

import Link from 'next/link';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { persistPendingAssistantContext } from '@/lib/assistantContext';
import { consumeAssistantWorkflow, persistAssistantWorkflow } from '@/lib/assistantWorkflow';
import type { GeneratedMessage, LeadDetail, LeadStudioMetricSummary, LeadStudioPresetSuggestion, LeadSummary } from '@/types/dashboard';

import baseStyles from '../../workspace/page.module.css';
import studioStyles from './page.module.css';

const styles = { ...baseStyles, ...studioStyles };

const STUDIO_PREFS_KEY = 'lead-studio-preferences';

type StudioDraftType = 'new_lead_intro' | 'right_to_represent' | 'simple_reply';

type DraftRecord = {
  id: string;
  leadId: number;
  type: StudioDraftType;
  title: string;
  subject: string;
  body: string;
  status: string;
  updatedAt: string;
  tone?: string | null;
  metadata?: Record<string, unknown> | null;
};

type StudioTone = 'professional' | 'friendly' | 'urgent' | 'luxury';
type LeaderboardSort = 'sent_rate' | 'mail_open_rate' | 'sent_count';

type StudioPreset = {
  id?: string;
  draftType: StudioDraftType;
  tone: StudioTone;
  goal: string;
  label?: string;
  description?: string;
  previewSubject?: string;
  previewBody?: string;
  reason?: string;
  aiInformed?: boolean;
};

const studioModes: Array<{ value: StudioDraftType; label: string; hint: string }> = [
  {
    value: 'new_lead_intro',
    label: 'New lead intro',
    hint: 'Fast first-touch email for a newly captured buyer or seller lead.',
  },
  {
    value: 'right_to_represent',
    label: 'Right-to-represent',
    hint: 'A confidence-building outreach draft that frames representation clearly.',
  },
  {
    value: 'simple_reply',
    label: 'Simple reply',
    hint: 'A concise email response grounded in the latest conversation context.',
  },
];

const sampleLeadPayload = {
  name: 'Jordan Lee',
  phone: '510-555-0199',
  email: 'jordan.lee@example.com',
  budget: 1450000,
  preferences: '3 bed, home office, yard',
  notes: 'Created from Lead Studio onboarding to explore presets and draft generation.',
  source: 'manual',
  message: 'Hi, I am relocating this summer and want to tour move-in ready homes in Fremont.',
  lead_message: 'Hi, I am relocating this summer and want to tour move-in ready homes in Fremont.',
  property_address: '',
};

function toDraftType(template?: string | null, subject?: string | null, metadata?: Record<string, unknown> | null): StudioDraftType {
  const metadataKind = String(metadata?.studio_draft_kind || '').toLowerCase();
  if (metadataKind === 'new_lead_intro') return 'new_lead_intro';
  if (metadataKind === 'right_to_represent') return 'right_to_represent';
  if (metadataKind === 'simple_reply' || metadataKind === 'reply') return 'simple_reply';
  const normalizedTemplate = String(template || '').toLowerCase();
  const normalizedSubject = String(subject || '').toLowerCase();
  if (normalizedTemplate.includes('right') || normalizedSubject.includes('represent')) return 'right_to_represent';
  if (normalizedTemplate.includes('reply') || normalizedSubject.includes('reply') || normalizedTemplate.includes('simple')) return 'simple_reply';
  return 'new_lead_intro';
}

function formatDate(value?: string | null) {
  if (!value) return 'Just now';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return 'Just now';
  return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(parsed);
}

const toneOptions: Array<{ value: StudioTone; label: string; description: string }> = [
  { value: 'professional', label: 'Professional', description: 'Clear, steady, and credible.' },
  { value: 'friendly', label: 'Friendly', description: 'Warm and conversational without getting loose.' },
  { value: 'urgent', label: 'Urgent', description: 'High momentum and time-sensitive.' },
  { value: 'luxury', label: 'Luxury', description: 'Polished, high-touch, and premium.' },
];

function inferPresetFromLead(lead: LeadSummary | LeadDetail): StudioPreset {
  const text = `${lead.next_best_action || ''} ${lead.latest_message_preview || ''} ${lead.ai_summary || ''}`.toLowerCase();
  if (text.includes('represent') || text.includes('agreement')) {
    return {
      draftType: 'right_to_represent',
      tone: lead.heat_score === 'hot' ? 'luxury' : 'professional',
      goal: 'Explain representation clearly and build confidence.',
    };
  }
  if (lead.reply_needed || text.includes('reply') || text.includes('tour') || text.includes('weekend')) {
    return {
      draftType: 'simple_reply',
      tone: lead.heat_score === 'hot' ? 'urgent' : 'friendly',
      goal: 'Answer the lead naturally and move the conversation forward.',
    };
  }
  return {
    draftType: 'new_lead_intro',
    tone: lead.stage === 'new' ? 'friendly' : 'professional',
    goal: 'Make a strong first impression and invite a reply.',
  };
}

function loadStoredStudioPrefs(): Partial<{ tone: StudioTone; draftType: StudioDraftType; preferredQueue: 'all' | 'reply_needed' | 'hot'; leaderboardSort: LeaderboardSort }> {
  if (typeof window === 'undefined') return {};
  try {
    const raw = window.localStorage.getItem(STUDIO_PREFS_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

function buildPresetCards(lead: LeadSummary | LeadDetail | null): Array<StudioPreset & { id: string; badge: string }> {
  const name = lead?.name || 'this lead';
  const isHot = lead?.heat_score === 'hot';
  const needsReply = !!lead?.reply_needed;
  return [
    {
      id: 'fast-reply',
      badge: needsReply ? 'Recommended' : 'Fast path',
      label: 'Fast reply',
      description: `Quick response draft for ${name} with momentum built in.`,
      previewSubject: `Reply to ${lead?.name || 'lead'}`,
      previewBody: `Hi ${lead?.name || 'there'}, I wanted to reply quickly and keep the next step moving.`,
      draftType: 'simple_reply',
      tone: isHot ? 'urgent' : 'friendly',
      goal: 'Answer the lead naturally and move the conversation forward.',
    },
    {
      id: 'new-intro',
      badge: lead?.stage === 'new' ? 'New lead' : 'Fresh touch',
      label: 'New intro',
      description: `First-touch introduction that establishes trust and direction.`,
      previewSubject: `Introduction for ${lead?.name || 'lead'}`,
      previewBody: `Hi ${lead?.name || 'there'}, thanks for reaching out — I wanted to introduce myself and help with the next step.`,
      draftType: 'new_lead_intro',
      tone: lead?.stage === 'new' ? 'friendly' : 'professional',
      goal: 'Make a strong first impression and invite a reply.',
    },
    {
      id: 'representation',
      badge: isHot ? 'High-conviction' : 'Strategic',
      label: 'Representation pitch',
      description: 'Frame how you guide the client through search, negotiation, and close.',
      previewSubject: 'How I can represent you through the process',
      previewBody: 'I can help frame search strategy, negotiation support, and the decisions that protect the client through closing.',
      draftType: 'right_to_represent',
      tone: isHot ? 'luxury' : 'professional',
      goal: 'Explain representation clearly and build confidence.',
    },
  ];
}

function formatPresetLabel(presetId: string) {
  if (presetId === 'fast-reply') return 'Fast reply';
  if (presetId === 'new-intro') return 'New intro';
  if (presetId === 'representation') return 'Representation pitch';
  return presetId;
}

function buildLeadSnapshot(lead: LeadSummary | LeadDetail | null) {
  if (!lead) return 'No lead selected yet.';
  return [
    lead.property_address || lead.next_best_action || 'No property context yet.',
    lead.ai_summary || lead.latest_message_preview || 'No AI summary yet.',
    lead.notes || 'No internal notes saved.',
  ].join(' · ');
}

function buildStudioIntro(selectedLead: LeadDetail | null, selectedModeLabel: string) {
  if (!selectedLead) {
    return 'Choose a lead, then pick a preset or draft mode to generate an email without leaving the workspace.';
  }
  return `${selectedModeLabel} for ${selectedLead.name}. Start from a preset, refine the brief, then open the draft in Mail when it is ready.`;
}

export default function LeadStudioPage() {
  const router = useRouter();
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [selectedLeadId, setSelectedLeadId] = useState<number | null>(null);
  const [selectedLead, setSelectedLead] = useState<LeadDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingLead, setLoadingLead] = useState(false);
  const [draftType, setDraftType] = useState<StudioDraftType>('new_lead_intro');
  const [search, setSearch] = useState('');
  const [preferredQueue, setPreferredQueue] = useState<'all' | 'reply_needed' | 'hot'>('all');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [tone, setTone] = useState<StudioTone>('professional');
  const [extraInstructions, setExtraInstructions] = useState('');
  const [goal, setGoal] = useState('');
  const [working, setWorking] = useState(false);
  const [activeDraftId, setActiveDraftId] = useState<string | null>(null);
  const [lastUsedPresetId, setLastUsedPresetId] = useState<string | null>(null);
  const [backendPresets, setBackendPresets] = useState<LeadStudioPresetSuggestion[]>([]);
  const [globalMetrics, setGlobalMetrics] = useState<LeadStudioMetricSummary[]>([]);
  const [leaderboardSort, setLeaderboardSort] = useState<LeaderboardSort>('sent_rate');
  const [refreshingPresets, setRefreshingPresets] = useState(false);
  const [creatingSampleLead, setCreatingSampleLead] = useState(false);
  const didInitialLoadRef = useRef(false);

  useEffect(() => {
    if (didInitialLoadRef.current) return;
    didInitialLoadRef.current = true;
    async function load() {
      setLoading(true);
      try {
        const workflow = consumeAssistantWorkflow();
        const storedPrefs = loadStoredStudioPrefs();
        setLeaderboardSort((storedPrefs.leaderboardSort as LeaderboardSort | undefined) || 'sent_rate');
        const [leadList, metrics] = await Promise.all([
          fetchJson<LeadSummary[]>('/leads'),
          fetchJson<LeadStudioMetricSummary[]>('/leads/analytics/studio-metrics').catch(() => []),
        ]);
        setLeads(leadList);
        setGlobalMetrics(Array.isArray(metrics) ? metrics : []);

        const workflowLeadId =
          workflow?.type === 'lead.message' || workflow?.type === 'lead.note'
            ? workflow.lead_id || null
            : null;
        const workflowQueue = workflow?.type === 'lead.message' ? workflow.preferred_queue || storedPrefs.preferredQueue || 'all' : storedPrefs.preferredQueue || 'all';
        setPreferredQueue(workflowQueue);
        const prioritizedLeads =
          workflowQueue === 'reply_needed'
            ? [...leadList].sort((a, b) => Number(b.reply_needed) - Number(a.reply_needed))
            : workflowQueue === 'hot'
              ? [...leadList].sort((a, b) => (a.heat_score === 'hot' ? 1 : 0) - (b.heat_score === 'hot' ? 1 : 0)).reverse()
              : leadList;
        const initialLeadId = workflowLeadId || prioritizedLeads[0]?.id || null;
        setSelectedLeadId(initialLeadId);

        if (initialLeadId) {
          setLoadingLead(true);
          const [detail, presets] = await Promise.all([
            fetchJson<LeadDetail>(`/leads/${initialLeadId}`),
            fetchJson<LeadStudioPresetSuggestion[]>(`/leads/${initialLeadId}/studio-presets`).catch(() => []),
          ]);
          setSelectedLead(detail);
          setBackendPresets(Array.isArray(presets) ? presets : []);
          const preset = inferPresetFromLead(detail);
          setDraftType((storedPrefs.draftType as StudioDraftType | undefined) || preset.draftType);
          setTone((storedPrefs.tone as StudioTone | undefined) || preset.tone);
          setGoal(preset.goal);
          if (workflow?.type === 'lead.message') {
            setDraftType('simple_reply');
            setTone(detail.heat_score === 'hot' ? 'urgent' : 'friendly');
            setSubject(workflow.subject || `Reply to ${detail.name}`);
            setBody(workflow.body || '');
          } else {
            setSubject(`Introduction for ${detail.name}`);
            setBody(`Hi ${detail.name},\n\nThanks for reaching out. I wanted to introduce myself and help you with the next best step.\n`);
          }
        }
      } catch (error) {
        notifyError(error instanceof Error ? error.message : 'Unable to load the lead studio.');
      } finally {
        setLoading(false);
        setLoadingLead(false);
      }
    }

    void load();
  }, [notifyError]);

  useEffect(() => {
    if (!selectedLead) return;
    if (activeDraftId) return;
    if (draftType === 'new_lead_intro') {
      setSubject(`Introduction for ${selectedLead.name}`);
      setBody(`Hi ${selectedLead.name},\n\nThanks for reaching out about ${selectedLead.property_address || 'your search'}. I wanted to introduce myself and help you take the next step.\n\nBest,\n${selectedLead.name ? 'Your agent' : ''}`.trim());
      setTone(selectedLead.stage === 'new' ? 'friendly' : 'professional');
      setGoal('Make a strong first impression and invite a reply.');
      return;
    }
    if (draftType === 'right_to_represent') {
      setSubject(`Representation options for ${selectedLead.name}`);
      setBody(`Hi ${selectedLead.name},\n\nI wanted to outline how I represent clients through the search, negotiation, and closing process so you know exactly what support looks like.\n\nBest,\nYour agent`);
      setTone(selectedLead.heat_score === 'hot' ? 'luxury' : 'professional');
      setGoal('Explain representation clearly and build confidence.');
      return;
    }
    setSubject(`Reply to ${selectedLead.name}`);
    setBody(`Hi ${selectedLead.name},\n\nThanks for the note. I wanted to follow up on ${selectedLead.property_address || 'your inquiry'} and keep things moving.\n\nBest,\nYour agent`);
    setTone(selectedLead.heat_score === 'hot' ? 'urgent' : 'friendly');
    setGoal('Answer the lead naturally and move the conversation forward.');
  }, [draftType, selectedLeadId, selectedLead, activeDraftId]);

  async function selectLead(leadId: number) {
    setSelectedLeadId(leadId);
    setActiveDraftId(null);
    setLoadingLead(true);
    try {
      await refreshSelectedLead(leadId);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to load lead details.');
    } finally {
      setLoadingLead(false);
    }
  }

  const filteredLeads = useMemo(() => {
    const queueFiltered = leads.filter((lead) => {
      if (preferredQueue === 'reply_needed') return lead.reply_needed;
      if (preferredQueue === 'hot') return lead.heat_score === 'hot';
      return true;
    });
    const needle = search.trim().toLowerCase();
    if (!needle) return queueFiltered;
    return queueFiltered.filter((lead) => {
      const haystack = `${lead.name} ${lead.email || ''} ${lead.phone || ''} ${lead.property_address || ''} ${lead.notes || ''}`.toLowerCase();
      return haystack.includes(needle);
    });
  }, [leads, preferredQueue, search]);

  const draftHistory = useMemo<DraftRecord[]>(() => {
    if (!selectedLead) return [];
    return (selectedLead.followup_drafts || [])
      .filter((draft) => (draft.channel || 'email').toLowerCase() === 'email')
      .map((draft: GeneratedMessage, index) => ({
        id: draft.id,
        leadId: selectedLead.id,
        type: toDraftType(draft.template, draft.subject, draft.metadata || null),
        title: draft.subject || `Draft ${index + 1}`,
        subject: draft.subject || '',
        body: draft.body,
        status: draft.status || 'draft',
        updatedAt: String(draft.metadata?.generated_at || new Date().toISOString()),
        tone: draft.tone,
        metadata: draft.metadata || null,
      }))
      .slice()
      .reverse();
  }, [selectedLead]);

  const selectedMode = studioModes.find((item) => item.value === draftType) || studioModes[0];
  const studioIntro = buildStudioIntro(selectedLead, selectedMode.label);
  const visibleDraftHistory = draftHistory.slice(0, 3);
  const presetCards = useMemo(() => {
    if (backendPresets.length) {
      return backendPresets.map((preset) => ({
        id: preset.id,
        badge: preset.badge,
        draftType: preset.draft_kind,
        tone: preset.tone,
        goal: preset.goal,
        label: preset.label,
        description: preset.description,
        previewSubject: preset.preview_subject,
        previewBody: preset.preview_body,
        reason: preset.reason,
        aiInformed: preset.ai_informed,
      }));
    }
    return buildPresetCards(selectedLead);
  }, [backendPresets, selectedLead]);

  const rankedGlobalMetrics = useMemo(() => {
    const items = [...globalMetrics];
    items.sort((a, b) => {
      if (leaderboardSort === 'sent_count') {
        return b.sent_count - a.sent_count || b.selected_count - a.selected_count;
      }
      if (leaderboardSort === 'mail_open_rate') {
        return b.mail_open_rate - a.mail_open_rate || b.mail_opened_count - a.mail_opened_count;
      }
      return b.sent_rate - a.sent_rate || b.sent_count - a.sent_count;
    });
    return items;
  }, [globalMetrics, leaderboardSort]);

  const leaderboardHighlights = useMemo(() => {
    if (!globalMetrics.length) return [] as string[];
    const bestCloser = [...globalMetrics].sort((a, b) => (b.sent_rate - a.sent_rate) || (b.sent_count - a.sent_count))[0];
    const bestOpener = [...globalMetrics].sort((a, b) => (b.mail_open_rate - a.mail_open_rate) || (b.mail_opened_count - a.mail_opened_count))[0];
    const mostUsed = [...globalMetrics].sort((a, b) => b.selected_count - a.selected_count)[0];
    const lines = [] as string[];
    if (bestCloser) lines.push(`Best closer: ${formatPresetLabel(bestCloser.preset_id)}`);
    if (bestOpener) lines.push(`Best opener: ${formatPresetLabel(bestOpener.preset_id)}`);
    if (mostUsed) lines.push(`Most used: ${formatPresetLabel(mostUsed.preset_id)}`);
    return Array.from(new Set(lines));
  }, [globalMetrics]);
  const hasNoLeads = leads.length === 0;

  useEffect(() => {
    if (typeof window === 'undefined') return;
    window.localStorage.setItem(
      STUDIO_PREFS_KEY,
      JSON.stringify({ tone, draftType, preferredQueue, leaderboardSort }),
    );
  }, [tone, draftType, preferredQueue, leaderboardSort]);

  async function refreshSelectedLead(leadId: number) {
    const [detail, presets] = await Promise.all([
      fetchJson<LeadDetail>(`/leads/${leadId}`),
      fetchJson<LeadStudioPresetSuggestion[]>(`/leads/${leadId}/studio-presets`).catch(() => []),
    ]);
    setSelectedLead(detail);
    setBackendPresets(Array.isArray(presets) ? presets : []);
    return detail;
  }

  async function createSampleLead() {
    setCreatingSampleLead(true);
    try {
      const created = await sendJson<LeadDetail>('/leads/intake', {
        source: 'manual',
        sequence_template_id: null,
        payload: sampleLeadPayload,
      });
      const [leadList, metrics] = await Promise.all([
        fetchJson<LeadSummary[]>('/leads'),
        fetchJson<LeadStudioMetricSummary[]>('/leads/analytics/studio-metrics').catch(() => []),
      ]);
      setLeads(leadList);
      setGlobalMetrics(Array.isArray(metrics) ? metrics : []);
      setPreferredQueue('all');
      setSearch('');
      setSelectedLeadId(created.id);
      setActiveDraftId(null);
      setLoadingLead(true);
      const detail = await refreshSelectedLead(created.id);
      const preset = inferPresetFromLead(detail);
      setDraftType(preset.draftType);
      setTone(preset.tone);
      setGoal(preset.goal);
      notifySuccess('Sample lead created and loaded into Lead Studio.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to create a sample lead.');
    } finally {
      setCreatingSampleLead(false);
      setLoadingLead(false);
    }
  }

  function startCsvImportGuide() {
    const prompt = 'Help me import a CSV of leads. Show the required columns, then walk me through the safest first import.';
    persistPendingAssistantContext({ prompt, context: { route: '/leads/studio' } });
    router.push('/command-center');
  }

  async function refreshPresetSuggestionsWithAi() {
    if (!selectedLead) return;
    setRefreshingPresets(true);
    try {
      const presets = await sendJson<LeadStudioPresetSuggestion[]>(`/leads/${selectedLead.id}/studio-presets/refresh`, {});
      setBackendPresets(Array.isArray(presets) ? presets : []);
      notifySuccess('Preset suggestions refreshed with AI.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to refresh AI preset suggestions.');
    } finally {
      setRefreshingPresets(false);
    }
  }

  async function logStudioEvent(event: {
    event_type: 'preset_selected' | 'mail_opened' | 'draft_generated' | 'draft_edited_saved';
    preset_id?: string | null;
    draft_kind?: StudioDraftType;
    tone?: StudioTone;
    metadata?: Record<string, unknown>;
  }) {
    if (!selectedLead) return;
    try {
      await sendJson(`/leads/${selectedLead.id}/studio-events`, event);
    } catch {
      // lightweight logging should never block the drafting flow
    }
  }

  async function generateDraft(openComposer = false) {
    if (!selectedLead) return;
    setWorking(true);
    try {
      const draft = await sendJson<GeneratedMessage>(`/leads/${selectedLead.id}/studio-drafts/generate`, {
        draft_kind: draftType,
        tone,
        goal: goal.trim() || null,
        extra_instructions: extraInstructions.trim() || null,
      });
      setSubject(draft.subject || '');
      setBody(draft.body || '');
      setActiveDraftId(draft.id);
      await logStudioEvent({
        event_type: 'draft_generated',
        preset_id: lastUsedPresetId,
        draft_kind: draftType,
        tone,
        metadata: { draft_id: draft.id },
      });
      await refreshSelectedLead(selectedLead.id);
      const metrics = await fetchJson<LeadStudioMetricSummary[]>('/leads/analytics/studio-metrics').catch(() => []);
      setGlobalMetrics(Array.isArray(metrics) ? metrics : []);
      notifySuccess(openComposer ? 'Draft generated and opened in mail.' : 'Draft generated and saved to follow-up drafts.');
      if (openComposer) {
        await logStudioEvent({
          event_type: 'mail_opened',
          preset_id: lastUsedPresetId,
          draft_kind: draftType,
          tone,
          metadata: { source: 'generate-open-mail' },
        });
        persistAssistantWorkflow({
          type: 'mail.compose',
          to_email: selectedLead.email || '',
          subject: draft.subject || '',
          body: draft.body,
        });
        router.push('/mail');
      }
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to generate draft.');
    } finally {
      setWorking(false);
    }
  }

  async function saveEditedDraft() {
    if (!selectedLead || !activeDraftId) {
      notifyError('Generate or load a saved draft before saving edits.');
      return;
    }
    setWorking(true);
    try {
      await updateJson<GeneratedMessage>(`/leads/${selectedLead.id}/followup-drafts/${activeDraftId}`, {
        subject,
        body,
        tone,
      });
      await logStudioEvent({
        event_type: 'draft_edited_saved',
        preset_id: lastUsedPresetId,
        draft_kind: draftType,
        tone,
        metadata: { draft_id: activeDraftId },
      });
      await refreshSelectedLead(selectedLead.id);
      const metrics = await fetchJson<LeadStudioMetricSummary[]>('/leads/analytics/studio-metrics').catch(() => []);
      setGlobalMetrics(Array.isArray(metrics) ? metrics : []);
      notifySuccess('Draft edits saved back to the lead.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to save draft edits.');
    } finally {
      setWorking(false);
    }
  }

  async function openInMailComposer() {
    if (!selectedLead) return;
    await logStudioEvent({
      event_type: 'mail_opened',
      preset_id: lastUsedPresetId,
      draft_kind: draftType,
      tone,
      metadata: { source: 'open-mail-composer' },
    });
    persistAssistantWorkflow({
      type: 'mail.compose',
      to_email: selectedLead.email || '',
      subject,
      body,
    });
    router.push('/mail');
  }

  if (loading) {
    return (
      <div className={styles.page}>
        <div className={styles.state}>Loading lead studio…</div>
      </div>
    );
  }

  return (
    <>
      <div className={styles.page}>
        <section className={styles.topBar}>
          <div className={styles.titleBlock}>
            <span className={styles.eyebrow}>Lead communications</span>
            <h1 className={styles.title}>Drafting studio</h1>
            <p className={styles.subtitle}>
              Build lead replies and first-touch emails in one focused drafting surface.
            </p>
          </div>
          <div className={styles.toolbarActions}>
            <Link href="/leads" className={styles.secondaryLink}>Back to leads</Link>
          </div>
        </section>

        <section className={styles.surfaceCard}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <span className={styles.panelEyebrow}>Draft flow</span>
              <h2 className={styles.panelTitle}>Pick → Refine → Send</h2>
              <p className={styles.panelDescription}>{studioIntro}</p>
            </div>
            <div className={styles.modeTabs} role="tablist" aria-label="Lead communication draft types">
              {studioModes.map((mode) => (
                <button
                  key={mode.value}
                  type="button"
                  role="tab"
                  aria-selected={draftType === mode.value}
                  className={draftType === mode.value ? styles.modeTabActive : styles.modeTab}
                  onClick={() => {
                    setActiveDraftId(null);
                    setDraftType(mode.value);
                  }}
                >
                  {mode.label}
                </button>
              ))}
            </div>
          </div>
        </section>

        {hasNoLeads ? (
          <section className={styles.surfaceCard}>
            <div className={styles.panelHeaderCompact}>
              <div>
                <span className={styles.panelEyebrow}>First Run</span>
                <h2 className={styles.panelTitle}>Set up one lead before drafting</h2>
                <p className={styles.subtitle} style={{ marginTop: 8 }}>
                  Lead Studio needs one lead record to generate presets, use conversation context, and save draft history.
                </p>
              </div>
            </div>
            <div className={styles.previewStack}>
              <div className={styles.copyBlock}>
                <span>Primary path</span>
                <p>Add the first live lead from the inbox, then come back here to generate the first intro or reply draft.</p>
              </div>
              <div className={styles.copyBlock}>
                <span>Fast demo</span>
                <p>Create a sample buyer lead and the studio will load presets, draft history, and editing tools automatically.</p>
              </div>
              <div className={styles.copyBlock}>
                <span>Bulk setup</span>
                <p>Open Command Center with an import prompt that explains the CSV columns and the safest first batch.</p>
              </div>
            </div>
            <div className={styles.rowActions}>
              <button type="button" className={styles.primaryButton} onClick={() => router.push('/leads')}>
                Add First Lead
              </button>
              <button type="button" className={styles.secondaryButton} onClick={() => void createSampleLead()} disabled={creatingSampleLead}>
                {creatingSampleLead ? 'Creating Sample Lead...' : 'Create Sample Lead'}
              </button>
            </div>
            <p className={styles.summaryDetail} style={{ marginTop: 0 }}>
              Need a batch import instead?{' '}
              <button type="button" className={styles.textButton} onClick={startCsvImportGuide}>
                Open Command Center for CSV guidance
              </button>
            </p>
          </section>
        ) : (
          <>
        <div className={styles.summaryRow}>
          <section className={styles.summaryCard}>
            <span className={styles.summaryLabel}>Selected lead</span>
            <strong className={styles.summaryValue}>{selectedLead?.name || 'Choose a lead'}</strong>
            <span className={styles.summaryDetail}>{selectedLead?.email || selectedLead?.phone || 'No contact channel on file'}</span>
          </section>
          <section className={styles.summaryCard}>
            <span className={styles.summaryLabel}>Studio mode</span>
            <strong className={styles.summaryValue}>{selectedMode.label}</strong>
            <span className={styles.summaryDetail}>{selectedMode.hint}</span>
          </section>
          <section className={styles.summaryCard}>
            <span className={styles.summaryLabel}>Available drafts</span>
            <strong className={styles.summaryValue}>{draftHistory.length}</strong>
            <span className={styles.summaryDetail}>Recent email drafts you can reuse or reopen.</span>
          </section>
        </div>

        <div className={styles.studioLayout}>
          <aside className={styles.studioRail}>
            <section className={styles.surfaceCard}>
              <div className={styles.panelHeaderCompact}>
                <div>
                  <span className={styles.panelEyebrow}>Lead queue</span>
                  <h2 className={styles.panelTitle}>Choose a lead</h2>
                </div>
                <div className={styles.panelDescription}>{filteredLeads.length} visible</div>
              </div>
              <div className={styles.searchWrap}>
                <label className={styles.searchLabel} htmlFor="lead-studio-search">Find lead</label>
                <input
                  id="lead-studio-search"
                  name="lead-studio-search"
                  autoComplete="off"
                  className={styles.textInput}
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search by name, email, address…"
                />
              </div>
              <div className={styles.modeTabs} role="tablist" aria-label="Lead studio queue presets">
                {[
                  { value: 'all', label: 'All leads' },
                  { value: 'reply_needed', label: 'Reply needed' },
                  { value: 'hot', label: 'Hot leads' },
                ].map((queue) => (
                  <button
                    key={queue.value}
                    type="button"
                    role="tab"
                    aria-selected={preferredQueue === queue.value}
                    className={preferredQueue === queue.value ? styles.modeTabActive : styles.modeTab}
                    onClick={() => setPreferredQueue(queue.value as 'all' | 'reply_needed' | 'hot')}
                  >
                    {queue.label}
                  </button>
                ))}
              </div>
              <div className={styles.queueList} style={{ marginTop: 12 }}>
                {filteredLeads.map((lead) => (
                  <article
                    key={lead.id}
                    className={`${styles.queueRow} ${selectedLeadId === lead.id ? styles.queueRowActive : ''}`}
                  >
                    <button type="button" className={styles.rowShell} onClick={() => void selectLead(lead.id)}>
                      <div className={styles.rowHeader}>
                        <div className={styles.rowTitleBlock}>
                          <h3 className={styles.rowTitle}>{lead.name}</h3>
                          <div className={styles.rowMeta}>{lead.email || lead.phone || 'No contact info yet'}</div>
                        </div>
                        <div className={styles.rowStatus}>
                          <span className={styles.historyKind}>{lead.stage.replaceAll('_', ' ')}</span>
                        </div>
                      </div>
                      <div className={styles.rowPreview}>{lead.latest_message_preview || lead.next_best_action || 'No recent conversation captured yet.'}</div>
                    </button>
                  </article>
                ))}
                {!filteredLeads.length ? (
                  <div className={styles.emptyState}>
                    <div>No leads match the current queue or search.</div>
                    <div className={styles.rowActions}>
                      <button
                        type="button"
                        className={styles.inlineGhostButton}
                        onClick={() => {
                          setSearch('');
                          setPreferredQueue('all');
                        }}
                      >
                        Clear filters
                      </button>
                    </div>
                  </div>
                ) : null}
              </div>
            </section>
          </aside>

          <main className={styles.studioMain}>
            <section className={styles.surfaceCard}>
              <div className={styles.panelHeaderCompact}>
                <div>
                  <span className={styles.panelEyebrow}>Draft builder</span>
                  <h2 className={styles.panelTitle}>{selectedMode.label}</h2>
                </div>
                <div className={styles.panelDescription}>Email-only v1 with the same Mail handoff already used across lead workflows.</div>
              </div>

              <div className={styles.builderOverview}>
                <div className={styles.copyBlock}>
                  <span>Preset cards</span>
                  <p>Start with a recommended pattern, then tune tone, goal, and final wording before opening Mail.</p>
                </div>
                {selectedLead ? (
                  <div className={styles.contextPills}>
                    <span className={styles.contextPill}>{selectedLead.stage.replaceAll('_', ' ')}</span>
                    <span className={styles.contextPill}>{selectedLead.heat_score}</span>
                    <span className={styles.contextPill}>{selectedLead.reply_needed ? 'reply needed' : 'nurture'}</span>
                  </div>
                ) : null}
              </div>

              <div className={styles.presetGrid}>
                  {presetCards.map((preset) => {
                    const active = draftType === preset.draftType && tone === preset.tone && goal === preset.goal;
                    return (
                      <button
                        key={preset.id}
                        type="button"
                        className={active ? styles.navButton + ' ' + styles.navButtonActive : styles.navButton}
                        onClick={() => {
                          setLastUsedPresetId(preset.id);
                          void logStudioEvent({
                            event_type: 'preset_selected',
                            preset_id: preset.id,
                            draft_kind: preset.draftType,
                            tone: preset.tone,
                            metadata: { source: preset.aiInformed ? 'ai-preset-card' : 'heuristic-preset-card' },
                          });
                          setDraftType(preset.draftType);
                          setTone(preset.tone);
                          setGoal(preset.goal);
                        }}
                      >
                        <div className={styles.navCopy}>
                          <span className={styles.historyKind}>{lastUsedPresetId === preset.id ? 'Last used' : preset.badge}</span>
                          {preset.aiInformed ? <span className={styles.historyKind}>AI-informed</span> : null}
                          <strong className={styles.navLabel}>{preset.label}</strong>
                          <span className={styles.navHint}>{preset.description}</span>
                          <span className={styles.rowPreview}>{preset.previewSubject}</span>
                          <span className={styles.navHint}>{preset.previewBody}</span>
                          {preset.reason ? <span className={styles.navHint}>{preset.reason}</span> : null}
                        </div>
                        <span className={styles.navCount}>{preset.tone.slice(0, 1).toUpperCase()}</span>
                      </button>
                    );
                  })}
              </div>

              {loadingLead ? <div className={styles.emptyState}>Loading lead context…</div> : null}
              {!loadingLead && !selectedLead ? <div className={styles.emptyState}>Select a lead to start drafting.</div> : null}

              {selectedLead ? (
                <div className={styles.formStack}>
                  <div className={styles.studioFields}>
                    <div className={styles.searchWrap}>
                      <label className={styles.searchLabel} htmlFor="draft-subject">Subject</label>
                      <input id="draft-subject" name="draft-subject" autoComplete="off" className={styles.textInput} value={subject} onChange={(event) => setSubject(event.target.value)} />
                    </div>
                    <div className={styles.searchWrap}>
                      <label className={styles.searchLabel} htmlFor="draft-tone">Tone</label>
                      <select id="draft-tone" name="draft-tone" className={styles.textInput} value={tone} onChange={(event) => setTone(event.target.value as StudioTone)}>
                        {toneOptions.map((option) => (
                          <option key={option.value} value={option.value}>{option.label}</option>
                        ))}
                      </select>
                    </div>
                  </div>
                  <div className={styles.copyBlock}>
                    <span>Tone profile</span>
                    <p>{toneOptions.find((option) => option.value === tone)?.description || 'Clear and adaptable.'}</p>
                  </div>
                  <div className={styles.searchWrap}>
                    <label className={styles.searchLabel} htmlFor="draft-goal">Draft goal</label>
                    <input id="draft-goal" name="draft-goal" autoComplete="off" className={styles.textInput} value={goal} onChange={(event) => setGoal(event.target.value)} placeholder="What this draft should accomplish…" />
                  </div>
                  <div className={styles.searchWrap}>
                    <label className={styles.searchLabel} htmlFor="draft-instructions">Extra instructions</label>
                    <textarea id="draft-instructions" name="draft-instructions" className={styles.studioTextarea} value={extraInstructions} onChange={(event) => setExtraInstructions(event.target.value)} />
                  </div>
                  <div className={styles.searchWrap}>
                    <label className={styles.searchLabel} htmlFor="draft-body">Body</label>
                    <textarea id="draft-body" name="draft-body" className={styles.studioTextarea} value={body} onChange={(event) => setBody(event.target.value)} />
                  </div>
                  <div className={styles.copyBlock}>
                    <span>What happens next</span>
                    <p>Generate a fresh draft, save revisions back to the lead, or jump straight into the mail composer when you are ready to send.</p>
                  </div>
                  <div className={styles.rowActions}>
                    <button type="button" className={styles.primaryButton} onClick={() => void generateDraft()} disabled={working || !selectedLead}>
                      {working ? 'Generating…' : 'Generate draft'}
                    </button>
                    <button type="button" className={styles.secondaryButton} onClick={() => void generateDraft(true)} disabled={working || !selectedLead || !selectedLead.email}>
                      Generate + open mail
                    </button>
                    <button type="button" className={styles.secondaryButton} onClick={() => void saveEditedDraft()} disabled={working || !activeDraftId || !body.trim()}>
                      Save edits to lead
                    </button>
                    <button type="button" className={styles.secondaryButton} onClick={() => void openInMailComposer()} disabled={!selectedLead.email || !body.trim()}>
                      Open in mail composer
                    </button>
                    <button
                      type="button"
                      className={styles.secondaryButton}
                      onClick={() => navigator.clipboard?.writeText(body)}
                      disabled={!body.trim()}
                    >
                      Copy draft
                    </button>
                  </div>
                </div>
              ) : null}
            </section>
          </main>

          <aside className={styles.studioPreviewRail}>
            <section className={styles.surfaceCard}>
              <div className={styles.panelHeaderCompact}>
                <div>
                  <span className={styles.panelEyebrow}>Lead context</span>
                  <h2 className={styles.panelTitle}>Snapshot</h2>
                </div>
              </div>
              <div className={styles.copyBlock}>
                <span>Context</span>
                <p>{buildLeadSnapshot(selectedLead)}</p>
              </div>
              <div className={styles.detailFactGrid}>
                <div className={styles.factCard}>
                  <span className={styles.factLabel}>Stage</span>
                  <strong>{selectedLead?.stage?.replaceAll('_', ' ') || '—'}</strong>
                </div>
                <div className={styles.factCard}>
                  <span className={styles.factLabel}>Heat</span>
                  <strong>{selectedLead?.heat_score || '—'}</strong>
                </div>
                <div className={styles.factCard}>
                  <span className={styles.factLabel}>Next action</span>
                  <strong>{selectedLead?.next_best_action || 'None suggested'}</strong>
                </div>
                <div className={styles.factCard}>
                  <span className={styles.factLabel}>Follow-up due</span>
                  <strong>{formatDate(selectedLead?.next_follow_up_at)}</strong>
                </div>
              </div>
            </section>

            <section className={styles.surfaceCard}>
              <div className={styles.panelHeaderCompact}>
                <div>
                  <span className={styles.panelEyebrow}>Saved drafts</span>
                  <h2 className={styles.panelTitle}>Existing email history</h2>
                </div>
                <div className={styles.panelDescription}>{draftHistory.length} saved</div>
              </div>
              <div className={styles.sideList}>
                {draftHistory.length ? (
                  visibleDraftHistory.map((draft) => (
                    <article key={draft.id} className={styles.miniCard}>
                      <div className={styles.miniCardHeader}>
                        <div>
                          <div className={styles.studioHeadline}>{draft.title}</div>
                          <div className={styles.watchMeta}>{formatDate(draft.updatedAt)}</div>
                        </div>
                        <span className={styles.historyKind}>{draft.status}</span>
                      </div>
                      <div className={styles.rowPreview}>{draft.body}</div>
                      <div className={styles.miniCardActions}>
                        <button
                          type="button"
                          className={styles.inlineGhostButton}
                          onClick={() => {
                            setActiveDraftId(draft.id);
                            setDraftType(draft.type);
                            setSubject(draft.subject);
                            setBody(draft.body);
                            setTone((String(draft.tone || 'professional').toLowerCase()) as StudioTone);
                            setGoal(String(draft.metadata?.goal || ''));
                            setExtraInstructions(String(draft.metadata?.extra_instructions || ''));
                          }}
                        >
                          Load into editor
                        </button>
                      </div>
                    </article>
                  ))
                ) : (
                  <div className={styles.emptyState}>No saved email drafts on this lead yet.</div>
                )}
              </div>
            </section>

            <section className={styles.surfaceCard}>
              <div className={styles.panelHeaderCompact}>
                <div>
                  <span className={styles.panelEyebrow}>Preset leaderboard</span>
                  <h2 className={styles.panelTitle}>Best-performing presets</h2>
                  {leaderboardHighlights.length ? (
                    <div className={styles.watchMeta}>{leaderboardHighlights.join(' · ')}</div>
                  ) : null}
                </div>
                <div className={styles.metricsControls}>
                  <button type="button" className={styles.secondaryButton} onClick={() => void refreshPresetSuggestionsWithAi()} disabled={!selectedLead || refreshingPresets}>
                    {refreshingPresets ? 'Refreshing AI…' : 'Refresh preset suggestions with AI'}
                  </button>
                  <div className={styles.searchWrap}>
                    <label className={styles.searchLabel} htmlFor="leaderboard-sort">Sort by</label>
                    <select id="leaderboard-sort" className={styles.textInput} value={leaderboardSort} onChange={(event) => setLeaderboardSort(event.target.value as LeaderboardSort)}>
                      <option value="sent_rate">Sent rate</option>
                      <option value="mail_open_rate">Mail-open rate</option>
                      <option value="sent_count">Total sends</option>
                    </select>
                  </div>
                </div>
              </div>
              <div className={styles.sideList}>
                {rankedGlobalMetrics.length ? rankedGlobalMetrics.slice(0, 2).map((metric, index) => (
                  <article key={metric.preset_id} className={styles.miniCard}>
                    <div className={styles.miniCardHeader}>
                      <div>
                        <div className={styles.studioHeadline}>#{index + 1} · {formatPresetLabel(metric.preset_id)}</div>
                        <div className={styles.watchMeta}>{metric.lead_count} leads · {metric.selected_count} selections</div>
                      </div>
                      <span className={styles.historyKind}>{Math.round(metric.sent_rate * 100)}% sent</span>
                    </div>
                    <div className={styles.detailFactGrid}>
                      <div className={styles.factCard}>
                        <span className={styles.factLabel}>Mail open</span>
                        <strong>{Math.round(metric.mail_open_rate * 100)}%</strong>
                      </div>
                      <div className={styles.factCard}>
                        <span className={styles.factLabel}>Generated</span>
                        <strong>{metric.generated_count}</strong>
                      </div>
                      <div className={styles.factCard}>
                        <span className={styles.factLabel}>Edited</span>
                        <strong>{metric.edited_saved_count}</strong>
                      </div>
                      <div className={styles.factCard}>
                        <span className={styles.factLabel}>Sent</span>
                        <strong>{metric.sent_count}</strong>
                      </div>
                    </div>
                  </article>
                )) : <div className={styles.emptyState}>No preset performance data yet.</div>}
              </div>
            </section>
          </aside>
        </div>
          </>
        )}
      </div>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
    </>
  );
}
