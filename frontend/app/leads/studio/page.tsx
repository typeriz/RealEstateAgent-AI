'use client';

import Link from 'next/link';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { persistPendingAssistantContext } from '@/lib/assistantContext';
import { consumeAssistantWorkflow, persistAssistantWorkflow } from '@/lib/assistantWorkflow';
import { formatDateTimeValue, useClientLocale } from '@/lib/locale';
import type { GeneratedMessage, LeadDetail, LeadStudioPresetSuggestion, LeadSummary } from '@/types/dashboard';

import baseStyles from '../../workspace/page.module.css';
import studioStyles from './page.module.css';

const styles = { ...baseStyles, ...studioStyles };

const STUDIO_PREFS_KEY = 'lead-studio-preferences';

type StudioDraftType = 'new_lead_intro' | 'right_to_represent' | 'simple_reply';
type StudioTone = 'professional' | 'friendly' | 'urgent' | 'luxury';

type DraftRecord = {
  id: string;
  type: StudioDraftType;
  subject: string;
  body: string;
  status: string;
  updatedAt: string;
  tone?: string | null;
  metadata?: Record<string, unknown> | null;
};

type StudioPreset = {
  id: string;
  badge: string;
  label: string;
  description: string;
  draftType: StudioDraftType;
  tone: StudioTone;
  goal: string;
  previewSubject: string;
  previewBody: string;
  reason?: string;
  aiInformed?: boolean;
};

type StoredStudioPrefs = Partial<{ tone: StudioTone; draftType: StudioDraftType }>;

const draftTypeMeta: Record<StudioDraftType, { label: string; hint: string }> = {
  new_lead_intro: {
    label: 'New intro',
    hint: 'A clean first-touch email that introduces the agent and opens the conversation clearly.',
  },
  right_to_represent: {
    label: 'Representation pitch',
    hint: 'A consultative email that explains how representation protects the client through search, negotiation, and close.',
  },
  simple_reply: {
    label: 'Fast reply',
    hint: 'A concise, momentum-building response grounded in the latest lead context.',
  },
};

