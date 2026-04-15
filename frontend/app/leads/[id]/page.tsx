'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import GeneratedMessageCard from '@/components/ui/GeneratedMessageCard';
import RecommendationCard from '@/components/ui/RecommendationCard';
import ScoreBadge from '@/components/ui/ScoreBadge';
import ToastStack from '@/components/ui/ToastStack';
import { recordRecentAction } from '@/components/system/systemMemory';
import { useToastStack } from '@/hooks/useToastStack';
import { persistAssistantWorkflow } from '@/lib/assistantWorkflow';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { LEAD_STAGE_OPTIONS, formatLeadStage } from '@/lib/leadStages';
import { formatCurrencyValue, formatDateOnlyValue, formatDateTimeValue, useClientLocale } from '@/lib/locale';
import { buildQueryRoute } from '@/lib/queryState';
import type {
  GeneratedMessage,
  LeadDetail,
  LeadTransactionCoordinatorResponse,
  LeadNote,
  ListingCard,
  MlsBuyerMatch,
  MlsWatchEvent,
  PipelineItem,
  RecommendationHistoryItem,
  TaskItem,
} from '@/types/dashboard';
import type { MlsTrackedOpportunity } from '@/types/mls';
import DealTimelinePanel from '@/components/leads/DealTimelinePanel';

import styles from './page.module.css';

type Params = { id: string };
type Tone = 'confident' | 'warm' | 'urgent';
type LeadTemplate = { title: string; notes: string; priority: 'low' | 'medium' | 'high' };
type LeadWorkspaceTab = 'activity' | 'message' | 'task' | 'log' | 'drafts';
type LeadContextTab = 'deal' | 'recommendations' | 'intelligence' | 'mls';

const leadWorkspaceTabs: LeadWorkspaceTab[] = ['activity', 'message', 'task', 'log', 'drafts'];
const leadContextTabs: LeadContextTab[] = ['deal', 'recommendations', 'intelligence', 'mls'];

function parseLeadWorkspaceTab(value: string | null): LeadWorkspaceTab {
  return leadWorkspaceTabs.includes(value as LeadWorkspaceTab) ? (value as LeadWorkspaceTab) : 'activity';
}

function parseLeadContextTab(value: string | null): LeadContextTab {
  return leadContextTabs.includes(value as LeadContextTab) ? (value as LeadContextTab) : 'deal';
}