const toneOptions: Array<{ value: StudioTone; label: string; description: string }> = [
  { value: 'professional', label: 'Professional', description: 'Clear, steady, and credible.' },
  { value: 'friendly', label: 'Friendly', description: 'Warm and conversational without losing structure.' },
  { value: 'urgent', label: 'Urgent', description: 'High momentum with clear next-step pressure.' },
  { value: 'luxury', label: 'Luxury', description: 'High-touch, polished, and premium in tone.' },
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

function normalizeDraftType(value: string | null | undefined): StudioDraftType {
  if (value === 'right_to_represent' || value === 'simple_reply' || value === 'new_lead_intro') return value;
  return 'new_lead_intro';
}

function normalizeStudioTone(value: string | null | undefined): StudioTone {
  if (value === 'friendly' || value === 'urgent' || value === 'luxury' || value === 'professional') return value;
  return 'professional';
}

function loadStoredStudioPrefs(): StoredStudioPrefs {
  if (typeof window === 'undefined') return {};
  try {
    const raw = window.localStorage.getItem(STUDIO_PREFS_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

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

function formatDate(value: string | null | undefined, locale: string) {
  if (!value) return 'Just now';
  return formatDateTimeValue(value, locale, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }) || 'Just now';
}

function buildLeadSnapshot(lead: LeadSummary | LeadDetail | null) {
  if (!lead) return 'Select a lead to load context.';
  const parts = [
    lead.property_address || 'No property address recorded yet.',
    lead.ai_summary || lead.latest_message_preview || 'No AI summary yet.',
  ];

  return parts.join(' · ');
}

function buildPresetCards(lead: LeadSummary | LeadDetail | null): StudioPreset[] {
  const name = lead?.name || 'this lead';
  return [
    {
      id: 'fast-reply',
      badge: lead?.reply_needed ? 'Recommended' : 'Fast path',
      label: 'Fast reply',
      description: `Quick response draft for ${name} with momentum built in.`,
      draftType: 'simple_reply',
      tone: lead?.heat_score === 'hot' ? 'urgent' : 'friendly',
      goal: 'Answer the lead naturally and move the conversation forward.',
      previewSubject: `Reply to ${name}`,
      previewBody: `Hi ${name}, I wanted to reply quickly and keep the next step moving.`,
      reason: 'Best when there is clear reply pressure and you want to reduce friction.',
    },
    {
      id: 'new-intro',
      badge: lead?.stage === 'new' ? 'New lead' : 'Fresh touch',
      label: 'New intro',
      description: `Clean first-touch email for ${name}.`,
      draftType: 'new_lead_intro',
      tone: lead?.stage === 'new' ? 'friendly' : 'professional',
      goal: 'Make a strong first impression and invite a reply.',
      previewSubject: `Introduction for ${name}`,
      previewBody: `Hi ${name}, thanks for reaching out — I wanted to introduce myself and help with the next step.`,
      reason: 'Best when you want the page to start from a calm, high-clarity introduction.',
    },
    {
      id: 'representation',
      badge: lead?.heat_score === 'hot' ? 'High-conviction' : 'Strategic',
      label: 'Representation pitch',
      description: 'Frame how you guide the client through search, negotiation, and close.',
      draftType: 'right_to_represent',
      tone: lead?.heat_score === 'hot' ? 'luxury' : 'professional',
      goal: 'Explain representation clearly and build confidence.',
      previewSubject: 'How I can represent you through the process',
      previewBody: 'I can help frame search strategy, negotiation support, and the decisions that protect the client through closing.',
      reason: 'Best when the lead needs confidence in your process and point of view.',
    },
  ];
}

function deriveToneForType(lead: LeadSummary | LeadDetail, draftType: StudioDraftType): StudioTone {
  if (draftType === 'simple_reply') return lead.heat_score === 'hot' ? 'urgent' : 'friendly';
  if (draftType === 'right_to_represent') return lead.heat_score === 'hot' ? 'luxury' : 'professional';
  return lead.stage === 'new' ? 'friendly' : 'professional';
}

function buildDraftTemplate(lead: LeadSummary | LeadDetail, draftType: StudioDraftType) {
  if (draftType === 'right_to_represent') {
    return {
      subject: `Representation options for ${lead.name}`,
      body: `Hi ${lead.name},\n\nI wanted to outline how I represent clients through the search, negotiation, and closing process so you know exactly what support looks like.\n\nBest,\nYour agent`,
      tone: deriveToneForType(lead, draftType),
      goal: 'Explain representation clearly and build confidence.',
    };
  }
  if (draftType === 'simple_reply') {
    return {
      subject: `Reply to ${lead.name}`,
      body: `Hi ${lead.name},\n\nThanks for the note. I wanted to follow up on ${lead.property_address || 'your inquiry'} and keep things moving.\n\nBest,\nYour agent`,
      tone: deriveToneForType(lead, draftType),
      goal: 'Answer the lead naturally and move the conversation forward.',
    };
  }
  return {
    subject: `Introduction for ${lead.name}`,
    body: `Hi ${lead.name},\n\nThanks for reaching out about ${lead.property_address || 'your search'}. I wanted to introduce myself and help you take the next step.\n\nBest,\nYour agent`,
    tone: deriveToneForType(lead, draftType),
    goal: 'Make a strong first impression and invite a reply.',
  };
}

export default function LeadStudioPage() {
  const router = useRouter();
  const locale = useClientLocale();
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [selectedLeadId, setSelectedLeadId] = useState<number | null>(null);
  const [selectedLead, setSelectedLead] = useState<LeadDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingLead, setLoadingLead] = useState(false);
  const [leadPickerOpen, setLeadPickerOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [draftType, setDraftType] = useState<StudioDraftType>('new_lead_intro');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [tone, setTone] = useState<StudioTone>('friendly');
  const [goal, setGoal] = useState('');
  const [extraInstructions, setExtraInstructions] = useState('');
  const [working, setWorking] = useState(false);
  const [activeDraftId, setActiveDraftId] = useState<string | null>(null);
  const [lastUsedPresetId, setLastUsedPresetId] = useState<string | null>(null);
  const [backendPresets, setBackendPresets] = useState<LeadStudioPresetSuggestion[]>([]);
  const [refreshingPresets, setRefreshingPresets] = useState(false);
  const [creatingSampleLead, setCreatingSampleLead] = useState(false);
  const [contextOpen, setContextOpen] = useState(false);
  const [savedDraftsOpen, setSavedDraftsOpen] = useState(false);
  const didInitialLoadRef = useRef(false);

  const filteredLeads = useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) return leads;
    return leads.filter((lead) => {
      const haystack = `${lead.name} ${lead.email || ''} ${lead.phone || ''} ${lead.property_address || ''} ${lead.notes || ''}`.toLowerCase();
      return haystack.includes(needle);
    });
  }, [leads, search]);

  const draftHistory = useMemo<DraftRecord[]>(() => {
    if (!selectedLead) return [];
    return (selectedLead.followup_drafts || [])
      .filter((draft) => (draft.channel || 'email').toLowerCase() === 'email')
      .map((draft: GeneratedMessage) => ({
        id: draft.id,
        type: toDraftType(draft.template, draft.subject, draft.metadata || null),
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

  const presetCards = useMemo<StudioPreset[]>(() => {
    if (backendPresets.length) {
      return backendPresets.map((preset) => ({
        id: preset.id,
        badge: preset.badge,
        label: preset.label,
        description: preset.description,
        draftType: preset.draft_kind,
        tone: preset.tone,
        goal: preset.goal,
        previewSubject: preset.preview_subject,
        previewBody: preset.preview_body,
        reason: preset.reason,
        aiInformed: preset.ai_informed,
      }));
    }
    return buildPresetCards(selectedLead);
  }, [backendPresets, selectedLead]);

  const selectedDraftMeta = draftTypeMeta[draftType];
  const hasNoLeads = leads.length === 0;
  const canOpenInMail = Boolean(selectedLead?.email && body.trim());

  function applyDraftTemplate(
    lead: LeadSummary | LeadDetail,
    nextDraftType: StudioDraftType,
    overrides?: Partial<{ tone: StudioTone; goal: string; subject: string; body: string; extraInstructions: string; activeDraftId: string | null }>,
  ) {
    const template = buildDraftTemplate(lead, nextDraftType);
    setDraftType(nextDraftType);
    setTone(overrides?.tone ?? template.tone);
    setGoal(overrides?.goal ?? template.goal);
    setSubject(overrides?.subject ?? template.subject);
    setBody(overrides?.body ?? template.body);
    setExtraInstructions(overrides?.extraInstructions ?? '');
    setActiveDraftId(overrides?.activeDraftId ?? null);
  }

  async function refreshSelectedLead(leadId: number) {
    const [detail, presets] = await Promise.all([
      fetchJson<LeadDetail>(`/leads/${leadId}`),
      fetchJson<LeadStudioPresetSuggestion[]>(`/leads/${leadId}/studio-presets`).catch(() => []),
    ]);
    setSelectedLead(detail);
    setBackendPresets(Array.isArray(presets) ? presets : []);
    return detail;
  }

  useEffect(() => {
    if (didInitialLoadRef.current) return;
    didInitialLoadRef.current = true;

    async function load() {
      setLoading(true);
      try {
        const workflow = consumeAssistantWorkflow();
        const storedPrefs = loadStoredStudioPrefs();
        const leadList = await fetchJson<LeadSummary[]>('/leads');
        setLeads(leadList);

        const workflowLeadId =
          workflow?.type === 'lead.message' || workflow?.type === 'lead.note'
            ? workflow.lead_id || null
            : null;
        const initialLeadId = workflowLeadId || leadList[0]?.id || null;
        setSelectedLeadId(initialLeadId);

        if (initialLeadId) {
          setLoadingLead(true);
          const detail = await refreshSelectedLead(initialLeadId);
          const initialDraftType = workflow?.type === 'lead.message'
            ? 'simple_reply'
            : normalizeDraftType(storedPrefs.draftType);
          const initialTemplate = buildDraftTemplate(detail, initialDraftType);
          applyDraftTemplate(detail, initialDraftType, {
            tone:
              workflow?.type === 'lead.message'
                ? deriveToneForType(detail, 'simple_reply')
                : storedPrefs.tone
                  ? normalizeStudioTone(storedPrefs.tone)
                  : initialTemplate.tone,
            subject: workflow?.type === 'lead.message' ? workflow.subject || initialTemplate.subject : initialTemplate.subject,
            body: workflow?.type === 'lead.message' ? workflow.body || initialTemplate.body : initialTemplate.body,
            goal: initialTemplate.goal,
          });
        }
      } catch (error) {
        notifyError(error instanceof Error ? error.message : 'Unable to load Lead Studio.');
      } finally {
        setLoading(false);
        setLoadingLead(false);
      }
    }

    void load();
  }, [notifyError]);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    window.localStorage.setItem(
      STUDIO_PREFS_KEY,
      JSON.stringify({
        draftType,
        tone,
      }),
    );
  }, [draftType, tone]);

  async function selectLead(leadId: number) {
    setSelectedLeadId(leadId);
    setLoadingLead(true);
    try {
      const detail = await refreshSelectedLead(leadId);
      applyDraftTemplate(detail, draftType, { tone });
      setLeadPickerOpen(false);
      setSearch('');
      setContextOpen(false);
      setSavedDraftsOpen(false);
      setLastUsedPresetId(null);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to load lead details.');
    } finally {
      setLoadingLead(false);
    }
  }

  async function createSampleLead() {
    setCreatingSampleLead(true);
    try {
      const created = await sendJson<LeadDetail>('/leads/intake', {
        source: 'manual',
        sequence_template_id: null,
        payload: sampleLeadPayload,
      });
      const leadList = await fetchJson<LeadSummary[]>('/leads');
      setLeads(leadList);
      setSelectedLeadId(created.id);
      setLoadingLead(true);
      const detail = await refreshSelectedLead(created.id);
      applyDraftTemplate(detail, 'new_lead_intro');
      setLeadPickerOpen(false);
      setContextOpen(false);
      setSavedDraftsOpen(false);
      setLastUsedPresetId(null);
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
      // analytics should not block drafting
    }
  }

  async function generateDraft() {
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
      notifySuccess('Draft generated and saved to follow-up drafts.');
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
      notifySuccess('Draft edits saved back to the lead.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to save draft edits.');
    } finally {
      setWorking(false);
    }
  }

  async function openInMailComposer() {
    if (!selectedLead || !body.trim()) return;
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

  async function copyDraft() {
    if (!body.trim()) return;
    if (typeof navigator === 'undefined' || !navigator.clipboard?.writeText) {
      notifyError('Clipboard is not available in this browser.');
      return;
    }
    try {
      await navigator.clipboard.writeText(body);
      notifySuccess('Draft copied.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to copy the draft.');
    }
  }

  function loadSavedDraftIntoEditor(draft: DraftRecord) {
    const fallbackGoal = selectedLead ? buildDraftTemplate(selectedLead, draft.type).goal : '';
    const metadataGoal = typeof draft.metadata?.goal === 'string' ? draft.metadata.goal : '';
    const metadataInstructions = typeof draft.metadata?.extra_instructions === 'string' ? draft.metadata.extra_instructions : '';

    setActiveDraftId(draft.id);
    setDraftType(draft.type);
    setSubject(draft.subject);
    setBody(draft.body);
    setTone(normalizeStudioTone(draft.tone));
    setGoal(metadataGoal || fallbackGoal);
    setExtraInstructions(metadataInstructions);
  }

  if (loading) {
    return (
      <div className={styles.page}>
        <div className={styles.state}>Loading Lead Studio…</div>
      </div>
    );
  }

  return (
    <>
      <div className={styles.page}>
        <section className={styles.topBar}>
          <div className={styles.titleBlock}>
            <span className={styles.eyebrow}>Lead communications</span>
            <h1 className={styles.title}>Lead Studio</h1>
            <p className={styles.subtitle}>
              Pick a lead, choose a draft pattern, and shape the email inline before handing it off to Mail.
            </p>
          </div>
          <div className={styles.toolbarActions}>
            <Link href="/leads" className={styles.secondaryLink}>
              Back to leads
            </Link>
          </div>
        </section>

        {hasNoLeads ? (
          <section className={`${styles.surfaceCard} ${styles.onboardingCard}`}>
            <div className={styles.onboardingCopy}>
              <span className={styles.panelEyebrow}>First run</span>
              <h2 className={styles.panelTitle}>Set up Lead Studio</h2>
              <p className={styles.subtitle}>
                Add one lead and the studio becomes a simple drafting tool for intros, replies, and representation follow-up.
              </p>
            </div>
            <div className={styles.onboardingActions}>
              <button type="button" className={styles.primaryButton} onClick={() => router.push('/leads')}>
                Add First Lead
              </button>
              <button type="button" className={styles.secondaryButton} onClick={() => void createSampleLead()} disabled={creatingSampleLead}>
                {creatingSampleLead ? 'Creating Sample Lead…' : 'Create Sample Lead'}
              </button>
            </div>
            <p className={styles.onboardingNote}>
              Need a batch import instead?{' '}
              <button type="button" className={styles.textButton} onClick={startCsvImportGuide}>
                Open Assistant for CSV guidance
              </button>
            </p>
          </section>
        ) : (
          <div className={styles.studioCanvas}>
            <section className={`${styles.surfaceCard} ${styles.leadCard}`}>
              <div className={styles.leadCardHeader}>
                <div className={styles.leadCopy}>
                  <span className={styles.panelEyebrow}>Active lead</span>
                  <h2 className={styles.activeLeadName}>{selectedLead?.name || 'Choose a lead'}</h2>
                  <p className={styles.leadSummary}>
                    {selectedLead?.email || selectedLead?.phone || 'No contact channel on file'}
                  </p>
                  <p className={styles.leadSnapshot}>{buildLeadSnapshot(selectedLead)}</p>
                </div>
                <div className={styles.leadActions}>
                  <button
                    type="button"
                    className={styles.secondaryButton}
                    aria-expanded={leadPickerOpen}
                    onClick={() => setLeadPickerOpen((current) => !current)}
                  >
                    Choose lead
                  </button>
                </div>
              </div>

              {selectedLead ? (
                <div className={styles.leadPills}>
                  <span className={styles.contextPill}>{selectedLead.stage.replaceAll('_', ' ')}</span>
                  <span className={styles.contextPill}>{selectedLead.heat_score}</span>
                  <span className={styles.contextPill}>{selectedLead.reply_needed ? 'Reply needed' : 'Nurture'}</span>
                </div>
              ) : null}

              {leadPickerOpen ? (
                <div className={styles.leadPickerPanel}>
                  <div className={styles.searchWrap}>
                    <label className={styles.searchLabel} htmlFor="lead-picker-search">
                      Find a lead
                    </label>
                    <input
                      id="lead-picker-search"
                      name="lead-picker-search"
                      autoComplete="off"
                      className={styles.textInput}
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="Search by name, email, or address…"
                    />
                  </div>
                  <div className={styles.leadOptionList}>
                    {filteredLeads.map((lead) => (
                      <button
                        key={lead.id}
                        type="button"
                        className={selectedLeadId === lead.id ? `${styles.leadOption} ${styles.leadOptionActive}` : styles.leadOption}
                        onClick={() => void selectLead(lead.id)}
                      >
                        <div className={styles.leadOptionHeader}>
                          <strong>{lead.name}</strong>
                          <span className={styles.historyKind}>{lead.stage.replaceAll('_', ' ')}</span>
                        </div>
                        <div className={styles.leadOptionMeta}>{lead.email || lead.phone || 'No contact info yet'}</div>
                        <div className={styles.leadOptionPreview}>
                          {lead.latest_message_preview || lead.next_best_action || 'No recent context captured yet.'}
                        </div>
                      </button>
                    ))}
                    {!filteredLeads.length ? (
                      <div className={styles.emptyState}>No leads match the current search.</div>
                    ) : null}
                  </div>
                </div>
              ) : null}
            </section>

            <section className={styles.surfaceCard}>
              <div className={styles.panelHeaderCompact}>
                <div>
                  <span className={styles.panelEyebrow}>Starting point</span>
                  <h2 className={styles.panelTitle}>Choose a draft pattern</h2>
                  <p className={styles.sectionDescription}>
                    Presets give the studio a clear starting direction without forcing the user through extra setup steps.
                  </p>
                </div>
                <div className={styles.panelHeaderActions}>
                  <button
                    type="button"
                    className={styles.secondaryButton}
                    onClick={() => void refreshPresetSuggestionsWithAi()}
                    disabled={!selectedLead || refreshingPresets}
                  >
                    {refreshingPresets ? 'Refreshing…' : 'Refresh with AI'}
                  </button>
                </div>
              </div>

              <div className={styles.presetGrid}>
                {presetCards.map((preset) => {
                  const isActive = draftType === preset.draftType;
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      aria-label={preset.label}
                      aria-pressed={isActive}
                      className={isActive ? `${styles.presetButton} ${styles.presetButtonActive}` : styles.presetButton}
                      onClick={() => {
                        if (!selectedLead) return;
                        setLastUsedPresetId(preset.id);
                        void logStudioEvent({
                          event_type: 'preset_selected',
                          preset_id: preset.id,
                          draft_kind: preset.draftType,
                          tone: preset.tone,
                          metadata: { source: preset.aiInformed ? 'ai-preset-card' : 'heuristic-preset-card' },
                        });
                        applyDraftTemplate(selectedLead, preset.draftType, {
                          tone: preset.tone,
                          goal: preset.goal,
                        });
                      }}
                    >
                      <div className={styles.presetBadgeRow}>
                        <span className={styles.historyKind}>{lastUsedPresetId === preset.id ? 'Selected' : preset.badge}</span>
                        {preset.aiInformed ? <span className={styles.historyKind}>AI</span> : null}
                      </div>
                      <strong className={styles.presetTitle}>{preset.label}</strong>
                      <span className={styles.presetDescription}>{preset.description}</span>
                      <span className={styles.presetPreview}>{preset.previewSubject}</span>
                      <span className={styles.presetReason}>{preset.reason}</span>
                    </button>
                  );
                })}
              </div>
            </section>

            <section className={styles.surfaceCard}>
              <div className={styles.panelHeaderCompact}>
                <div>
                  <span className={styles.panelEyebrow}>Draft canvas</span>
                  <h2 className={styles.panelTitle}>{selectedDraftMeta.label}</h2>
                  <p className={styles.sectionDescription}>{selectedDraftMeta.hint}</p>
                </div>
                {loadingLead ? <div className={styles.historyKind}>Loading lead…</div> : null}
              </div>

              <div className={styles.configGrid}>
                <div className={styles.searchWrap}>
                  <label className={styles.searchLabel} htmlFor="draft-tone">
                    Tone
                  </label>
                  <select
                    id="draft-tone"
                    name="draft-tone"
                    className={styles.textInput}
                    value={tone}
                    onChange={(event) => setTone(event.target.value as StudioTone)}
                  >
                    {toneOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className={styles.searchWrap}>
                  <label className={styles.searchLabel} htmlFor="draft-goal">
                    Draft goal
                  </label>
                  <input
                    id="draft-goal"
                    name="draft-goal"
                    autoComplete="off"
                    aria-describedby="draft-goal-help"
                    className={styles.textInput}
                    value={goal}
                    onChange={(event) => setGoal(event.target.value)}
                    placeholder="What this draft should accomplish…"
                  />
                  <p id="draft-goal-help" className={styles.fieldHint}>
                    Draft goal guides generation and won't be pasted into the email.
                  </p>
                </div>
              </div>

              <div className={styles.toneNote}>
                <span className={styles.factLabel}>Tone profile</span>
                <p>{toneOptions.find((option) => option.value === tone)?.description || 'Clear and adaptable.'}</p>
              </div>

              <div className={styles.formStack}>
                <div className={styles.searchWrap}>
                  <label className={styles.searchLabel} htmlFor="draft-instructions">
                    Extra instructions
                  </label>
                  <textarea
                    id="draft-instructions"
                    name="draft-instructions"
                    className={styles.studioTextarea}
                    value={extraInstructions}
                    onChange={(event) => setExtraInstructions(event.target.value)}
                    placeholder="Optional guardrails or context to shape the draft."
                  />
                </div>

                <div className={styles.searchWrap}>
                  <label className={styles.searchLabel} htmlFor="draft-subject">
                    Subject
                  </label>
                  <input
                    id="draft-subject"
                    name="draft-subject"
                    autoComplete="off"
                    className={styles.textInput}
                    value={subject}
                    onChange={(event) => setSubject(event.target.value)}
                  />
                </div>

                <div className={styles.searchWrap}>
                  <label className={styles.searchLabel} htmlFor="draft-body">
                    Body
                  </label>
                  <textarea
                    id="draft-body"
                    name="draft-body"
                    className={`${styles.studioTextarea} ${styles.editorBody}`}
                    value={body}
                    onChange={(event) => setBody(event.target.value)}
                  />
                </div>
              </div>

              <div className={styles.primaryActions}>
                <button type="button" className={styles.primaryButton} onClick={() => void generateDraft()} disabled={working || !selectedLead}>
                  {working ? 'Generating…' : 'Generate draft'}
                </button>
                <button type="button" className={styles.secondaryButton} onClick={() => void openInMailComposer()} disabled={working || !canOpenInMail}>
                  Open in Mail
                </button>
                <button type="button" className={styles.secondaryButton} onClick={() => void saveEditedDraft()} disabled={working || !activeDraftId || !body.trim()}>
                  Save edits to lead
                </button>
              </div>

              <div className={styles.utilityRow}>
                <span className={styles.utilityCopy}>
                  {activeDraftId ? 'Editing a saved draft inside the studio.' : 'Draft here first, then use Mail only when the message is ready to send.'}
                </span>
                <button type="button" className={styles.textButton} onClick={() => void copyDraft()} disabled={!body.trim()}>
                  Copy draft
                </button>
              </div>
            </section>

            <section className={styles.surfaceCard}>
              <button
                type="button"
                className={styles.collapseToggle}
                aria-expanded={contextOpen}
                onClick={() => setContextOpen((current) => !current)}
              >
                {contextOpen ? 'Hide lead context' : 'Show lead context'}
              </button>

              {contextOpen ? (
                <div className={styles.collapsibleContent}>
                  <div className={styles.copyBlock}>
                    <span>Snapshot</span>
                    <p>{buildLeadSnapshot(selectedLead)}</p>
                  </div>
                  <div className={styles.copyBlock}>
                    <span>Internal note</span>
                    <p>{selectedLead?.notes || 'No internal notes saved yet.'}</p>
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
                    <strong>{formatDate(selectedLead?.next_follow_up_at, locale)}</strong>
                    </div>
                  </div>
                </div>
              ) : null}
            </section>

            <section className={styles.surfaceCard}>
              <button
                type="button"
                className={styles.collapseToggle}
                aria-expanded={savedDraftsOpen}
                onClick={() => setSavedDraftsOpen((current) => !current)}
              >
                {savedDraftsOpen ? 'Hide saved drafts' : 'Show saved drafts'}
              </button>

              {savedDraftsOpen ? (
                <div className={styles.collapsibleContent}>
                  {draftHistory.length ? (
                    <div className={styles.historyList}>
                      {draftHistory.map((draft) => (
                        <article key={draft.id} className={styles.historyCard}>
                          <div className={styles.historyHeader}>
                            <div>
                              <strong>{draft.subject || 'Untitled draft'}</strong>
                              <div className={styles.historyMeta}>{formatDate(draft.updatedAt, locale)}</div>
                            </div>
                            <span className={styles.historyKind}>{draft.status}</span>
                          </div>
                          <div className={styles.historyBody}>{draft.body}</div>
                          <div className={styles.historyActions}>
                            <button
                              type="button"
                              className={styles.inlineGhostButton}
                              onClick={() => loadSavedDraftIntoEditor(draft)}
                            >
                              Load into editor
                            </button>
                          </div>
                        </article>
                      ))}
                    </div>
                  ) : (
                    <div className={styles.emptyState}>No saved email drafts on this lead yet.</div>
                  )}
                </div>
              ) : null}
            </section>
          </div>
        )}
      </div>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
    </>
  );
}