export default function LeadDetailPage({ params }: { params: Params }) {
  const leadId = Number(params.id);
  const router = useRouter();
  const locale = useClientLocale();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const queryState = useMemo(() => ({
    workspaceTab: parseLeadWorkspaceTab(searchParams.get('workspace')),
    contextTab: parseLeadContextTab(searchParams.get('context')),
  }), [searchParams]);
  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [pipelineItems, setPipelineItems] = useState<PipelineItem[]>([]);
  const [mlsOpportunities, setMlsOpportunities] = useState<MlsTrackedOpportunity[]>([]);
  const [mlsMatches, setMlsMatches] = useState<MlsBuyerMatch[]>([]);
  const [mlsActivity, setMlsActivity] = useState<MlsWatchEvent[]>([]);
  const [recommendationHistory, setRecommendationHistory] = useState<RecommendationHistoryItem[]>([]);
  const [listingContext, setListingContext] = useState<ListingCard | null>(null);
  const [transactionCoordinator, setTransactionCoordinator] = useState<LeadTransactionCoordinatorResponse | null>(null);
  const [timelineNote, setTimelineNote] = useState('');
  const [crmNoteContent, setCrmNoteContent] = useState('');
  const [nextFollowUp, setNextFollowUp] = useState('');
  const [leadTaskTitle, setLeadTaskTitle] = useState('');
  const [leadTaskNotes, setLeadTaskNotes] = useState('');
  const [leadTaskPriority, setLeadTaskPriority] = useState<'low' | 'medium' | 'high'>('medium');
  const [messageChannel, setMessageChannel] = useState<'sms' | 'email'>('sms');
  const [messageSubject, setMessageSubject] = useState('');
  const [messageBody, setMessageBody] = useState('');
  const [tone, setTone] = useState<Tone>('warm');
  const [activeWorkspaceTab, setActiveWorkspaceTab] = useState<LeadWorkspaceTab>(queryState.workspaceTab);
  const [activeContextTab, setActiveContextTab] = useState<LeadContextTab>(queryState.contextTab);
  const [error, setError] = useState<string | null>(null);
  const [transactionCoordinatorError, setTransactionCoordinatorError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [transactionCoordinatorLoading, setTransactionCoordinatorLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  function openAssistant(prompt: string) {
    recordRecentAction({ label: 'Lead Assistant', description: prompt, route: `/leads/${leadId}`, meta: 'Copilot' }, 'action');
    window.dispatchEvent(
      new CustomEvent('assistant:set-context', {
        detail: {
          open: true,
          prompt,
          context: lead
            ? { route: `/leads/${lead.id}`, entity_type: 'lead', entity_id: lead.id }
            : { route: `/leads/${leadId}` },
        },
      }),
    );
  }

  function startLeadTaskWorkflow() {
    if (!lead) return;
    recordRecentAction({ label: 'Open Task Flow', description: lead.name, route: '/tasks', meta: 'Lead workflow' }, 'action');
    persistAssistantWorkflow({
      type: 'task.create',
      title: `Follow up with ${lead.name}`,
      due_date: lead.next_follow_up_at || new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
      priority: lead.heat_score === 'hot' ? 'high' : 'medium',
      related_entity_type: 'lead',
      related_entity_id: lead.id,
      lead_name: lead.name,
      lead_email: lead.email,
      lead_phone: lead.phone,
      lead_context: lead.next_best_action || 'Reach out and confirm the next step.',
      notes: lead.next_best_action || 'Reach out and confirm the next step.',
    });
    openAssistant(`Create the follow-up task for ${lead.name}.`);
    router.push('/tasks');
  }

  function startLeadMailWorkflow() {
    if (!lead) return;
    recordRecentAction({ label: 'Draft Lead Email', description: lead.name, route: '/mail', meta: 'Lead workflow' }, 'action');
    persistAssistantWorkflow({
      type: 'mail.compose',
      to_email: lead.email || '',
      subject: `Follow-up with ${lead.name}`,
      body: `Hi ${lead.name},\n\nI wanted to follow up on your search and share a quick next step based on your current goals.\n`,
    });
    openAssistant(`Draft an email to ${lead.name}.`);
    router.push('/mail');
  }

  function startLeadStudioWorkflow() {
    if (!lead) return;
    recordRecentAction({ label: 'Open Lead Studio', description: lead.name, route: '/leads/studio', meta: 'Lead workflow' }, 'action');
    persistAssistantWorkflow({
      type: 'lead.message',
      lead_id: lead.id,
      lead_name: lead.name,
      lead_email: lead.email,
      lead_phone: lead.phone,
      lead_context: lead.next_best_action || lead.property_address || 'Lead follow-up and next-step review.',
      channel: 'email',
      subject: `Reply to ${lead.name}`,
      body: `Hi ${lead.name},\n\nI wanted to follow up on your search and share a quick next step based on your current goals.\n`,
    });
    openAssistant(`Open the lead communication drafting studio for ${lead.name}.`);
    router.push('/leads/studio');
  }

  function startLeadCalendarWorkflow() {
    if (!lead) return;
    const startsAt = lead.next_follow_up_at || new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString();
    recordRecentAction({ label: 'Schedule Follow-Up', description: lead.name, route: '/calendar', meta: 'Lead workflow' }, 'action');
    persistAssistantWorkflow({
      type: 'calendar.compose',
      title: `Follow up with ${lead.name}`,
      starts_at: startsAt,
      ends_at: new Date(new Date(startsAt).getTime() + 60 * 60 * 1000).toISOString(),
      lead_name: lead.name,
      lead_email: lead.email,
      lead_phone: lead.phone,
      lead_context: lead.next_best_action || 'Lead follow-up and next-step review.',
      description: lead.next_best_action || 'Lead follow-up and next-step review.',
      location: lead.property_address || '',
    });
    openAssistant(`Schedule a follow-up for ${lead.name}.`);
    router.push('/calendar');
  }

  async function refreshTransactionCoordinator() {
    setTransactionCoordinatorLoading(true);
    try {
      const tcSnapshot = await fetchJson<LeadTransactionCoordinatorResponse>(`/leads/${leadId}/transaction-coordinator`);
      setTransactionCoordinator(tcSnapshot);
      setTransactionCoordinatorError(null);
    } catch (timelineLoadError) {
      setTransactionCoordinator(null);
      setTransactionCoordinatorError(timelineLoadError instanceof Error ? timelineLoadError.message : 'Unable to load the transaction coordinator.');
    } finally {
      setTransactionCoordinatorLoading(false);
    }
  }

  async function loadLead() {
    const [leadDetail, relatedTasks, relatedPipeline, listings, trackedMls, leadMatches, leadActivity, recommendationHistoryData] = await Promise.all([
      fetchJson<LeadDetail>(`/leads/${leadId}`),
      fetchJson<TaskItem[]>(`/tasks?related_entity_type=lead&related_entity_id=${leadId}`),
      fetchJson<PipelineItem[]>(`/pipeline?lead_id=${leadId}`),
      fetchJson<ListingCard[]>('/listings'),
      fetchJson<MlsTrackedOpportunity[]>(`/mls/opportunities?lead_id=${leadId}`),
      fetchJson<MlsBuyerMatch[]>(`/mls/lead-matches/${leadId}`),
      fetchJson<MlsWatchEvent[]>(`/mls/lead-activity/${leadId}`),
      fetchJson<RecommendationHistoryItem[]>(`/recommendations/history?related_entity_type=lead&related_entity_id=${leadId}`),
    ]);

    setLead(leadDetail);
    setTasks(relatedTasks);
    setPipelineItems(relatedPipeline);
    setNextFollowUp(leadDetail.next_follow_up_at ? new Date(leadDetail.next_follow_up_at).toISOString().slice(0, 16) : '');
    setMlsOpportunities(trackedMls);
    setMlsMatches(leadMatches);
    setMlsActivity(leadActivity);
    setRecommendationHistory(recommendationHistoryData);
    setListingContext(
      listings.find((listing) => listing.address === leadDetail.property_address) ??
      listings.find((listing) => leadDetail.property_address && listing.address.includes(leadDetail.property_address)) ??
        null,
    );
    setLeadTaskTitle(`Follow up with ${leadDetail.name}`);
    setLeadTaskNotes(leadDetail.next_best_action || 'Reach out and confirm the next step.');
    setMessageSubject(`Follow-up for ${leadDetail.name}`);
    setMessageBody(`Hi ${leadDetail.name},\n\nI wanted to follow up and share the next step.\n`);
    await refreshTransactionCoordinator();
  }

  useEffect(() => {
    loadLead()
      .then(() => setError(null))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [leadId]);

  useEffect(() => {
    setActiveWorkspaceTab((current) => current === queryState.workspaceTab ? current : queryState.workspaceTab);
    setActiveContextTab((current) => current === queryState.contextTab ? current : queryState.contextTab);
  }, [queryState.contextTab, queryState.workspaceTab]);

  useEffect(() => {
    const nextRoute = buildQueryRoute(pathname, searchParams, {
      workspace: activeWorkspaceTab !== 'activity' ? activeWorkspaceTab : null,
      context: activeContextTab !== 'deal' ? activeContextTab : null,
    });
    const currentQuery = searchParams.toString();
    const currentRoute = currentQuery ? `${pathname}?${currentQuery}` : pathname;
    if (nextRoute !== currentRoute) {
      router.replace(nextRoute, { scroll: false });
    }
  }, [activeContextTab, activeWorkspaceTab, pathname, router, searchParams]);

  const timelineItems = useMemo(() => {
    if (!lead) return [];
    const items = [
      ...lead.interactions.map((interaction) => ({
        key: `interaction-${interaction.id}`,
        title: interaction.interaction_type.toUpperCase(),
        description: interaction.content,
        meta: formatDateTimeValue(interaction.created_at, locale, { dateStyle: 'medium', timeStyle: 'short' }) || interaction.created_at,
        timestamp: new Date(interaction.created_at).getTime(),
      })),
      ...tasks.map((task) => ({
        key: `task-${task.id}`,
        title: task.title,
        description: task.notes || `${task.priority} priority ${task.related_entity_type} task`,
        meta: task.status === 'completed'
          ? `Completed ${formatDateTimeValue(task.updated_at || task.created_at, locale, { dateStyle: 'medium', timeStyle: 'short' }) || 'No date'}`
          : `Due ${formatDateTimeValue(task.due_date, locale, { dateStyle: 'medium', timeStyle: 'short' }) || 'No date'}`,
        timestamp: new Date(task.updated_at || task.due_date || task.created_at).getTime(),
      })),
      ...pipelineItems.map((item) => ({
        key: `deal-${item.id}`,
        title: item.title,
        description: item.next_action || 'No next action logged.',
        meta: `${formatStageLabel(item.stage)} | ${formatCurrencyValue(item.deal_value, locale)}`,
        timestamp: new Date(item.stage_updated_at || item.updated_at || item.created_at).getTime(),
      })),
      ...recommendationHistory.map((item) => ({
        key: `recommendation-${item.id}`,
        title: item.title || item.id,
        description: item.reason || 'Recommendation recorded.',
        meta: `${item.last_action || item.status || 'open'}${item.updated_at ? ` | ${formatDateTimeValue(item.updated_at, locale, { dateStyle: 'medium', timeStyle: 'short' }) || item.updated_at}` : ''}`,
        timestamp: new Date(item.updated_at || item.acknowledged_at || lead.created_at).getTime(),
      })),
      ...mlsActivity.map((event) => ({
        key: `mls-${event.id}`,
        title: event.title,
        description: event.summary,
        meta: `${event.watch_name} | ${formatDateTimeValue(event.created_at, locale, { dateStyle: 'medium', timeStyle: 'short' }) || event.created_at}`,
        timestamp: new Date(event.created_at).getTime(),
      })),
      ...(lead.crm_notes || []).map((note) => ({
        key: `note-${note.id}`,
        title: 'INTELLIGENCE NOTE',
        description: note.content,
        meta: `${note.source.toUpperCase()} | ${formatDateTimeValue(note.created_at, locale, { dateStyle: 'medium', timeStyle: 'short' }) || note.created_at}`,
        timestamp: new Date(note.created_at).getTime(),
      })),
    ];
    return items.sort((left: { timestamp: number }, right: { timestamp: number }) => right.timestamp - left.timestamp);
  }, [lead, locale, mlsActivity, pipelineItems, recommendationHistory, tasks]);

  const nextObligation = useMemo(
    () => transactionCoordinator?.obligations.find((item) => item.due_date) ?? null,
    [transactionCoordinator],
  );
  const topRisk = transactionCoordinator?.risks[0] ?? null;
  const coverageCounts = transactionCoordinator?.document_coverage.counts ?? null;

  async function saveLead() {
    if (!lead) return;
    setSaving(true);
    try {
      const updated = await updateJson<LeadDetail>(`/leads/${lead.id}`, {
        name: lead.name,
        phone: lead.phone,
        email: lead.email,
        budget: lead.budget,
        preferences: lead.preferences,
        property_address: lead.property_address,
        source: lead.source,
        stage: lead.stage,
        notes: lead.notes,
        next_follow_up_at: nextFollowUp ? new Date(nextFollowUp).toISOString() : null,
      });
      setLead(updated);
      await refreshTransactionCoordinator();
      notifySuccess('Lead details saved.');
    } catch (saveError) {
      notifyError(saveError instanceof Error ? saveError.message : 'Unable to save lead.');
    } finally {
      setSaving(false);
    }
  }

  async function addInteraction(interactionType: 'note' | 'call' | 'email' | 'tour' | 'offer' = 'note') {
    if (!lead || !timelineNote.trim()) return;
    setSaving(true);
    try {
      await sendJson(`/leads/${lead.id}/interactions`, {
        interaction_type: interactionType,
        content: timelineNote.trim(),
      });
      setTimelineNote('');
      await loadLead();
      notifySuccess('Interaction saved.');
    } catch (interactionError) {
      notifyError(interactionError instanceof Error ? interactionError.message : 'Unable to save interaction.');
    } finally {
      setSaving(false);
    }
  }

  async function addCrmNote() {
    if (!lead || !crmNoteContent.trim()) return;
    setSaving(true);
    try {
      const newNote = await sendJson<LeadNote>(`/leads/${lead.id}/notes`, {
        content: crmNoteContent.trim(),
      });
      setLead((current) => current ? { ...current, crm_notes: [newNote, ...(current.crm_notes || [])] } as LeadDetail : null);
      setCrmNoteContent('');
      await refreshTransactionCoordinator();
      notifySuccess('Intelligence note saved.');
    } catch (noteError) {
      notifyError(noteError instanceof Error ? noteError.message : 'Unable to save note.');
    } finally {
      setSaving(false);
    }
  }

  async function deleteCrmNote(noteId: number) {
    if (!lead) return;
    setSaving(true);
    try {
      await fetchJson(`/leads/${lead.id}/notes/${noteId}`, { method: 'DELETE' });
      setLead((current) => current ? { ...current, crm_notes: current.crm_notes.filter((note) => note.id !== noteId) } : null);
      await refreshTransactionCoordinator();
      notifySuccess('Note deleted.');
    } catch (noteError) {
      notifyError(noteError instanceof Error ? noteError.message : 'Unable to delete note.');
    } finally {
      setSaving(false);
    }
  }

  async function createLeadTask(
    title: string,
    notes: string,
    priority: 'low' | 'medium' | 'high' = 'medium',
    recommendation?: LeadDetail['recommendations'][number],
  ) {
    if (!lead) return;
    setSaving(true);
    try {
      await sendJson<TaskItem>('/tasks', {
        title,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority,
        status: 'open',
        review_state: 'new',
        related_entity_type: 'lead',
        related_entity_id: lead.id,
        origin_type: recommendation ? 'recommendation' : 'manual',
        origin_id: recommendation?.id ?? null,
        origin_title: recommendation?.title ?? null,
        origin_action_path: recommendation?.action_path ?? `/leads/${lead.id}`,
        notes,
      });
      const relatedTasks = await fetchJson<TaskItem[]>(`/tasks?related_entity_type=lead&related_entity_id=${lead.id}`);
      setTasks(relatedTasks);
      await refreshTransactionCoordinator();
      notifySuccess(recommendation ? `Task created from recommendation: ${title}` : `Task created: ${title}`);
    } catch (taskError) {
      notifyError(taskError instanceof Error ? taskError.message : 'Unable to create task.');
    } finally {
      setSaving(false);
    }
  }

  async function markRecommendation(
    recommendation: LeadDetail['recommendations'][number],
    status: 'done' | 'snoozed' | 'not_relevant',
  ) {
    if (!lead) return;
    setSaving(true);
    try {
      await updateJson(`/recommendations/${recommendation.id}/state`, {
        status,
        snooze_hours: status === 'snoozed' ? 4 : undefined,
        title: recommendation.title,
        reason: recommendation.reason,
        related_entity_type: recommendation.related_entity_type,
        related_entity_id: recommendation.related_entity_id,
        action_path: recommendation.action_path,
      });
      await loadLead();
      notifySuccess(`Recommendation ${status === 'done' ? 'completed' : status === 'snoozed' ? 'snoozed' : 'hidden'} for this lead.`);
    } catch (recommendationError) {
      notifyError(recommendationError instanceof Error ? recommendationError.message : 'Unable to update recommendation.');
    } finally {
      setSaving(false);
    }
  }

  async function generateFollowUp() {
    if (!lead) return;
    setSaving(true);
    try {
      await sendJson<GeneratedMessage>(`/leads/${lead.id}/followup-drafts/generate`, { tone });
      await loadLead();
      notifySuccess('AI follow-up generated.');
    } catch (draftError) {
      notifyError(draftError instanceof Error ? draftError.message : 'Unable to generate follow-up.');
    } finally {
      setSaving(false);
    }
  }

  async function sendLeadCommunication() {
    if (!lead || !messageBody.trim()) return;
    setSaving(true);
    try {
      await sendJson(`/leads/${lead.id}/messages/send`, {
        channel: messageChannel,
        subject: messageChannel === 'email' ? messageSubject : null,
        body: messageBody.trim(),
      });
      await loadLead();
      notifySuccess(messageChannel === 'sms' ? 'Text message sent.' : 'Email sent.');
      setMessageBody(`Hi ${lead.name},\n\n`);
    } catch (messageError) {
      notifyError(messageError instanceof Error ? messageError.message : 'Unable to send message.');
    } finally {
      setSaving(false);
    }
  }

  async function copyDraft(body: string) {
    if (!body) return;
    if (!navigator?.clipboard) {
      notifyError('Clipboard access is unavailable in this browser.');
      return;
    }
    await navigator.clipboard.writeText(body);
    notifySuccess('Draft copied to clipboard.');
  }

  async function updateDraft(draftId: string, payload: Partial<GeneratedMessage>) {
    if (!lead) return;
    setSaving(true);
    try {
      await updateJson<GeneratedMessage>(`/leads/${lead.id}/followup-drafts/${draftId}`, payload);
      await loadLead();
      notifySuccess('Follow-up draft updated.');
    } catch (draftError) {
      notifyError(draftError instanceof Error ? draftError.message : 'Unable to update draft.');
    } finally {
      setSaving(false);
    }
  }

  async function trackMatch(match: MlsBuyerMatch) {
    if (!lead) return;
    setSaving(true);
    try {
      await sendJson('/mls/opportunities/track', {
        mls_id: match.mls_id,
        address: match.address,
        city: match.city,
        state: match.state,
        status: match.status,
        property_type: null,
        list_price: match.list_price,
        bedrooms: match.bedrooms,
        bathrooms: match.bathrooms,
        sqft: match.sqft,
        photo: match.photo,
        source_payload: match.listing_payload,
        lead_ids: [lead.id],
      });
      await loadLead();
      notifySuccess('MLS match tracked and attached to this lead.');
    } catch (matchError) {
      notifyError(matchError instanceof Error ? matchError.message : 'Unable to track MLS match.');
    } finally {
      setSaving(false);
    }
  }

  async function createShowingTask(match: MlsBuyerMatch) {
    if (!lead) return;
    setSaving(true);
    try {
      await sendJson('/tasks', {
        title: `Schedule showing for ${match.address}`,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority: match.priority === 'high' ? 'high' : 'medium',
        status: 'open',
        related_entity_type: 'lead',
        related_entity_id: lead.id,
        notes: `MLS match for ${lead.name}: ${match.summary}`,
      });
      await loadLead();
      notifySuccess('Showing task created from MLS match.');
    } catch (taskError) {
      notifyError(taskError instanceof Error ? taskError.message : 'Unable to create showing task.');
    } finally {
      setSaving(false);
    }
  }

  async function promoteMatch(match: MlsBuyerMatch) {
    if (!lead) return;
    setSaving(true);
    try {
      const tracked = await sendJson<{ id: number }>('/mls/opportunities/track', {
        mls_id: match.mls_id,
        address: match.address,
        city: match.city,
        state: match.state,
        status: match.status,
        property_type: null,
        list_price: match.list_price,
        bedrooms: match.bedrooms,
        bathrooms: match.bathrooms,
        sqft: match.sqft,
        photo: match.photo,
        source_payload: match.listing_payload,
        lead_ids: [lead.id],
      });
      await sendJson(`/mls/opportunities/${tracked.id}/promote`, {
        lead_id: lead.id,
        stage: 'lead',
        next_action: `Review MLS match for ${lead.name} and schedule outreach`,
      });
      await loadLead();
      notifySuccess('MLS match promoted into pipeline.');
    } catch (promoteError) {
      notifyError(promoteError instanceof Error ? promoteError.message : 'Unable to promote MLS match.');
    } finally {
      setSaving(false);
    }
  }

  async function draftMatchOutreach(match: MlsBuyerMatch) {
    if (!lead) return;
    setSaving(true);
    try {
      await sendJson('/mls/outreach-draft', {
        lead_id: lead.id,
        mls_id: match.mls_id,
        address: match.address,
        city: match.city,
        state: match.state,
        list_price: match.list_price,
        bedrooms: match.bedrooms,
        bathrooms: match.bathrooms,
        sqft: match.sqft,
        tone,
      });
      await loadLead();
      notifySuccess('MLS outreach draft generated and saved to follow-up drafts.');
    } catch (draftError) {
      notifyError(draftError instanceof Error ? draftError.message : 'Unable to draft MLS outreach.');
    } finally {
      setSaving(false);
    }
  }

  if (error) {
    return <main className={styles.state}>Lead unavailable: {error}</main>;
  }

  if (loading) {
    return <main className={styles.state}>Loading lead workspace...</main>;
  }

  if (!lead) {
    return <main className={styles.state}>Lead unavailable.</main>;
  }

  const leadTemplates = getLeadTemplates(lead);

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <header className={styles.workspaceHeader}>
        <div className={styles.headerMain}>
          <div className={styles.eyebrow}>Lead record</div>
          <h1 className={styles.headerTitle}>{lead.name}</h1>
          <div className={styles.headerMetaRow}>
            <span className={styles.headerMetaPill}>{formatStageLabel(lead.stage)}</span>
            <span className={styles.headerMetaPill}>
              <span className={styles.headerMetaLabel}>Heat</span>
              <ScoreBadge value={lead.heat_score} variant={lead.heat_score} />
            </span>
            <span className={styles.headerMetaPill}>{lead.source || 'Unknown source'}</span>
          </div>
          <p className={styles.headerSubtitle}>
            {lead.next_best_action || 'Review the latest lead context, confirm the next move, and work one task at a time.'}
          </p>
        </div>
        <div className={styles.headerControls}>
          <div className={styles.actions}>
            <Link href="/leads" className={styles.secondaryAction}>Back to Leads</Link>
            <button type="button" className={styles.secondaryAction} onClick={() => openAssistant(`Summarize ${lead.name}, explain what is at risk, and tell me the next best move.`)}>
              Open Assistant
            </button>
            <button type="button" className={styles.secondaryAction} onClick={startLeadMailWorkflow}>
              Open Mail
            </button>
            <button type="button" className={styles.secondaryAction} onClick={startLeadStudioWorkflow}>
              Open Lead Studio
            </button>
            <button type="button" className={styles.secondaryAction} onClick={startLeadCalendarWorkflow}>
              Open Calendar
            </button>
            <button type="button" className={styles.secondaryAction} onClick={startLeadTaskWorkflow}>
              Open Tasks
            </button>
          </div>
          <div className={styles.headerFieldRow}>
            <label className={styles.inlineField}>
              <span>Stage</span>
              <select
                className={styles.select}
                value={lead.stage}
                onChange={(event) => setLead((current) => current ? { ...current, stage: event.target.value as LeadDetail['stage'] } : current)}
              >
                {LEAD_STAGE_OPTIONS.map((stage) => (
                  <option key={stage} value={stage}>{formatLeadStage(stage)}</option>
                ))}
              </select>
            </label>
            <label className={styles.inlineField}>
              <span>Next Follow-Up</span>
              <input className={styles.input} type="datetime-local" value={nextFollowUp} onChange={(event) => setNextFollowUp(event.target.value)} />
            </label>
            <button type="button" className={styles.primaryAction} onClick={saveLead} disabled={saving}>
              {saving ? 'Saving...' : 'Save Updates'}
            </button>
          </div>
        </div>
      </header>

      <section className={styles.workspaceShell}>
        <aside className={styles.leftRail}>
          <section className={styles.sidePanel}>
            <div className={styles.sectionHeader}>
              <h2>At a glance</h2>
              <span>{pipelineItems.length > 0 ? `${pipelineItems.length} active` : 'Lead only'}</span>
            </div>
            <div className={styles.snapshotGrid}>
              <article className={styles.snapshotCard}>
                <span>Next step</span>
                <strong>{lead.next_best_action || 'Review lead context'}</strong>
              </article>
              <article className={styles.snapshotCard}>
                <span>Budget</span>
                <strong>{lead.budget ? formatCurrencyValue(lead.budget, locale) : 'Not set'}</strong>
              </article>
              <article className={styles.snapshotCard}>
                <span>Pipeline</span>
                <strong>{pipelineItems[0]?.title || 'No linked deal'}</strong>
              </article>
              <article className={styles.snapshotCard}>
                <span>Follow-up</span>
                <strong>{lead.next_follow_up_at ? formatDateTime(lead.next_follow_up_at, locale) : 'Not scheduled'}</strong>
              </article>
            </div>
          </section>

          <section className={styles.sidePanel}>
            <div className={styles.sectionHeader}>
              <h2>Details</h2>
              <span>Editable CRM</span>
            </div>
            <div className={styles.cardList}>
              <label className={styles.fieldGroup}>
                <span>Name</span>
                <input
                  className={styles.input}
                  value={lead.name}
                  onChange={(event) => setLead((current) => current ? { ...current, name: event.target.value } : current)}
                  placeholder="Lead name"
                />
              </label>
              <label className={styles.fieldGroup}>
                <span>Email</span>
                <input
                  className={styles.input}
                  value={lead.email || ''}
                  onChange={(event) => setLead((current) => current ? { ...current, email: event.target.value } : current)}
                  placeholder="Email address"
                />
              </label>
              <label className={styles.fieldGroup}>
                <span>Phone</span>
                <input
                  className={styles.input}
                  value={lead.phone || ''}
                  onChange={(event) => setLead((current) => current ? { ...current, phone: event.target.value } : current)}
                  placeholder="Phone number"
                />
              </label>
              <label className={styles.fieldGroup}>
                <span>Property</span>
                <input
                  className={styles.input}
                  value={lead.property_address || ''}
                  onChange={(event) => setLead((current) => current ? { ...current, property_address: event.target.value } : current)}
                  placeholder="Property address"
                />
              </label>
            </div>
          </section>

          <section className={styles.sidePanel}>
            <div className={styles.sectionHeader}>
              <h2>Qualification</h2>
              <span>{lead.source || 'Unknown source'}</span>
            </div>
            <div className={styles.cardList}>
              <label className={styles.fieldGroup}>
                <span>Budget</span>
                <input
                  className={styles.input}
                  type="number"
                  value={lead.budget ?? ''}
                  onChange={(event) => setLead((current) => current ? { ...current, budget: event.target.value ? Number(event.target.value) : null } : current)}
                  placeholder="Budget"
                />
              </label>
              <label className={styles.fieldGroup}>
                <span>Source</span>
                <input
                  className={styles.input}
                  value={lead.source}
                  onChange={(event) => setLead((current) => current ? { ...current, source: event.target.value } : current)}
                  placeholder="Lead source"
                />
              </label>
              <label className={styles.fieldGroup}>
                <span>Preferences</span>
                <input
                  className={styles.input}
                  value={lead.preferences.join(', ')}
                  onChange={(event) => setLead((current) => current ? { ...current, preferences: event.target.value.split(',').map((item) => item.trim()).filter(Boolean) } : current)}
                  placeholder="Preferences, comma separated"
                />
              </label>
              <label className={styles.fieldGroup}>
                <span>CRM Notes</span>
                <textarea
                  className={styles.textarea}
                  value={lead.notes || ''}
                  onChange={(event) => setLead((current) => current ? { ...current, notes: event.target.value } : current)}
                  placeholder="Legacy CRM notes"
                />
              </label>
            </div>
            {listingContext ? (
              <div className={styles.linkedPropertyCard}>
                <div>
                  <div className={styles.linkedPropertyLabel}>Connected Listing</div>
                  <strong>{listingContext.address}</strong>
                  <div className={styles.linkedPropertyMeta}>
                  {listingContext.city} | {listingContext.neighborhood} | {formatCurrencyValue(listingContext.price, locale)}
                  </div>
                </div>
                <div className={styles.actions}>
                  <Link href={`/listings/${listingContext.id}`} className={styles.secondaryAction}>Open Listing</Link>
                  <button type="button" className={styles.secondaryAction} onClick={() => openAssistant(`Draft property copy for ${listingContext.address}.`)}>
                    Open in Assistant
                  </button>
                </div>
              </div>
            ) : null}
          </section>
        </aside>

        <section className={styles.centerColumn}>
          <div className={styles.workspaceTabRow} role="tablist" aria-label="Lead workspace">
            {([
              ['activity', 'Activity'],
              ['message', 'Message'],
              ['task', 'Task'],
              ['log', 'Log'],
              ['drafts', 'AI Drafts'],
            ] as [LeadWorkspaceTab, string][]).map(([value, label]) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={activeWorkspaceTab === value}
                className={activeWorkspaceTab === value ? styles.workspaceTabActive : styles.workspaceTab}
                onClick={() => setActiveWorkspaceTab(value)}
              >
                {label}
              </button>
            ))}
          </div>

          {activeWorkspaceTab === 'activity' ? (
            <section className={styles.workPanel}>
              <div className={styles.sectionHeader}>
                <h2>Activity</h2>
                <span>{timelineItems.length} items</span>
              </div>
              <div className={styles.cardList}>
                {timelineItems.length ? (
                  timelineItems.map((item) => (
                    <article key={item.key} className={styles.activityItem}>
                      <div className={styles.activityTop}>
                        <strong className={styles.activityTitle}>{item.title}</strong>
                        <span className={styles.activityMeta}>{item.meta}</span>
                      </div>
                      <div className={styles.activityDescription}>{item.description}</div>
                    </article>
                  ))
                ) : (
                  <div className={styles.emptyState}>No interactions, tasks, or MLS activity have been recorded for this lead yet.</div>
                )}
              </div>
            </section>
          ) : null}

          {activeWorkspaceTab === 'message' ? (
            <section className={styles.workPanel}>
              <div className={styles.sectionHeader}>
                <h2>Next Touch</h2>
                <span>{messageChannel === 'sms' ? 'SMS' : 'Email'}</span>
              </div>
              <div className={styles.cardList}>
	                <div className={styles.actions}>
	                  <select aria-label="Message channel" name="message_channel" className={styles.select} value={messageChannel} onChange={(event) => setMessageChannel(event.target.value as 'sms' | 'email')}>
	                    <option value="sms">SMS</option>
	                    <option value="email">Email</option>
	                  </select>
                  <button type="button" className={styles.secondaryAction} onClick={() => openAssistant(`Send ${lead.name} a ${messageChannel === 'sms' ? 'text' : 'follow-up email'} about the next step.`)}>
                    Open in Assistant
                  </button>
                </div>
                {messageChannel === 'email' ? (
	                  <input
	                    aria-label="Email subject"
	                    className={styles.input}
	                    name="message_subject"
	                    value={messageSubject}
	                    onChange={(event) => setMessageSubject(event.target.value)}
	                    placeholder="Email subject"
                  />
                ) : null}
	                <textarea
	                  aria-label="Message body"
	                  className={styles.textarea}
	                  name="message_body"
	                  value={messageBody}
	                  onChange={(event) => setMessageBody(event.target.value)}
	                  placeholder={messageChannel === 'sms' ? 'Type a text message to this lead.' : 'Type an email to this lead.'}
                />
                <div className={styles.actions}>
                  <button type="button" className={styles.primaryAction} onClick={sendLeadCommunication} disabled={saving || !messageBody.trim()}>
                    Send {messageChannel === 'sms' ? 'SMS' : 'Email'}
                  </button>
                </div>
              </div>
            </section>
          ) : null}

          {activeWorkspaceTab === 'task' ? (
            <section className={styles.workPanel}>
              <div className={styles.sectionHeader}>
                <h2>Next Touch</h2>
                <span>Task</span>
              </div>
              <div className={styles.cardList}>
                <div className={styles.templateRow}>
                  {leadTemplates.map((template) => (
                    <button
                      key={template.title}
                      type="button"
                      className={styles.templateButton}
                      onClick={() => {
                        setLeadTaskTitle(template.title);
                        setLeadTaskNotes(template.notes);
                        setLeadTaskPriority(template.priority);
                      }}
                    >
                      {template.title}
                    </button>
                  ))}
                </div>
	                <input
	                  aria-label="Task title"
	                  className={styles.input}
	                  name="task_title"
	                  value={leadTaskTitle}
	                  onChange={(event) => setLeadTaskTitle(event.target.value)}
	                  placeholder="Task title"
                />
	                <textarea
	                  aria-label="Task notes"
	                  className={styles.textarea}
	                  name="task_notes"
	                  value={leadTaskNotes}
	                  onChange={(event) => setLeadTaskNotes(event.target.value)}
	                  placeholder="Task notes"
                />
                <div className={styles.actions}>
	                  <select aria-label="Task priority" name="task_priority" className={styles.select} value={leadTaskPriority} onChange={(event) => setLeadTaskPriority(event.target.value as 'low' | 'medium' | 'high')}>
	                    <option value="low">Low priority</option>
                    <option value="medium">Medium priority</option>
                    <option value="high">High priority</option>
                  </select>
                  <button
                    type="button"
                    className={styles.primaryAction}
                    onClick={() => createLeadTask(leadTaskTitle, leadTaskNotes, leadTaskPriority)}
                    disabled={saving || !leadTaskTitle.trim()}
                  >
                    Add Task
                  </button>
                </div>
              </div>
            </section>
          ) : null}

          {activeWorkspaceTab === 'log' ? (
            <section className={styles.workPanel}>
              <div className={styles.sectionHeader}>
                <h2>Next Touch</h2>
                <span>Log</span>
              </div>
              <div className={styles.cardList}>
                <textarea
                  className={styles.textarea}
                  value={timelineNote}
                  onChange={(event) => setTimelineNote(event.target.value)}
                  placeholder="Add a note, call summary, showing recap, or offer update."
                />
                <div className={styles.actions}>
                  <button type="button" className={styles.primaryAction} onClick={() => addInteraction('note')} disabled={saving || !timelineNote.trim()}>
                    Save Note
                  </button>
                  <button type="button" className={styles.secondaryAction} onClick={() => addInteraction('call')} disabled={saving || !timelineNote.trim()}>
                    Log Call
                  </button>
                  <button type="button" className={styles.secondaryAction} onClick={() => addInteraction('email')} disabled={saving || !timelineNote.trim()}>
                    Log Email
                  </button>
                </div>
              </div>
            </section>
          ) : null}

          {activeWorkspaceTab === 'drafts' ? (
            <section className={styles.workPanel}>
              <div className={styles.sectionHeader}>
                <h2>Next Touch</h2>
                <span>AI Drafts</span>
              </div>
              <div className={styles.toneRow}>
                {(['warm', 'confident', 'urgent'] as Tone[]).map((value) => (
                  <button
                    key={value}
                    type="button"
                    className={tone === value ? styles.toneActive : styles.toneButton}
                    onClick={() => setTone(value)}
                  >
                    {value}
                  </button>
                ))}
              </div>
              <div className={styles.cardList}>
                {lead.followup_drafts.length ? (
                  lead.followup_drafts.map((draft) => (
                    <div key={draft.id} className={styles.draftCard}>
                      <GeneratedMessageCard
                        message={draft}
                        actionLabel="Copy draft"
                        onAction={() => copyDraft(draft.body)}
                      />
                      <div className={styles.actions}>
                        <button
                          type="button"
                          className={draft.status === 'approved' ? styles.toneActive : styles.toneButton}
                          onClick={() => updateDraft(draft.id, { status: 'approved' })}
                          disabled={saving}
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          className={draft.status === 'sent-ready' ? styles.toneActive : styles.toneButton}
                          onClick={() => updateDraft(draft.id, { status: 'sent-ready' })}
                          disabled={saving}
                        >
                          Mark Sent-Ready
                        </button>
                        <button
                          type="button"
                          className={draft.status === 'sent' ? styles.toneActive : styles.toneButton}
                          onClick={() => updateDraft(draft.id, { status: 'sent' })}
                          disabled={saving}
                        >
                          Log Sent
                        </button>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className={styles.emptyState}>Generate a follow-up draft that reflects the current lead stage, preferences, and property context.</div>
                )}
              </div>
              <button type="button" className={styles.primaryAction} onClick={generateFollowUp} disabled={saving}>
                {saving ? 'Working...' : 'Generate AI Follow-Up'}
              </button>
            </section>
          ) : null}
        </section>

        <aside className={styles.rightRail}>
          <div className={styles.contextTabRow} role="tablist" aria-label="Lead context">
            {([
              ['deal', 'Deal'],
              ['recommendations', `Recommendations (${lead.recommendations.length})`],
              ['intelligence', `Intelligence (${lead.crm_notes.length})`],
              ['mls', `MLS (${mlsMatches.length})`],
            ] as [LeadContextTab, string][]).map(([value, label]) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={activeContextTab === value}
                className={activeContextTab === value ? styles.contextTabActive : styles.contextTab}
                onClick={() => setActiveContextTab(value)}
              >
                {label}
              </button>
            ))}
          </div>

          {activeContextTab === 'deal' ? (
            <section className={styles.sidePanel}>
              <div className={styles.sectionHeader}>
                <h2>Deal</h2>
                <span>{transactionCoordinatorLoading ? 'Updating...' : transactionCoordinator ? 'Live TC context' : 'No deal yet'}</span>
              </div>
              {transactionCoordinator ? (
                <div className={styles.cardList}>
                  {(nextObligation || topRisk || coverageCounts) ? (
                    <div className={styles.snapshotGrid}>
                      <article className={styles.snapshotCard}>
                        <span>Health</span>
                        <strong>
                          {transactionCoordinator.health.status === 'green'
                            ? 'Healthy'
                            : transactionCoordinator.health.status === 'yellow'
                              ? 'Attention required'
                              : 'At risk'}
                        </strong>
                        <div className={styles.reasonText}>
                          {transactionCoordinator.health.reasons[0] || topRisk?.title || 'Transaction coordinator is actively monitoring this deal.'}
                        </div>
                      </article>
                      {nextObligation ? (
                        <article className={styles.snapshotCard}>
                          <span>Next deadline</span>
                          <strong>{nextObligation.title}</strong>
                  <div className={styles.reasonText}>{nextObligation.due_date ? formatDateTime(nextObligation.due_date, locale) : 'No date set'}</div>
                        </article>
                      ) : null}
                      {topRisk ? (
                        <article className={styles.snapshotCard}>
                          <span>Top risk</span>
                          <strong>{topRisk.title}</strong>
                          <div className={styles.reasonText}>{topRisk.description}</div>
                        </article>
                      ) : null}
                      {coverageCounts ? (
                        <article className={styles.snapshotCard}>
                          <span>Coverage</span>
                          <strong>{coverageCounts.found} found / {coverageCounts.unclear} unclear</strong>
                          <div className={styles.reasonText}>
                            {transactionCoordinator.health.missing_item_count} missing item{transactionCoordinator.health.missing_item_count === 1 ? '' : 's'} need follow-up.
                          </div>
                        </article>
                      ) : null}
                    </div>
                  ) : null}
                  <DealTimelinePanel
                    data={transactionCoordinator}
                    loading={transactionCoordinatorLoading}
                    error={transactionCoordinatorError}
                    onActionPrompt={openAssistant}
                  />
                  {pipelineItems[0] ? (
                    <article className={styles.infoCard}>
                      <span>Pipeline record</span>
                      <strong>{pipelineItems[0].title}</strong>
                      <div className={styles.reasonText}>{pipelineItems[0].next_action || 'No next action logged.'}</div>
                    <div className={styles.interactionMeta}>{formatStageLabel(pipelineItems[0].stage)} | {formatCurrencyValue(pipelineItems[0].deal_value, locale)}</div>
                    </article>
                  ) : null}
                  {listingContext ? (
                    <div className={styles.linkedPropertyCard}>
                      <div>
                        <div className={styles.linkedPropertyLabel}>Connected Listing</div>
                        <strong>{listingContext.address}</strong>
                        <div className={styles.linkedPropertyMeta}>
                    {listingContext.city} | {listingContext.neighborhood} | {formatCurrencyValue(listingContext.price, locale)}
                        </div>
                      </div>
                      <div className={styles.actions}>
                        <Link href={`/listings/${listingContext.id}`} className={styles.secondaryAction}>Open Listing</Link>
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : (
                <div className={styles.emptyState}>
                  {transactionCoordinatorError
                    ? `Transaction coordinator unavailable: ${transactionCoordinatorError}`
                    : 'No transaction coordinator snapshot is available for this lead yet.'}
                </div>
              )}
            </section>
          ) : null}

          {activeContextTab === 'recommendations' ? (
            <section className={styles.sidePanel}>
              <div className={styles.sectionHeader}>
                <h2>Recommendations</h2>
                <span>{lead.recommendations.length} active</span>
              </div>
              <div className={styles.cardList}>
                {lead.recommendations.length ? (
                  lead.recommendations.map((recommendation) => (
                    <RecommendationCard
                      key={recommendation.id}
                      recommendation={recommendation}
                      actionLabel="Create task"
                      disabled={saving}
                      onAction={() => createLeadTask(recommendation.title, recommendation.reason, recommendation.priority === 'high' ? 'high' : 'medium', recommendation)}
                      secondaryActionLabel="Snooze"
                      onSecondaryAction={() => markRecommendation(recommendation, 'snoozed')}
                      tertiaryActionLabel="Done"
                      onTertiaryAction={() => markRecommendation(recommendation, 'done')}
                    />
                  ))
                ) : (
                  <div className={styles.emptyState}>No active recommendations are open for this lead right now.</div>
                )}
              </div>
              <div className={styles.subsection}>
                <div className={styles.sectionHeader}>
                  <h3>Recent history</h3>
                  <span>{recommendationHistory.length} recorded</span>
                </div>
                <div className={styles.cardList}>
                  {recommendationHistory.slice(0, 4).length ? (
                    recommendationHistory.slice(0, 4).map((item) => (
                      <article key={item.id} className={styles.infoCard}>
                        <span>{item.last_action || item.status || 'open'}</span>
                        <strong>{item.title || item.id}</strong>
                        <div className={styles.reasonText}>{item.reason || 'No explanation stored.'}</div>
                        <div className={styles.interactionMeta}>
                    {item.updated_at ? formatDateTime(item.updated_at, locale) : 'No timestamp'}
                        </div>
                        {item.resolved_task_title ? (
                          <div className={styles.interactionMeta}>
                            Resolved with{' '}
                            <Link href={item.resolution_path || '/tasks'} className={styles.historyLink}>
                              {item.resolved_task_title}
                            </Link>
                          </div>
                        ) : null}
                      </article>
                    ))
                  ) : (
                    <div className={styles.emptyState}>Once recommendations are marked done or snoozed, the history will appear here.</div>
                  )}
                </div>
              </div>
            </section>
          ) : null}

          {activeContextTab === 'intelligence' ? (
            <section className={styles.sidePanel}>
              <div className={styles.sectionHeader}>
                <h2>Intelligence</h2>
                <span>{lead.crm_notes.length} notes</span>
              </div>
              <div className={styles.cardList}>
                <textarea
                  className={styles.textarea}
                  value={crmNoteContent}
                  onChange={(event) => setCrmNoteContent(event.target.value)}
                  placeholder="Store a personal detail, preference, or trait for AI recall."
                />
                <button
                  type="button"
                  className={styles.primaryAction}
                  onClick={addCrmNote}
                  disabled={saving || !crmNoteContent.trim()}
                >
                  Add Intelligence Note
                </button>
                {(lead.crm_notes || []).length ? (
                  <div className={styles.cardList}>
                    {(lead.crm_notes || []).map((note) => (
                      <article key={note.id} className={styles.noteCard}>
                        <div className={styles.noteHeader}>
                          <span className={styles.noteSource}>{note.source}</span>
                    <span className={styles.noteDate}>{formatCompactDate(note.created_at, locale)}</span>
                          <button
                            type="button"
                            className={styles.deleteButton}
                            onClick={() => deleteCrmNote(note.id)}
                            title="Delete note"
                          >
                            x
                          </button>
                        </div>
                        <div className={styles.noteContent}>{note.content}</div>
                      </article>
                    ))}
                  </div>
                ) : (
                  <div className={styles.emptyState}>Save personal details, preferences, and recall notes here for future outreach.</div>
                )}
              </div>
            </section>
          ) : null}

          {activeContextTab === 'mls' ? (
            <section className={styles.sidePanel}>
              <div className={styles.sectionHeader}>
                <h2>MLS</h2>
                <span>{mlsMatches.length} shortlist matches</span>
              </div>
              <div className={styles.subsection}>
                <div className={styles.sectionHeader}>
                  <h3>Attached Opportunities</h3>
                  <span>{mlsOpportunities.length}</span>
                </div>
                <div className={styles.cardList}>
                  {mlsOpportunities.length ? (
                    mlsOpportunities.map((opportunity) => (
                      <article key={opportunity.id} className={styles.infoCard}>
                        <span>{opportunity.address}</span>
                  <strong>{formatCurrencyValue(opportunity.list_price || 0, locale)} | {opportunity.score}/100</strong>
                        <div className={styles.actions}>
                          <ScoreBadge value={opportunity.score_label} variant={opportunity.priority} />
                          <Link href="/mls" className={styles.secondaryAction}>Open MLS</Link>
                        </div>
                      </article>
                    ))
                  ) : (
                    <div className={styles.emptyState}>Attach MLS opportunities from the MLS browser to keep buyer-fit inventory visible here.</div>
                  )}
                </div>
              </div>
              <div className={styles.subsection}>
                <div className={styles.sectionHeader}>
                  <h3>Shortlist</h3>
                  <span>{mlsMatches.length}</span>
                </div>
                <div className={styles.cardList}>
                  {mlsMatches.length ? (
                    mlsMatches.map((match) => (
                      <article key={`${match.mls_id}-${match.lead_id}`} className={styles.matchCard}>
                        <div className={styles.matchTop}>
                          <div>
                            <div className={styles.leadName}>{match.address}</div>
                            <div className={styles.leadMeta}>
                    {match.city || 'Market'} | {match.status || 'Unknown status'} | {formatCurrencyValue(match.list_price || 0, locale)}
                            </div>
                          </div>
                          <div className={styles.leadRight}>
                            <ScoreBadge value={`${match.score}/100`} variant={match.priority} />
                            <div className={styles.leadMeta}>{match.source_view_name || 'Live MLS match'}</div>
                          </div>
                        </div>
                        <div className={styles.matchSummary}>{match.summary}</div>
                        <div className={styles.actions}>
                          <button type="button" className={styles.secondaryAction} onClick={() => trackMatch(match)} disabled={saving}>Track</button>
                          <button type="button" className={styles.secondaryAction} onClick={() => createShowingTask(match)} disabled={saving}>Create Showing Task</button>
                          <button type="button" className={styles.secondaryAction} onClick={() => promoteMatch(match)} disabled={saving}>Promote</button>
                          <button type="button" className={styles.primaryAction} onClick={() => draftMatchOutreach(match)} disabled={saving}>Draft Outreach</button>
                        </div>
                      </article>
                    ))
                  ) : (
                    <div className={styles.emptyState}>No live MLS shortlist is available for this lead right now. Save MLS searches and refine lead preferences to improve matching.</div>
                  )}
                </div>
              </div>
              <div className={styles.subsection}>
                <div className={styles.sectionHeader}>
                  <h3>MLS Activity</h3>
                  <span>{mlsActivity.length}</span>
                </div>
                <div className={styles.cardList}>
                  {mlsActivity.length ? (
                    mlsActivity.map((event) => (
                      <article key={event.id} className={styles.matchCard}>
                        <div className={styles.matchTop}>
                          <div>
                            <div className={styles.leadName}>{event.title}</div>
                <div className={styles.leadMeta}>{event.watch_name} | {formatDateTime(event.created_at, locale)}</div>
                          </div>
                          <ScoreBadge value={event.priority} variant={event.priority} />
                        </div>
                        <div className={styles.matchSummary}>{event.summary}</div>
                      </article>
                    ))
                  ) : (
                    <div className={styles.emptyState}>No MLS watch events have been recorded for this lead yet.</div>
                  )}
                </div>
              </div>
            </section>
          ) : null}
        </aside>
      </section>
    </main>
  );
}

function getLeadTemplates(lead: LeadDetail): LeadTemplate[] {
  if (lead.stage === 'new') {
    return [
      {
        title: `Intro call with ${lead.name}`,
        notes: 'Reach out, confirm buying timeline, and qualify financing readiness.',
        priority: lead.heat_score === 'hot' ? 'high' : 'medium',
      },
      {
        title: `Send welcome listings to ${lead.name}`,
        notes: 'Share a curated starter set of listings that match stated preferences.',
        priority: 'medium',
      },
    ];
  }
  if (lead.stage === 'contacted') {
    return [
      {
        title: `Confirm preferences with ${lead.name}`,
        notes: 'Refine city, budget, beds, baths, and non-negotiables before the next search pass.',
        priority: 'medium',
      },
      {
        title: `Book buyer consult with ${lead.name}`,
        notes: 'Lock a consult time and align on timeline plus financing status.',
        priority: 'high',
      },
    ];
  }
  if (lead.stage === 'touring') {
    return [
      {
        title: `Schedule showing follow-up for ${lead.name}`,
        notes: 'Capture showing feedback and identify next tours or objections to solve.',
        priority: 'high',
      },
      {
        title: `Prepare shortlist for ${lead.name}`,
        notes: 'Refine the active property shortlist based on recent touring reactions.',
        priority: 'medium',
      },
    ];
  }
  if (lead.stage === 'offer') {
    return [
      {
        title: `Review offer package with ${lead.name}`,
        notes: 'Confirm earnest money, contingencies, timeline, and lender readiness.',
        priority: 'high',
      },
      {
        title: `Check negotiation status for ${lead.name}`,
        notes: 'Follow up on the current offer and identify the next leverage point.',
        priority: 'high',
      },
    ];
  }
  return [
    {
      title: `Request testimonial from ${lead.name}`,
      notes: 'Ask for a review, referral, or testimonial while the experience is still fresh.',
      priority: 'medium',
    },
    {
      title: `Set nurture reminder for ${lead.name}`,
      notes: 'Keep the relationship warm for referrals or future transactions.',
      priority: 'low',
    },
  ];
}

function formatStageLabel(value?: string | null) {
  return formatLeadStage(value);
}

function formatDateTime(value: string | null | undefined, locale: string) {
  if (!value) return 'No date';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return formatDateTimeValue(parsed, locale, { dateStyle: 'medium', timeStyle: 'short' }) || value;
}

function formatCompactDate(value: string | null | undefined, locale: string) {
  if (!value) return 'No date';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return formatDateOnlyValue(parsed, locale, { month: 'short', day: 'numeric' }) || value;
}
